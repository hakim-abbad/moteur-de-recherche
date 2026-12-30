# Recherche multimodale pour une boutique en ligne

Projet du module *Développement et déploiement d'applications intelligentes* (EMSI, 5IA) — Sujet 10.
Binôme : Hakim (moteur de recherche, API, évaluation) · Achraf (interface React, base de données, authentification, Docker).

Trouver un produit **en le décrivant** (« robe bleue pour femme », en français ou en anglais) ou **en envoyant une photo**, avec filtres de prix, catégorie, couleur et genre, et suggestions de produits visuellement similaires.

## Architecture : microservices Python

```
navigateur ──> Traefik :8080 ──┬── /api/search, /api/products, /api/facets ──> search-service (x2) ──> Qdrant
               (passerelle)    ├── /api/auth, /api/me, /api/feedback, /api/admin ──> user-service ──> PostgreSQL
                               └── /  ──> frontend React
search-service ──(HTTPX + circuit breaker)──> user-service   (historique des recherches)
```

Supervision et pipeline : **Prometheus** (métriques et alertes), **Grafana** (tableau de bord), **DVC** (versions des données, pipeline `dvc.yaml`), **Airflow** (DAG planifié) — détails et questions de soutenance : **[docs/MLOPS.md](docs/MLOPS.md)**.

Choix de Python plutôt que Spring Boot, correspondance avec Spring Cloud (passerelle, découverte de services, équilibrage, client HTTP, circuit breaker, configuration) et scénarios de démonstration : **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

| Méthode de recherche | Rôle |
|---|---|
| BM25 (mots-clés) | Solution simple de référence |
| Vectoriel multimodal (CLIP) | Le texte est comparé aux photos et aux descriptions |
| Hybride (vecteurs + BM25, fusion RRF pondérée) | Version par défaut |

## Structure

```
src/search_engine/   moteur : données, encodeurs CLIP, index Qdrant, recherche, évaluation
src/search_service/  microservice de recherche (FastAPI) + client HTTPX du service utilisateurs
src/user_service/    microservice utilisateurs (FastAPI) : comptes JWT, historique, retours, admin
scripts/             préparation, indexation, démo, jeu de test, évaluation
tests/               tests automatiques (faux encodeur, sans téléchargement de modèle)
monitoring/          Prometheus (cibles, alertes) et Grafana (source de données, tableau de bord)
airflow/dags/        DAG Airflow qui lance le pipeline DVC
dvc.yaml, params.yaml  pipeline DVC : préparation -> indexation -> jeu de test -> évaluation
frontend/            interface React
docs/                plan, avancement, résultats d'évaluation
docker/, docker-compose.yml      déploiement : Traefik, 2 services, interface, Qdrant, PostgreSQL
requirements/        dépendances par service (requirements.txt = tout, pour le développement)
```

## 1. Installation (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # puis remplacer JWT_SECRET et ADMIN_EMAIL
```

Interface : Node.js 20 ou plus.

```powershell
cd frontend
npm install
```

## 2. Données et index

Jeu **Fashion Product Images (Small)** sur Kaggle (44 000 produits : `styles.csv` + `images/`), à décompresser dans `data/raw/fashion-product-images-small/`. Citer sa licence dans le rapport.
Limite connue : le jeu ne contient pas de prix ; `price_mad` est généré de façon reproductible par catégorie.

```powershell
python scripts/prepare_data.py               # catalogue complet (ou --limit 3000 pour tester)
python scripts/build_index.py                # ≈ 35 min sur CPU, reprend où il s'est arrêté
python scripts/demo_search.py "robe bleue pour femme" --max-price 600
```

## 3. Lancer l'application en local (sans Docker)

Trois terminaux (`.venv` activé pour les deux premiers) :

```powershell
# Terminal 1 : service utilisateurs  ->  http://localhost:8001/docs
uvicorn user_service.main:app --app-dir src --port 8001 --reload

# Terminal 2 : service de recherche  ->  http://localhost:8000/docs
uvicorn search_service.main:app --app-dir src --port 8000 --reload

# Terminal 3 : interface  ->  http://localhost:5173
cd frontend
npm run dev
```

En local, Vite joue le rôle de la passerelle (il envoie chaque `/api/...` au bon service) et la base du service utilisateurs est un fichier SQLite (`data/app.db`). L'utilisateur qui s'inscrit avec `ADMIN_EMAIL` devient administrateur (page « Tableau de bord »).

## 4. Évaluation

```powershell
python scripts/make_testset.py               # 200 requêtes texte (FR + EN) + 50 requêtes image
python scripts/evaluate.py --bm25-weights 0 0.3 0.5 1
```

Arrêter le service de recherche avant (en mode Qdrant local, un seul programme peut ouvrir l'index). Résultats : `docs/EVALUATION.md`, détails dans `data/eval/per_query.csv`.

Avec DVC, les étapes 2 et 4 se lancent en une commande, qui ne refait que ce qui a changé :

```powershell
dvc repro
dvc metrics show
```

## 5. Tests

```powershell
pytest -q
cd frontend; npm run build
```

## 6. Déploiement avec Docker (microservices)

Prérequis : Docker Desktop, l'index déjà calculé (`data/processed/*.npy`) et un fichier `.env` avec `POSTGRES_PASSWORD`, `JWT_SECRET` et `INTERNAL_API_KEY`.

```powershell
docker compose up -d --build
docker compose run --rm search-service python scripts/build_index.py --reuse   # vecteurs -> Qdrant serveur
docker compose restart search-service
python scripts/demo_gateway.py                  # équilibrage de charge + limitation de débit
```

Application : http://localhost:8080 · Tableau de bord Traefik : http://localhost:8081
Prometheus : http://localhost:9090 · Grafana : http://localhost:3000 (admin / `GRAFANA_ADMIN_PASSWORD`)
Airflow (optionnel) : `docker compose --profile pipeline up -d --build airflow`, puis http://localhost:8088
Les deux instances du service de recherche chargent chacune les modèles CLIP (≈ 1 Go de RAM chacune) : `SEARCH_REPLICAS=1` dans `.env` si la machine manque de mémoire.
