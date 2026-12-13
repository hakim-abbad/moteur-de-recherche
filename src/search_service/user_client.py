"""Client du service utilisateurs, utilisé par le service de recherche.

- HTTPX AsyncClient : l'appel HTTP est écrit explicitement (équivalent Python d'OpenFeign).
- Délais d'attente : un appel ne peut pas bloquer la recherche plus de quelques secondes.
- Circuit breaker (aiobreaker) : après `fail_max` échecs consécutifs, les appels sont
  suspendus pendant `reset_seconds` (réponse immédiate, sans attendre le service en panne),
  puis un appel d'essai est autorisé ; s'il réussit, le circuit se referme.

La recherche ne dépend jamais de ce service : s'il est en panne, elle répond quand même,
seul l'enregistrement dans l'historique est perdu (mode dégradé).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal, Optional

import httpx
from aiobreaker import CircuitBreaker, CircuitBreakerError, CircuitBreakerListener

log = logging.getLogger("search_service.user_client")

HistoryStatus = Literal["recorded", "anonymous", "degraded"]


class UserServiceDown(Exception):
    """Erreur côté serveur (5xx) : comptée comme un échec par le circuit breaker."""


class InvalidToken(Exception):
    """Le service utilisateurs refuse le jeton (401) : c'est une erreur du client,
    elle ne compte pas comme une panne."""


@dataclass
class RecordResult:
    status: HistoryStatus
    search_id: Optional[int] = None


class _LogListener(CircuitBreakerListener):
    def state_change(self, breaker, old, new):
        log.warning("Circuit breaker « %s » : %s -> %s", breaker.name, old.state.name, new.state.name)


class UserServiceClient:
    def __init__(self, base_url: str, internal_key: str, *, connect_timeout: float = 1.0,
                 timeout: float = 2.0, fail_max: int = 3, reset_seconds: float = 30,
                 transport: Optional[httpx.AsyncBaseTransport] = None):
        self.internal_key = internal_key
        self.client = httpx.AsyncClient(
            base_url=base_url, transport=transport,
            timeout=httpx.Timeout(timeout, connect=connect_timeout))
        self.breaker = CircuitBreaker(fail_max=fail_max,
                                      timeout_duration=timedelta(seconds=reset_seconds),
                                      exclude=[InvalidToken],  # un jeton refusé n'est pas une panne
                                      listeners=[_LogListener()], name="user-service")

    @property
    def breaker_state(self) -> str:
        return {"OPEN": "open", "CLOSED": "closed", "HALF_OPEN": "half-open"}[
            self.breaker.current_state.name]

    async def _post_search(self, authorization: str, payload: dict) -> int:
        r = await self.client.post("/internal/searches", json=payload, headers={
            "Authorization": authorization, "X-Internal-Key": self.internal_key})
        if r.status_code == 401:
            raise InvalidToken()
        if r.status_code >= 500:
            raise UserServiceDown(f"HTTP {r.status_code}")
        r.raise_for_status()
        return int(r.json()["search_id"])

    async def record_search(self, authorization: Optional[str], payload: dict) -> RecordResult:
        """Enregistre la recherche d'un utilisateur connecté.
        Lève InvalidToken si le jeton est refusé ; ne lève jamais pour une panne."""
        if not authorization:
            return RecordResult("anonymous")
        try:
            search_id = await self.breaker.call_async(self._post_search, authorization, payload)
            return RecordResult("recorded", search_id)
        except InvalidToken:
            raise
        except CircuitBreakerError:
            log.warning("Service utilisateurs indisponible (circuit ouvert) : historique non enregistré")
        except (httpx.HTTPError, UserServiceDown) as e:
            log.warning("Appel au service utilisateurs échoué (%s) : historique non enregistré",
                        type(e).__name__)
        return RecordResult("degraded")

    async def aclose(self) -> None:
        await self.client.aclose()
