# Plan et répartition des tâches

Objectif : version complète le **21 décembre**, marge et présentation jusqu'au 27.

- **Hakim : moteur de recherche** (données, embeddings, Qdrant, BM25, hybride, évaluation)
- **Achraf : application** (API, base de données, authentification, interface, Docker, tests d'intégration)
- **Ensemble** : jeu de test annoté, analyse des erreurs, rapport, démo

| Période | Hakim | Achraf |
|---|---|---|
| 9–11 déc. | ✅ Structure du projet, préparation des données, encodeurs, index Qdrant, recherche texte / image / BM25 / hybride, tests. Puis : télécharger le jeu, lancer l'indexation sur 3 000 produits, premiers essais | API FastAPI qui appelle `SearchEngine` : `/search/text`, `/search/image` (upload), `/products/{id}/similar`, validation des entrées, documentation OpenAPI |
| 12–14 déc. | Indexation complète, réglages (poids image/texte, nombre de candidats), 200 requêtes de test + 50 requêtes image | PostgreSQL : utilisateurs, historique des recherches, retours « pertinent / pas pertinent » ; authentification JWT |
| 15–17 déc. | Script d'évaluation : Recall@10, nDCG@10, MRR, temps de réponse ; comparaison BM25 / vectoriel / hybride | Interface web : barre de recherche, envoi de photo, filtres prix et catégorie, fiche produit, produits similaires |
| 18–20 déc. | Analyse des erreurs, reranking si le temps le permet, versions des modèles | Docker + docker-compose (API, Qdrant serveur, PostgreSQL), tests d'intégration, guide d'installation |
| 21–27 déc. | Rapport et démo (ensemble) | Rapport et démo (ensemble) |

## Contrat entre les deux parties

L'API n'utilise que ces méthodes de `search_engine.search.SearchEngine` :

- `search_text(query, filters, limit)`
- `search_image(image, filters, limit)` (chemin ou `PIL.Image`)
- `search_hybrid(query, filters, limit)`
- `search_bm25(query, filters, limit)`
- `similar_products(product_id, limit)`

Chaque méthode renvoie une liste de `SearchResult(product_id, score, payload)`. `Filters` porte la catégorie, le type d'article, le genre, la couleur et le prix min/max.
