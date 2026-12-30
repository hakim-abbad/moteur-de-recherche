# Architecture microservices

## Pourquoi Python plutôt que Spring Boot

| Critère | Python (retenu) | Spring Boot |
|---|---|---|
| Cœur du projet | CLIP, sentence-transformers, PyTorch, Qdrant, BM25 : tout existe en Python | Pas d'équivalent mature en Java : il faudrait garder un service Python pour l'IA |
| Nombre de langages | Un seul | Deux (Java + Python), deux chaînes de build, des objets d'échange dupliqués |
| Code existant | Moteur, API, évaluation et tests déjà en Python | À réécrire en grande partie |
| Concepts microservices demandés | Tous couverts par les équivalents Python du cours | Couverts par Spring Cloud |
| Délai (rendu le 21 décembre) | Compatible | Risqué |

Spring Cloud offre un ensemble plus intégré (Eureka, Config Server, OpenFeign). Ici, l'essentiel de la valeur est dans le moteur d'IA, écrit en Python : y ajouter Spring imposerait deux écosystèmes pour le même résultat fonctionnel.

## Vue d'ensemble

```mermaid
flowchart LR
    B[Navigateur] -->|:8080| T[Traefik<br/>passerelle]
    T -->|/api/search, /api/products, /api/facets| S1[search-service #1]
    T -->|équilibrage| S2[search-service #2]
    T -->|/api/auth, /api/me, /api/feedback, /api/admin| U[user-service]
    T -->|/| F[frontend React<br/>nginx]
    S1 & S2 -->|HTTPX + circuit breaker<br/>DNS « user-service »| U
    S1 & S2 --> Q[(Qdrant)]
    U --> P[(PostgreSQL)]
    PR[(Prometheus)] -.->|/metrics| T & S1 & S2 & U
    G[Grafana] --> PR
    A[Airflow<br/>profil pipeline] -->|dvc repro| Q
```

| Service | Rôle | Données | Image |
|---|---|---|---|
| `traefik` | Point d'entrée unique, routage, limitation de débit, équilibrage | — | `traefik:v3.3` |
| `search-service` (×2) | Recherche texte / image / similaires, fiches produits | Qdrant (vecteurs), catalogue en lecture seule | `docker/search.Dockerfile` |
| `user-service` | Comptes JWT, historique, retours, statistiques | PostgreSQL (seul à y accéder) | `docker/user.Dockerfile` |
| `frontend` | Interface React compilée | — | `frontend/Dockerfile` |
| `qdrant`, `postgres` | Bases de données | volumes Docker | images officielles |
| `prometheus`, `grafana` | Métriques, alertes, tableau de bord (voir [MLOPS.md](MLOPS.md)) | volumes Docker | images officielles |
| `airflow` (profil `pipeline`) | Lance le pipeline DVC chaque semaine | base SQLite | `docker/airflow.Dockerfile` |

Chaque service a sa propre base et ses propres dépendances : `user-service` n'embarque ni PyTorch ni le moteur.

## Correspondance avec le cours

| Concept (Spring) | Dans ce projet (Python) | Où |
|---|---|---|
| Spring Cloud Gateway | **Traefik** : reçoit toutes les requêtes sur `:8080`, route selon le chemin, retire le préfixe `/api`, limite le débit (20 req/s pour la recherche, 5 req/s pour les comptes, par adresse IP) | `docker-compose.yml` (labels) |
| Eureka / Service Discovery | **DNS interne de Docker Compose** : le service de recherche appelle `http://user-service:8001` ; le nom est résolu au moment de l'appel, l'adresse IP peut changer au redémarrage | `USER_SERVICE_URL` dans `docker-compose.yml` |
| Spring Cloud LoadBalancer | **Traefik devant plusieurs instances** : `search-service` tourne en 2 exemplaires (`SEARCH_REPLICAS`) ; Traefik choisit l'instance et retire celle qui ne répond plus à `/health` | `deploy.replicas`, `loadbalancer.healthcheck` |
| Spring Cloud OpenFeign | **HTTPX `AsyncClient`** : l'appel au service utilisateurs est écrit explicitement dans une fonction | `src/search_service/user_client.py` |
| Resilience4j | **aiobreaker + délais d'attente HTTPX** : 1 s pour se connecter, 2 s pour la réponse ; après 3 échecs le circuit s'ouvre 30 s, puis un appel d'essai est autorisé | `user_client.py`, variables `BREAKER_*` |
| Spring Cloud Config Server | **pydantic-settings** : chaque service lit et valide sa configuration (variables d'environnement ou `.env`) au démarrage. C'est l'externalisation ; la centralisation dans une source commune serait l'étape suivante | `*/settings.py`, `search_engine/config.py` |

## L'appel entre services, en détail

Quand un utilisateur connecté lance une recherche :

1. Traefik envoie la requête à une instance de `search-service`.
2. La recherche est calculée et la réponse est prête.
3. `search-service` appelle `POST http://user-service:8001/internal/searches` avec le jeton de l'utilisateur (`Authorization`) et la clé partagée (`X-Internal-Key`).
4. `user-service` vérifie le jeton, enregistre la recherche et renvoie son identifiant, transmis au navigateur dans `X-Search-Id`.

| Situation | Comportement | En-tête `X-History` |
|---|---|---|
| Visiteur non connecté | Pas d'appel | `anonymous` |
| Appel réussi | Recherche enregistrée | `recorded` |
| Jeton refusé (401) | Erreur 401 renvoyée ; ne compte pas comme une panne | — |
| Service lent ou en panne | La recherche répond quand même, sans historique | `degraded` |
| 3 pannes consécutives | Circuit ouvert : plus d'appel pendant 30 s, réponse immédiate | `degraded` |

La route `/internal/*` n'est jamais exposée par Traefik et exige la clé partagée.

## Démonstrations pour la soutenance

```powershell
docker compose up -d --build
docker compose ps                                   # 2 instances de search-service
```

**Équilibrage de charge et limitation de débit** :

```powershell
python scripts/demo_gateway.py --n 80
```

Le script affiche combien de réponses viennent de chaque instance (en-tête `X-Instance`) et combien ont été refusées en `429 Too Many Requests` par Traefik. Dans l'interface, l'instance qui a répondu est aussi affichée sous les résultats.

**Panne et circuit breaker** :

```powershell
docker compose stop user-service
# chercher dans l'interface (connecté) : les résultats s'affichent,
# avec le message « service utilisateurs momentanément indisponible »
docker compose logs search-service | Select-String "Circuit breaker"   # CLOSED -> OPEN
docker compose start user-service
# après 30 s, un appel d'essai passe : le circuit se referme, l'historique refonctionne
```

**Tableau de bord Traefik** : http://localhost:8081 (routeurs, services, instances, middlewares).
