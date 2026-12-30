# Supervision et pipeline : Prometheus, Grafana, DVC, Airflow

Quatre outils ajoutés autour des microservices, chacun avec un rôle précis :

| Outil | Question à laquelle il répond | Dans ce projet |
|---|---|---|
| **Prometheus** | « Que se passe-t-il en ce moment dans les services ? » | Lit `/metrics` de chaque instance toutes les 5 s, garde l'historique, évalue 5 règles d'alerte |
| **Grafana** | « Comment le montrer clairement ? » | Tableau de bord de 23 panneaux, créé automatiquement au démarrage |
| **DVC** | « Avec quelles données et quels paramètres ce résultat a-t-il été obtenu ? » | Versionne données, vecteurs, jeu de test et métriques ; pipeline `dvc.yaml` en 4 étapes |
| **Airflow** | « Quand et dans quel ordre relancer le pipeline ? » | DAG hebdomadaire qui lance les étapes DVC, avec contrôle de qualité |

```mermaid
flowchart LR
    subgraph Application
      T[Traefik] --> S1[search-service #1] & S2[search-service #2] & U[user-service]
    end
    P[(Prometheus)] -. lit /metrics toutes les 5 s .-> T & S1 & S2 & U
    G[Grafana] -->|PromQL| P
    A[Airflow] -->|dvc repro --single-item| D[Pipeline DVC]
    D -->|vecteurs| Q[(Qdrant)]
    S1 & S2 --> Q
```

Les deux parties sont indépendantes : la supervision regarde l'application qui tourne, le pipeline produit l'index qu'elle utilise.

## 1. Prometheus : les métriques

### Ce qui est mesuré

Chaque service expose `GET /metrics` (format texte de Prometheus), grâce à `prometheus-client` : `src/search_service/metrics.py` et `src/user_service/metrics.py`.

| Métrique | Type | Étiquettes | Sens |
|---|---|---|---|
| `http_requests_total` | Counter | service, method, route, status | Toutes les requêtes HTTP |
| `http_request_duration_seconds` | Histogram | service, method, route | Durée de traitement |
| `search_requests_total` | Counter | kind (text, image, similar), method | Recherches |
| `search_duration_seconds` | Histogram | kind, method | Durée d'une recherche (CLIP + Qdrant + fusion) |
| `search_empty_results_total` | Counter | kind, method | Recherches sans résultat |
| `search_history_total` | Counter | status (recorded, anonymous, degraded) | Enregistrement dans l'historique : `degraded` = service utilisateurs en panne |
| `user_service_breaker_state` | Gauge | — | 0 fermé, 1 demi-ouvert, 2 ouvert |
| `catalog_products` | Gauge | — | Produits chargés |
| `user_logins_total` | Counter | result (success, failure) | Connexions |
| `users_registered_total`, `feedback_total`, `searches_recorded_total` | Counter | — / relevant / kind | Activité métier |
| `process_*` | — | — | Mémoire et processeur de chaque processus |
| `traefik_*` | — | code, service, router | Métriques de la passerelle, dont les **429** de la limitation de débit |

Trois choix à savoir expliquer :

- **Modèle de route** comme étiquette (`/products/{product_id}`) et jamais l'URL réelle : sinon chaque produit créerait une nouvelle série et Prometheus exploserait en mémoire (« explosion de cardinalité »).
- **Histogrammes** pour les durées : une moyenne cache les requêtes lentes ; l'histogramme permet de calculer p50 et p95 avec `histogram_quantile`.
- **Un registre par service** : chaque microservice a ses propres métriques, sans code partagé entre les deux images.

### Découverte des instances

Le service de recherche tourne en plusieurs exemplaires. Prometheus les trouve avec `dns_sd_configs` : il demande au **DNS interne de Docker** les adresses de `search-service`, qui renvoie une IP par instance (`monitoring/prometheus/prometheus.yml`). Si on passe `SEARCH_REPLICAS` à 3, la nouvelle instance est lue sans rien modifier. C'est le même DNS que celui qui sert à la découverte de services entre microservices.

### Alertes (`monitoring/prometheus/alerts.yml`)

| Alerte | Condition |
|---|---|
| `ServiceIndisponible` | Une instance ne répond plus à Prometheus depuis 30 s |
| `CircuitBreakerOuvert` | Le circuit vers le service utilisateurs est ouvert depuis 10 s |
| `RechercheLente` | p95 des recherches texte > 500 ms pendant 1 min |
| `LimitationDeDebitFrequente` | Plus de 10 % des requêtes refusées en 429 |
| `EchecsDeConnexion` | Plus de 20 échecs de connexion par minute (essai de mots de passe) |

Elles sont visibles sur http://localhost:9090/alerts (états *inactive*, *pending*, *firing*). Pour les envoyer par mail ou Slack, il faudrait ajouter Alertmanager.

## 2. Grafana : le tableau de bord

Tout est déclaré par fichiers (*provisioning*) : la source de données Prometheus (`monitoring/grafana/provisioning/datasources/`) et le tableau de bord (`monitoring/grafana/dashboards/moteur-recherche.json`). Au démarrage, Grafana est prêt sans aucun clic, et le tableau de bord est versionné dans Git.

Sections du tableau de bord « Moteur de recherche multimodale » :

1. **Vue d'ensemble** : instances en ligne, état du service utilisateurs, circuit breaker (Fermé / Demi-ouvert / Ouvert), recherches par minute, produits indexés.
2. **Recherche** : débit par méthode, durée p50 et p95, enregistrement dans l'historique (recorded / anonymous / degraded), part de recherches sans résultat.
3. **Passerelle Traefik** : requêtes **par instance** (l'équilibrage de charge se voit), réponses par code HTTP (les 429), latence p95 vue de Traefik, erreurs 5xx.
4. **Utilisateurs** : connexions réussies et refusées, inscriptions, retours de pertinence.
5. **Système** : mémoire et processeur de chaque processus.

## 3. DVC : versionner données et résultats

Git n'est pas fait pour les gros fichiers (44 000 images, vecteurs de 90 Mo). DVC garde ces fichiers dans son cache (`.dvc/cache`) et ne met dans Git que de petits fichiers texte avec leur empreinte MD5 (`*.dvc`, `dvc.lock`). Un commit Git désigne donc une version précise du code **et** des données.

### Pipeline (`dvc.yaml`, paramètres dans `params.yaml`)

```
data/raw (dvc add) ─> prepare ─┬─> index ───┬─> evaluate ─> data/eval/metrics.json
                               └─> testset ─┘
```

| Étape | Commande | Sorties |
|---|---|---|
| `prepare` | `prepare_data.py` | `catalog.parquet` |
| `index` | `build_index.py` | vecteurs `.npy` + `index_report.json` (Qdrant rempli) |
| `testset` | `make_testset.py` | requêtes texte et image |
| `evaluate` | `evaluate.py` | `metrics.json` (métriques), `methods.csv` (graphique), `EVALUATION.md` |

`dvc repro` ne relance que les étapes dont une dépendance a changé, détectée par empreinte et non par date. Exemple vérifié : changer `testset.text` dans `params.yaml` relance `testset` seulement. Si le nouveau jeu de test est identique à l'ancien, `evaluate` est sauté.

### Mise en place (une fois, sur le PC de Hakim)

```powershell
pip install -r requirements.txt          # contient dvc
dvc init
dvc config core.analytics false
dvc add data/raw/fashion-product-images-small
# stockage partagé : un dossier OneDrive partagé avec Achraf
dvc remote add -d partage "C:\Users\hakim\OneDrive - Ecole Marocaine des Sciences de l'Ingénieur\dvc-store"
dvc repro                                # arrêter l'API avant (Qdrant local)
dvc push
git add .dvc .dvcignore dvc.yaml dvc.lock params.yaml data/raw/*.dvc data/eval data/processed/index_report.json
git commit -m "Pipeline DVC"
```

Achraf : `git pull`, puis il indique où le dossier OneDrive partagé se trouve sur son PC (réglage local, non versionné) et récupère exactement les mêmes données et vecteurs :

```powershell
dvc remote modify --local partage url "C:\Users\achraf\OneDrive - ...\dvc-store"
dvc pull
```

### Commandes de démonstration

```powershell
dvc dag                  # graphe des étapes
dvc status               # ce qui est à jour ou non
dvc params diff          # paramètres modifiés depuis le dernier commit
dvc metrics show         # métriques actuelles
dvc metrics diff         # comparaison avec le dernier commit
dvc plots show           # graphique nDCG@10 par méthode -> dvc_plots/index.html
```

## 4. Airflow : orchestrer et planifier

`airflow/dags/pipeline_recherche.py`, Airflow 3.1 :

```
verifier_donnees -> preparer -> [indexer, jeu_de_test] -> evaluer -> controle_qualite -> verifier_service
```

- **verifier_donnees** : échoue tout de suite si les images manquent.
- **preparer, indexer, jeu_de_test, evaluer** : chacune lance `dvc repro --single-item <étape>`. Le graphe d'Airflow reprend celui de DVC, et `indexer` et `jeu_de_test` peuvent tourner en parallèle.
- **controle_qualite** : lit `metrics.json` et **arrête le DAG** si le nDCG@10 de la recherche hybride est sous le seuil (paramètre `min_ndcg`, 0,3 par défaut, modifiable au lancement). Un index moins bon ne passe pas.
- **verifier_service** : compare le nombre de produits servis par `search-service` (`/health`) à celui de l'index, et signale s'il faut redémarrer le service.

Planification : `@weekly` (dimanche à minuit), `catchup=False` (pas de rattrapage), `max_active_runs=1` (une seule indexation à la fois), une nouvelle tentative après 2 min en cas d'échec.

**Partage des rôles DVC / Airflow** : DVC sait *quoi* recalculer (dépendances et cache), Airflow décide *quand* et *dans quel ordre*, et garde l'historique des exécutions et les journaux de chaque tâche. Vérifié : une deuxième exécution sans changement saute les 4 étapes DVC en quelques secondes.

### Lancer

```powershell
docker compose --profile pipeline up -d --build airflow
```

Interface : http://localhost:8088 (sans connexion, réglage de TP). Airflow tourne en mode `standalone` (serveur web, planificateur et exécution dans un seul conteneur, base SQLite) : suffisant pour une démo. En production, on utiliserait PostgreSQL et un exécuteur réparti (Celery ou Kubernetes). Dans Docker, l'indexation remplit directement le serveur Qdrant du compose. Pendant la reconstruction, la recherche ne renvoie rien : à faire hors des heures d'utilisation.

## 5. Démonstrations pour la soutenance

```powershell
docker compose up -d --build                        # application + Prometheus + Grafana
docker compose --profile pipeline up -d airflow     # Airflow (optionnel)
```

| Adresse | Outil |
|---|---|
| http://localhost:8080 | Application |
| http://localhost:8081 | Tableau de bord Traefik |
| http://localhost:9090 | Prometheus (Status > Targets, Alerts) |
| http://localhost:3000 | Grafana (admin / mot de passe de `.env`) |
| http://localhost:8088 | Airflow |

1. **Équilibrage de charge visible** : `python scripts/demo_gateway.py`, puis dans Grafana le panneau « Requêtes par instance » montre deux courbes proches.
2. **Limitation de débit** : la même commande provoque des 429, qui apparaissent dans « Réponses de la passerelle par code HTTP ».
3. **Panne et circuit breaker** : `docker compose stop user-service`, puis chercher connecté. Dans Grafana, « Service utilisateurs » passe à *Hors ligne*, « Circuit breaker » à *Ouvert*, et la courbe *degraded* monte. Dans Prometheus, les alertes `ServiceIndisponible` et `CircuitBreakerOuvert` passent à *firing*. Ensuite `docker compose start user-service` : tout revient au vert.
4. **DVC** : modifier `evaluate.bm25_weights` dans `params.yaml`, puis `dvc status`, `dvc repro` (seule `evaluate` est relancée) et `dvc metrics diff`.
5. **Airflow** : lancer le DAG avec `{"min_ndcg": 0.99}`. `controle_qualite` échoue en rouge et `verifier_service` n'est pas exécutée. Relancer avec le seuil par défaut : tout est vert.

## 6. Questions probables et réponses courtes

**Pourquoi Prometheus va-t-il chercher les métriques (pull) au lieu que les services les envoient (push) ?**
Prometheus contrôle le rythme, et une cible qui ne répond plus est détectée tout de suite (`up = 0`). Les services n'ont pas besoin de connaître l'adresse de Prometheus. Le push (Pushgateway) sert surtout aux tâches courtes qui n'existent pas assez longtemps pour être lues.

**Quelle différence entre Counter, Gauge et Histogram ?**
Un Counter ne fait que croître (requêtes), on en calcule le débit avec `rate()`. Une Gauge monte et descend (état du circuit). Un Histogram compte les valeurs par tranches, ce qui permet de calculer des percentiles.

**Pourquoi le p95 et pas la moyenne ?**
La moyenne cache les utilisateurs qui attendent longtemps. Le p95 dit : 95 % des recherches prennent moins que cette durée.

**Que fait `rate(http_requests_total[1m])` ?**
Le nombre moyen de requêtes par seconde sur la dernière minute, calculé à partir du compteur. Le calcul tient compte des remises à zéro quand un service redémarre.

**Grafana stocke-t-il les données ?**
Non. Grafana interroge Prometheus en PromQL à chaque rafraîchissement. Prometheus stocke les séries (7 jours ici).

**Comment Prometheus trouve-t-il les deux instances du service de recherche ?**
Par le DNS de Docker (`dns_sd_configs`) : le nom `search-service` renvoie une adresse IP par instance.

**Différence entre Git et DVC ?**
Git versionne le code et de petits fichiers texte. DVC versionne les gros fichiers en ne laissant dans Git que leur empreinte. `git checkout` d'un ancien commit suivi de `dvc checkout` redonne les données exactes de cette version.

**Différence entre `dvc.yaml` et `dvc.lock` ?**
`dvc.yaml` décrit le pipeline (étapes, dépendances, sorties) et s'écrit à la main. `dvc.lock` enregistre les empreintes de la dernière exécution, est généré par DVC et sert à savoir ce qui a changé.

**Pourquoi Airflow si DVC sait déjà enchaîner les étapes ?**
DVC ne planifie rien et ne garde pas d'historique d'exécution. Airflow ajoute la planification, les nouvelles tentatives, les journaux par tâche, le parallélisme, la porte de qualité et une interface pour suivre les exécutions.

**Qu'est-ce qu'un DAG ?**
Un graphe orienté sans cycle : les tâches et leurs dépendances. « Sans cycle » garantit que l'exécution se termine et qu'un ordre valide existe.

**Que signifie `catchup=False` ?**
Sans cette option, en activant le DAG, Airflow lancerait une exécution pour chaque semaine écoulée depuis `start_date`.

**Que se passe-t-il si une tâche échoue ?**
Elle est relancée une fois après 2 minutes (`retries=1`). Si elle échoue encore, les tâches suivantes ne sont pas lancées (*upstream_failed*). Pour `controle_qualite`, l'échec est voulu (`AirflowFailException`, sans nouvelle tentative).

**Pourquoi le pipeline est-il un conteneur séparé, avec un profil ?**
L'orchestration n'est pas nécessaire pour que l'application réponde. Le profil `pipeline` évite de lancer Airflow, qui est lourd, à chaque `docker compose up`.

**Limites actuelles ?**
Pas d'Alertmanager (les alertes ne sont pas envoyées) ; Airflow en mode `standalone` avec SQLite ; pas d'authentification sur les interfaces de supervision (réglage de TP) ; le service de recherche doit être redémarré si la taille du catalogue change.
