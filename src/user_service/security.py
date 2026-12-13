"""Authentification : mots de passe (bcrypt) et jetons JWT.

Configuration (voir settings.py) :
  JWT_SECRET        clé de signature (obligatoire en production, jamais dans Git)
  JWT_EXPIRE_MIN    durée de validité du jeton (défaut : 120 minutes)
  ADMIN_EMAIL       l'utilisateur qui s'inscrit avec cette adresse devient administrateur
  INTERNAL_API_KEY  clé partagée qui protège les routes /internal/* (appels entre services)
"""
from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .db import User, get_db, utcnow
from .settings import settings

log = logging.getLogger("api.security")

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MIN = settings.jwt_expire_min
JWT_SECRET = settings.jwt_secret
if settings.temporary_secret:
    # Développement seulement : clé aléatoire, les jetons deviennent invalides au redémarrage
    log.warning("JWT_SECRET absent : clé temporaire générée (à définir dans .env)")
ADMIN_EMAIL = settings.admin_email

# tokenUrl : route utilisée par le bouton « Authorize » de la documentation /docs
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton invalide ou expiré",
    headers={"WWW-Authenticate": "Bearer"})


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    now = utcnow()
    payload = {"sub": str(user.id), "role": user.role, "iat": now,
               "exp": now + timedelta(minutes=JWT_EXPIRE_MIN)}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise CREDENTIALS_ERROR
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise CREDENTIALS_ERROR
    return user


def get_current_user(token: Optional[str] = Depends(oauth2_scheme),
                     db: Session = Depends(get_db)) -> User:
    """Route réservée aux utilisateurs connectés."""
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Connexion requise",
                            headers={"WWW-Authenticate": "Bearer"})
    return _user_from_token(token, db)


def get_optional_user(token: Optional[str] = Depends(oauth2_scheme),
                      db: Session = Depends(get_db)) -> Optional[User]:
    """Route ouverte à tous ; l'utilisateur est connu s'il envoie un jeton valide."""
    return _user_from_token(token, db) if token else None


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé aux administrateurs")
    return user


def require_internal_key(x_internal_key: str = Header("", alias="X-Internal-Key")) -> None:
    """Routes /internal/* : seulement pour les autres microservices (jamais exposées par Traefik)."""
    if not secrets.compare_digest(x_internal_key, settings.internal_api_key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Appel interne non autorisé")
