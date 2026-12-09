# Recherche multimodale pour une boutique en ligne

Projet du module *Développement et déploiement d'applications intelligentes* (EMSI, 5IA) — Sujet 10.

Trouver un produit **en le décrivant** (« robe bleue d'été », en français ou en anglais) ou **en envoyant une photo**, avec filtres de prix et de catégorie et suggestions de produits similaires.

## Approches comparées

| Méthode | Rôle |
|---|---|
| BM25 (mots-clés) | Solution simple de référence |
| Vectoriel multimodal (CLIP) | Approche principale : le texte est comparé aux images et aux descriptions |
| Hybride (vecteurs + BM25, fusion RRF) | Meilleure version visée |

## Structure

```
src/search_engine/   moteur de recherche (données, encodeurs, index, recherche)
scripts/             préparation des données, indexation, démo en ligne de commande
tests/               tests automatiques (sans téléchargement de modèle)
docs/PLAN.md         répartition des tâches et calendrier
data/                données (non versionnées)
```

## Installation (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

## Données

Jeu **Fashion Product Images (Small)** sur Kaggle (environ 44 000 produits : `styles.csv` + `images/`).
Le décompresser pour obtenir `data/raw/fashion-product-images-small/styles.csv` et `.../images/`.
Vérifier et citer la licence du jeu dans le rapport.

Limite connue : le jeu ne contient pas de prix. `price_mad` est généré de façon reproductible par catégorie (`price_is_synthetic = True`).

## Lancer

```powershell
python scripts/prepare_data.py --limit 3000   # échantillon pour tester vite sur CPU
python scripts/build_index.py                 # vecteurs + index Qdrant local
python scripts/demo_search.py "robe bleue pour femme" --max-price 600
python scripts/demo_search.py --image data/raw/fashion-product-images-small/images/15970.jpg
pytest -q
```

Le premier lancement télécharge les deux modèles CLIP (environ 1 Go au total).
