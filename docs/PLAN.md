# Plan, répartition et avancement

Objectif : version complète le **21 décembre**, marge et présentation jusqu'au 27.
Mis à jour le 30 décembre (Prometheus, Grafana, DVC, Airflow ; soutenance le 6 janvier).

## Choix techniques

- **Backend : FastAPI** (Python comme le moteur, documentation OpenAPI automatique, validation Pydantic).
- **Frontend : React** (Vite + TypeScript). Streamlit est exclu par l'enseignant.
  Justification : séparation claire interface / API, envoi d'images, grille de produits, composants réutilisables, outil le plus courant en entreprise.
- **Bases** : Qdrant (vecteurs) + PostgreSQL (utilisateurs, historique, retours) ; SQLite en développement.
- **Authentification** : JWT (PyJWT), mots de passe hachés avec bcrypt, rôles `user` / `admin`.
- **Microservices (demande de l'enseignant)** : Python plutôt que Spring Boot (le moteur d'IA est en Python).
  `search-service` + `user-service`, passerelle Traefik, DNS Docker, 2 instances équilibrées,
  HTTPX + aiobreaker, pydantic-settings. Détails : `docs/ARCHITECTURE.md`.

## Répartition

- **Hakim** : moteur de recherche, API de recherche, évaluation
- **Achraf** : interface React, base de données, authentification, Docker
- **Ensemble** : analyse des erreurs, rapport, démo

## Avancement par exigence de l'enseignant

| Exigence | État | Responsable |
|---|---|---|
| Données : source, nettoyage, limites | ✅ Fait — reste : citer la licence Kaggle et finir l'index complet | Hakim |
| Composant intelligent + comparaison simple | ✅ BM25 / vectoriel / hybride implémentés — chiffres à produire avec `evaluate.py` | Hakim |
| Backend et API : validation, erreurs, documentation | ✅ Fait (recherche, comptes, historique, retours, admin) | Hakim / Achraf |
| Interface | ✅ Fait (recherche texte et photo, filtres, fiche produit, similaires, retours, historique, tableau de bord) | Achraf |
| Base de données : utilisateurs, historique, retours | ✅ Fait | Achraf |
| Sécurité : authentification, autorisation, secrets | ✅ Fait (JWT, bcrypt, rôles, historique privé, secrets dans `.env`) | Achraf |
| Évaluation : qualité, temps de réponse, erreurs | 🟡 Scripts prêts — à lancer après l'index complet | Hakim |
| Déploiement : Docker, guide, démo | 🟡 Docker et guide écrits — à tester sur Docker Desktop, vidéo de démo à faire | Achraf |
| Supervision et pipeline : Prometheus, Grafana, DVC, Airflow | ✅ Code, configuration et tests faits (voir `docs/MLOPS.md`) — 🟡 `dvc init` / `dvc repro` sur le vrai catalogue, `docker compose` à tester | Hakim (DVC, Airflow) / Achraf (Prometheus, Grafana) |
| Maintenance : tests, versions, suivi des erreurs | 🟡 58 tests, journalisation par service — reste : noter les versions des modèles dans le rapport | Les deux |
| Microservices : passerelle, découverte, équilibrage, client HTTP, circuit breaker, configuration | ✅ Code et tests faits — 🟡 `docker compose` à tester sur Docker Desktop | Hakim (search-service, client) / Achraf (user-service, Traefik, Compose) |

## Calendrier restant (soutenance le mercredi 6 janvier)

| Jour | Hakim | Achraf |
|---|---|---|
| Mer. 30 – jeu. 31 déc. | Index complet, `dvc init`, `dvc add`, `dvc repro` (évaluation), commit et push | `docker compose up -d --build` sur Docker Desktop, indexation dans Qdrant serveur |
| Ven. 1 janv. | Relire DVC et Airflow, lancer le DAG dans Docker | Vérifier Prometheus (Targets, Alerts) et le tableau de bord Grafana |
| Sam. 2 janv. | Analyse des erreurs (`docs/EVALUATION.md`) | Scénarios de démo de `docs/MLOPS.md` (équilibrage, 429, panne) |
| Dim. 3 janv. | Test complet ensemble, de bout en bout | Test complet ensemble, de bout en bout |
| Lun. 4 janv. | Rapport et slides : moteur, évaluation, DVC, Airflow | Rapport et slides : microservices, supervision ; vidéo de démo de secours |
| Mar. 5 janv. | Répétition et questions de `docs/MLOPS.md` (ensemble) | Répétition et questions (ensemble) |

## Contrat API (résumé, détail sur http://localhost:8000/docs)

| Méthode | Route | Accès |
|---|---|---|
| POST | `/search/text` — `{query, method, filters, limit}` | public (enregistrée si connecté) |
| POST | `/search/image` — photo + filtres (multipart) | public (enregistrée si connecté) |
| GET | `/products/{id}`, `/products/{id}/similar`, `/products/{id}/image`, `/facets` | public |
| POST | `/auth/register`, `/auth/login`, `/auth/token` | public |
| GET | `/auth/me`, `/me/history` ; DELETE `/me/history` ; POST `/feedback` | connecté |
| GET | `/admin/stats` | administrateur |
| POST | `/internal/searches` (user-service) | entre services uniquement : clé `X-Internal-Key`, jamais exposée par Traefik |

En-têtes renvoyés par la recherche : `X-Search-Time-Ms` (temps), `X-Search-Id` (pour le retour de pertinence), `X-History` (`recorded` / `anonymous` / `degraded`) et `X-Instance` (instance qui a répondu).
