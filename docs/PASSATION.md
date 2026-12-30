# Passation du projet — à donner à l'assistant de code d'Achraf

> Copie tout ce fichier comme premier message à ton assistant, depuis la racine du projet `appli_intell`.
> État au 13 décembre 2026.

---

Tu reprends un projet universitaire en cours avec moi, **Achraf**. Je le fais en binôme avec **Hakim**. Ton rôle : m'aider à terminer **ma partie**, et m'expliquer le code au fur et à mesure, car je devrai le présenter et répondre aux questions à la soutenance.

Commence par lire `README.md`, `docs/PLAN.md` et `docs/ARCHITECTURE.md`, puis lance `pytest -q` pour vérifier que tout passe chez moi. Ensuite, attaque les tâches de la section 8, dans l'ordre.

## 1. Le contexte

- **École et module** : EMSI Casablanca, 5e année, filière Ingénierie des Données et IA (5IA), module *Développement et déploiement d'applications intelligentes*.
- **Sujet** : sujet 10 du catalogue du prof, un moteur de recherche multimodal pour une boutique en ligne. On trouve un produit **en le décrivant** (en français ou en anglais) ou **en envoyant une photo**, avec des filtres (prix, catégorie, couleur, genre) et des produits visuellement similaires.
- **Calendrier** : version complète le **21 décembre**, rapport, slides et répétition jusqu'au **27 décembre**.
- **Répartition** :
  - **Hakim** : moteur de recherche, service de recherche, évaluation ;
  - **Achraf (moi)** : interface React, service utilisateurs (base de données, authentification), Traefik, Docker Compose ;
  - **ensemble** : analyse des erreurs, rapport, démo.

## 2. Les exigences du prof

Exigences communes : données d'une source autorisée et documentée, composant intelligent comparé à une **solution simple**, backend avec validation et documentation, interface, base de données (utilisateurs, historique, retours de validation), sécurité (authentification, autorisation, secrets), évaluation (qualité, temps de réponse, analyse des erreurs), déploiement (Docker, guide, démo), maintenance (tests, versions, suivi des erreurs).

Contraintes ajoutées :
- **Streamlit est interdit** : l'interface est en **React**.
- **Architecture microservices** demandée. Le prof accepte Spring Cloud ou les équivalents Python. Nous avons choisi **Python** (justification dans `docs/ARCHITECTURE.md`), avec ces correspondances :
  - Spring Cloud Gateway → **Traefik** ;
  - Eureka → **DNS interne de Docker Compose** ;
  - LoadBalancer → **Traefik devant plusieurs instances** ;
  - OpenFeign → **HTTPX AsyncClient** ;
  - Resilience4j → **aiobreaker + délais d'attente HTTPX** ;
  - Config Server → **pydantic-settings**.

## 3. L'architecture

```
navigateur ──> Traefik :8080 ──┬── /api/search, /api/products, /api/facets ──> search-service (2 instances) ──> Qdrant
               (passerelle)    ├── /api/auth, /api/me, /api/feedback, /api/admin ──> user-service ──> PostgreSQL
                               └── /  ──> frontend (React compilé, servi par nginx)
search-service ──(HTTPX + circuit breaker, nom DNS « user-service »)──> user-service : POST /internal/searches
```

- Traefik retire le préfixe `/api` avant de transmettre aux services.
- `/internal/*` n'est **jamais routé** par Traefik et exige l'en-tête `X-Internal-Key`.
- Chaque service a sa propre base. `user-service` n'embarque ni PyTorch ni le moteur.
- En développement (sans Docker), c'est **Vite** qui joue le rôle de la passerelle (`frontend/vite.config.ts`) : il envoie les mêmes préfixes vers le port 8000 (recherche) ou 8001 (utilisateurs).

## 4. L'arborescence

| Chemin | Contenu | Responsable |
|---|---|---|
| `src/search_engine/` | Moteur : `data.py` (nettoyage), `embeddings.py` (CLIP), `index.py` (Qdrant), `search.py` (BM25, vectoriel, hybride, filtres, similaires), `evaluation.py`, `config.py` | Hakim |
| `src/search_service/` | API de recherche FastAPI (`main.py`, `schemas.py`, `settings.py`) et `user_client.py` (HTTPX + circuit breaker) | Hakim |
| `src/user_service/` | API utilisateurs FastAPI : `db.py` (SQLAlchemy), `security.py` (JWT, bcrypt, rôles, clé interne), `routes.py`, `settings.py`, `main.py` | **Achraf** |
| `frontend/` | React 18 + Vite 6 + TypeScript + react-router 6, sans bibliothèque d'interface. `src/api.ts` (client API), `src/auth.tsx` (session), `src/pages/*`, `src/components/*`, `src/styles.css` | **Achraf** |
| `docker-compose.yml`, `docker/*.Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` | Déploiement : Traefik, search-service ×2, user-service, frontend, Qdrant, PostgreSQL | **Achraf** |
| `scripts/` | `prepare_data.py`, `build_index.py`, `demo_search.py`, `make_testset.py`, `evaluate.py`, `demo_gateway.py` | Hakim (sauf `demo_gateway.py`, à utiliser pour la démo) |
| `tests/` | 55 tests pytest, un faux encodeur remplace CLIP (`conftest.py`), aucun téléchargement de modèle | Les deux |
| `docs/` | `PLAN.md` (avancement par exigence), `ARCHITECTURE.md`, ce fichier ; `EVALUATION.md` sera généré par `evaluate.py` | Les deux |
| `requirements/` | `search.txt`, `user.txt` ; `requirements.txt` installe tout pour le développement | — |

## 5. Ce qui est fait, et comment

### Données
- Jeu **Fashion Product Images (Small)** de Kaggle : 44 412 produits après nettoyage (`styles.csv` + `images/`), dans `data/raw/fashion-product-images-small/`.
- Le jeu **n'a pas de prix** : `price_mad` est généré de façon reproductible par catégorie (graine 42, colonne `price_is_synthetic`). C'est une limite à citer dans le rapport. Licence Kaggle à citer aussi (pas encore fait).
- Le catalogue nettoyé est dans `data/processed/catalog.parquet`. **Les colonnes `image_path` contiennent des chemins Windows absolus** du PC de Hakim : dans Docker, l'API utilise `settings.images_dir / f"{id}.jpg"`.

### Moteur (Hakim)
- Deux modèles alignés dans le même espace de 512 dimensions : `clip-ViT-B-32` pour les images, `sentence-transformers/clip-ViT-B-32-multilingual-v1` pour le texte (il comprend le français alors que le catalogue est en anglais).
- Dans Qdrant, chaque produit a **deux vecteurs nommés**, `image` et `text`, plus les champs filtrables.
- **Recherche texte** : la requête est comparée aux vecteurs image ET texte, les deux classements sont fusionnés par RRF.
- **Hybride** : RRF pondérée, 1,0 pour les vecteurs et 0,3 pour BM25. BM25 se trompe sur le français : « robe » donne « bath robe », un faux ami, c'est un bon exemple pour le rapport.
- **BM25** (rank-bm25) est la solution simple de référence exigée par le prof.
- **Similaires** : le vecteur image déjà stocké est réutilisé, sans réencoder la photo.
- Qdrant fonctionne en **mode local** (dossier `qdrant_storage/`, un seul processus à la fois) ou en **mode serveur** si `QDRANT_URL` est défini (Docker).

### Service de recherche (Hakim) — port 8000
- Routes : `POST /search/text` (`{query, method: hybrid|vector|bm25, filters, limit}`), `POST /search/image` (multipart, JPEG/PNG/WebP, 10 Mo maximum), `GET /products/{id}`, `/products/{id}/similar`, `/products/{id}/image`, `/facets`, `/health`.
- En-têtes renvoyés :
  - `X-Search-Time-Ms` : temps de la recherche ;
  - `X-Search-Id` : identifiant de la recherche enregistrée, pour les retours ;
  - `X-History` : `recorded`, `anonymous` ou `degraded` ;
  - `X-Instance` : nom du conteneur qui a répondu, pour montrer l'équilibrage.
- **Appel inter-services** (`user_client.py`). Si la requête porte `Authorization: Bearer …`, le service appelle `POST {USER_SERVICE_URL}/internal/searches` en transmettant le jeton et `X-Internal-Key` :
  - délais d'attente : 1 s pour se connecter, 2 s pour la réponse ;
  - circuit breaker aiobreaker : 3 échecs consécutifs ouvrent le circuit 30 s, puis un appel d'essai est autorisé ;
  - une erreur 401 n'est pas une panne : elle est renvoyée au client et exclue du compteur ;
  - en cas de panne, la recherche répond quand même avec `X-History: degraded` ;
  - l'état du circuit est visible dans `/health` (`user_service_breaker`).

### Service utilisateurs (ma partie) — port 8001
- **SQLAlchemy 2** : SQLite par défaut (`data/app.db`) en développement, PostgreSQL via `DATABASE_URL` dans Docker. Tables `users`, `search_logs`, `feedback`, créées au démarrage (`init_db`).
- **Sécurité** :
  - mots de passe hachés avec **bcrypt** ;
  - **JWT HS256** (PyJWT), valable `JWT_EXPIRE_MIN` minutes ;
  - rôles `user` / `admin` : le compte qui s'inscrit avec `ADMIN_EMAIL` devient administrateur.
- **Routes** :
  - `POST /auth/register`, `POST /auth/login` (JSON, utilisée par React), `POST /auth/token` (formulaire OAuth2, pour le bouton Authorize de `/docs`) ;
  - `GET /auth/me`, `GET /me/history`, `DELETE /me/history` ;
  - `POST /feedback` : on ne peut noter que ses propres recherches, et un nouveau clic remplace l'ancien avis ;
  - `GET /admin/stats` (administrateur seulement) ;
  - `POST /internal/searches` (clé interne + jeton utilisateur).
- **Autorisation** : chacun ne voit que son historique. Les tests le vérifient.

### Interface React (ma partie)
- Pages :
  - recherche : onglets « Par description » / « Par photo » (glisser-déposer), choix de la méthode (Hybride, Vectoriel, Mots-clés), filtres alimentés par `/facets`, grille de résultats avec rang, temps et instance ;
  - fiche produit avec produits similaires ;
  - connexion et inscription, historique (cliquer relance la recherche), tableau de bord administrateur.
- Boutons « Pertinent ? Oui / Non » sur chaque résultat, seulement si l'utilisateur est connecté et la recherche enregistrée.
- Si `X-History` vaut `degraded`, un bandeau explique que le service utilisateurs est indisponible.
- Si `/auth/me` échoue pour une autre raison qu'un 401, la session est gardée à partir du jeton : la panne du service utilisateurs ne déconnecte pas l'utilisateur.
- Le jeton est stocké dans `localStorage`, ce qui est acceptable pour le TP.
- Textes en **français**, style sobre (couleurs dans les variables CSS de `styles.css`), affichage mobile vérifié.

### Déploiement (ma partie)
- `docker-compose.yml` : Traefik v3.3 (ports **8080** pour l'application, **8081** pour son tableau de bord), search-service avec `deploy.replicas: ${SEARCH_REPLICAS:-2}`, user-service, frontend, `qdrant/qdrant:v1.13.4`, `postgres:16-alpine`.
- Toute la configuration de Traefik est dans les **labels** :
  - routeurs par préfixe, middleware `strip-api` ;
  - limitation de débit : `search-ratelimit` (20 req/s, pics à 40) et `auth-ratelimit` (5 req/s, pics à 10) ;
  - vérification de santé du load balancer sur `/health` ;
  - le frontend a la priorité 1, pour passer après les routes `/api`.
- Image search : PyTorch **CPU** (index pytorch.org/whl/cpu), utilisateur non root, `HEALTHCHECK`, modèles en cache dans le volume `hf_models`, `./data` monté en lecture seule.
- Image user : légère, sans modèle d'IA.
- Variables obligatoires dans `.env` (modèle : `.env.example`) : `POSTGRES_PASSWORD`, `JWT_SECRET`, `INTERNAL_API_KEY`.

### Tests
- 55 tests : moteur, évaluation, service de recherche (avec un faux service utilisateurs `httpx.MockTransport`, panne, délai dépassé, ouverture et fermeture du circuit), service utilisateurs, et un test de bout en bout où le service de recherche appelle le vrai service utilisateurs en mémoire (`httpx.ASGITransport`).
- `conftest.py` fixe une base SQLite jetable, les secrets de test et `PRELOAD_MODELS=0` **avant** les imports, puis recrée les tables à chaque test.

## 6. Ce qui a été vérifié, et ce qui ne l'a PAS été

- ✅ `pytest -q` : 55 tests passent.
- ✅ `npm run build` passe.
- ✅ Interface testée dans un navigateur avec un petit catalogue factice : recherche, retours, fiche produit, historique, administration, mobile, et le bandeau du mode dégradé après arrêt du service utilisateurs. Aucune erreur dans la console.
- ✅ Recherche réelle testée chez Hakim sur 3 000 produits : « robe bleue pour femme » renvoie des robes bleues, une photo de chemise à carreaux renvoie des chemises à carreaux.
- ❌ **`docker compose` n'a jamais été lancé** : seule sa syntaxe a été validée (`docker compose config`). Il faut le tester sur Docker Desktop.
- ❌ **L'index complet n'est pas construit** : le calcul s'est arrêté à 2 000 images sur 44 412. Le catalogue a 44 412 produits mais l'index Qdrant local seulement 3 000. Le script reprend où il s'est arrêté (morceaux sauvegardés dans `data/processed/chunks/`).
- ❌ **L'évaluation n'a pas été lancée** : il n'y a donc pas encore de chiffres.
- ⚠️ **Git** : seul le commit « phase 1 » existe, tout le reste n'est pas commité. Hakim doit commiter et pousser avant que je puisse récupérer le code.

## 7. Les données ne sont pas dans Git

`data/` et `qdrant_storage/` sont ignorés. Pour lancer l'application, il me faut soit le dossier `data/` copié depuis le PC de Hakim (images, `catalog.parquet` et, une fois l'index fini, `image_vectors.npy` et `text_vectors.npy`), soit télécharger le jeu Kaggle et lancer `prepare_data.py` puis `build_index.py` (environ 35 min sur CPU).

## 8. Ce qui reste à faire

### Mes tâches (Achraf), par ordre de priorité

1. **Faire tourner l'application en local** (sans Docker) avec les trois terminaux du README. Me faire expliquer `src/user_service/` et `frontend/src/` fichier par fichier.
2. **Tester `docker compose up -d --build`** sur Docker Desktop (Windows) et corriger ce qui casse. Points à surveiller :
   - le montage `/var/run/docker.sock` pour Traefik ;
   - la mémoire : chaque instance de recherche charge environ 1 Go de modèles ; mettre `SEARCH_REPLICAS=1` si besoin ;
   - la compatibilité entre le client Qdrant installé et le serveur `v1.13.4` : un avertissement de version est possible ; s'il bloque, aligner les versions ;
   - le délai de démarrage de search-service, le temps de télécharger les modèles, avant que Traefik le marque sain.

   Puis indexer dans le serveur Qdrant : `docker compose run --rm search-service python scripts/build_index.py --reuse`, suivi de `docker compose restart search-service`.
   *Critère : l'application répond sur http://localhost:8080, l'inscription, la recherche, l'historique et les retours marchent.*
3. **Jouer les scénarios de démonstration** de `docs/ARCHITECTURE.md` et faire des captures pour le rapport :
   - équilibrage et limitation de débit (`python scripts/demo_gateway.py`, alternance de `X-Instance`, refus 429) ;
   - panne du service utilisateurs (`docker compose stop user-service` : recherche toujours servie, bandeau, `CLOSED -> OPEN` dans les logs, retour à la normale 30 s après `start`) ;
   - tableau de bord Traefik sur http://localhost:8081.
4. **Améliorations utiles si le temps le permet** :
   - tests du frontend (Vitest + Testing Library) sur `api.ts` et sur la page de recherche ;
   - `.github/workflows` pour lancer pytest et `npm run build` à chaque push ;
   - garder la recherche dans l'URL (`?q=`) aussi pour les filtres ;
   - indicateur de chargement sur la fiche produit.
5. **Rapport, mes chapitres** : application (interface, parcours), base de données (schéma des 3 tables), sécurité (JWT, bcrypt, rôles, clé interne, secrets dans `.env`, limitation de débit), architecture microservices (tableau Spring / Python, schéma, scénarios de panne), déploiement (compose, guide). Plus la **vidéo de démo**.

### Les tâches de Hakim (pour info, ne pas les faire à sa place sans le prévenir)

- Finir l'index complet : `python scripts/build_index.py`.
- Lancer `python scripts/make_testset.py` puis `python scripts/evaluate.py --bm25-weights 0 0.3 0.5 1`, avec le service de recherche arrêté (Qdrant local).
- Analyser les erreurs dans `docs/EVALUATION.md` et ajouter 20 à 30 requêtes écrites à la main.
- Écrire les chapitres moteur et évaluation du rapport.
- Commiter et pousser le code.

## 9. Les commandes utiles (Windows PowerShell)

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt
copy .env.example .env      # puis définir JWT_SECRET, INTERNAL_API_KEY, ADMIN_EMAIL
pytest -q

uvicorn user_service.main:app --app-dir src --port 8001 --reload     # terminal 1
uvicorn search_service.main:app --app-dir src --port 8000 --reload   # terminal 2
cd frontend; npm install; npm run dev                                # terminal 3 -> http://localhost:5173

docker compose up -d --build                                         # -> http://localhost:8080
docker compose logs -f search-service user-service
```

Documentation interactive : http://localhost:8000/docs (recherche) et http://localhost:8001/docs (utilisateurs).

## 10. Les pièges connus

- **Qdrant local** : un seul processus peut ouvrir `qdrant_storage/`. Arrêter le service de recherche avant `evaluate.py` ou `build_index.py`.
- **pandas 3** : `groupby(...).apply(...)` retire la colonne de regroupement ; utiliser `groupby(...).sample(...)`. C'est déjà corrigé dans `prepare_data.py`.
- **`INTERNAL_API_KEY` doit être identique** dans les deux services, sinon chaque recherche connectée passe en `degraded` (erreur 403 sur `/internal/searches`).
- Sans `JWT_SECRET`, le service utilisateurs génère une clé temporaire : les jetons deviennent invalides à chaque redémarrage.
- aiobreaker émet un avertissement `datetime.utcnow` : il est filtré dans `pytest.ini`, c'est sans conséquence.
- Le premier lancement télécharge environ 1 Go de modèles (Hugging Face) : l'avertissement « unauthenticated requests to the HF Hub » est normal.

## 11. Comment travailler avec moi

- **Explique-moi** chaque fichier que tu modifies et chaque choix technique, en français simple. Je dois pouvoir le défendre seul à la soutenance.
- **Lance `pytest -q`** avant et après chaque modification, et `npm run build` après chaque modification du frontend. Ne dis jamais que quelque chose marche sans l'avoir vérifié.
- **Ne change pas le contrat de l'API** (routes, champs, en-têtes) sans mettre à jour en même temps `frontend/src/api.ts`, les tests et `docs/PLAN.md`, et sans prévenir Hakim : il travaille sur le service de recherche.
- **Ne touche pas** au moteur (`src/search_engine/`) ni à l'évaluation : c'est la partie de Hakim.
- **Mets à jour `docs/PLAN.md`** quand une tâche avance.
- Textes de l'interface et documentation en **français**. Ne commite jamais `.env`.
- Demande-moi avant toute grosse refonte ou toute nouvelle dépendance.

## Mise à jour du 30 décembre : supervision et pipeline

Ajoutés à la demande de l'enseignant (soutenance le mercredi 6 janvier), détails dans `docs/MLOPS.md` :

- **Prometheus** : route `/metrics` dans les deux services (`src/*/metrics.py`, `prometheus-client`, un registre par service), métriques Traefik sur un point d'entrée interne `:8082`, découverte des instances de recherche par le DNS Docker (`monitoring/prometheus/prometheus.yml`), 5 règles d'alerte (`alerts.yml`). Port 9090.
- **Grafana** : source de données et tableau de bord de 23 panneaux déclarés par fichiers (`monitoring/grafana/`). Port 3000.
- **DVC** : `dvc.yaml` (prepare -> index + testset -> evaluate), `params.yaml`. `build_index.py` écrit `data/processed/index_report.json` et `evaluate.py` écrit `data/eval/metrics.json` et `methods.csv`. Le `.gitignore` laisse passer les fichiers `.dvc` de `data/raw/`.
- **Airflow 3.1** : `airflow/dags/pipeline_recherche.py` (une tâche par étape DVC, porte de qualité `min_ndcg`, vérification du service), image `docker/airflow.Dockerfile`, service `airflow` sous le profil `pipeline`. Port 8088.
- Tests : 58 (dont `tests/test_metrics.py`). Vérifié hors Docker : vrais Prometheus 3.1 et Traefik 3.3 lisant les deux services (toutes les requêtes du tableau de bord renvoient des données), `dvc repro` complet, `airflow dags test` réussi et porte de qualité qui bloque. Grafana et `docker compose up` restent à vérifier sur Docker Desktop.

Partie d'Achraf : vérifier `docker compose up -d --build`, Prometheus (Status > Targets : toutes les cibles UP), Grafana, et jouer les scénarios de démo de `docs/MLOPS.md`.
