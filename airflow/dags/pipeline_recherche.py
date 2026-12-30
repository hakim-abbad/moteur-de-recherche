"""DAG Airflow : reconstruit l'index du moteur de recherche et l'évalue.

    verifier_donnees -> preparer -> indexer ----------> evaluer -> controle_qualite -> verifier_service
                                \\-> jeu_de_test ----/

Répartition des rôles :
- DVC sait QUOI recalculer : chaque tâche lance une étape de dvc.yaml (`dvc repro --single-item`),
  qui ne refait rien si ses dépendances (code, données, paramètres) n'ont pas changé.
- Airflow décide QUAND et DANS QUEL ORDRE : planification hebdomadaire, nouvelles tentatives,
  journaux par tâche, historique des exécutions, contrôle de qualité qui bloque la suite.

Lancement manuel avec un autre seuil : bouton « Trigger » puis {"min_ndcg": 0.4}.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from airflow.exceptions import AirflowFailException
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Param, dag, get_current_context, task

PROJECT_DIR = Path(os.environ.get("PROJECT_DIR", "/opt/project"))
SEARCH_SERVICE_URL = os.environ.get("SEARCH_SERVICE_URL", "http://search-service:8000")
log = logging.getLogger(__name__)


def dvc_stage(stage: str, **kwargs) -> BashOperator:
    """Une tâche Airflow = une étape du pipeline DVC."""
    return BashOperator(
        task_id=kwargs.pop("task_id", stage),
        bash_command=f"cd {PROJECT_DIR} && dvc repro --single-item {stage}",
        **kwargs,
    )


@dag(
    dag_id="pipeline_recherche",
    description="Préparation du catalogue, indexation CLIP dans Qdrant, évaluation",
    schedule="@weekly",                  # chaque dimanche à minuit ; aussi lançable à la main
    start_date=datetime(2026, 12, 28),
    catchup=False,                       # pas de rattrapage des semaines passées
    max_active_runs=1,                   # une seule indexation à la fois (Qdrant)
    default_args={"retries": 1, "retry_delay": timedelta(minutes=2)},
    params={"min_ndcg": Param(0.3, type="number", minimum=0, maximum=1,
                              description="nDCG@10 minimum de la recherche hybride")},
    tags=["dvc", "qdrant", "evaluation"],
    doc_md=__doc__,
)
def pipeline_recherche():

    @task
    def verifier_donnees() -> int:
        """Échoue tout de suite si les données brutes manquent (inutile d'aller plus loin)."""
        raw = PROJECT_DIR / "data" / "raw" / "fashion-product-images-small"
        if not (raw / "styles.csv").exists():
            raise AirflowFailException(f"styles.csv introuvable dans {raw} (faire `dvc pull`)")
        n_images = sum(1 for _ in (raw / "images").glob("*.jpg"))
        log.info("%d images trouvées", n_images)
        if n_images == 0:
            raise AirflowFailException("Aucune image dans data/raw/.../images")
        return n_images

    preparer = dvc_stage("prepare", task_id="preparer")
    indexer = dvc_stage("index", task_id="indexer", execution_timeout=timedelta(hours=3))
    jeu_de_test = dvc_stage("testset", task_id="jeu_de_test")
    evaluer = dvc_stage("evaluate", task_id="evaluer", execution_timeout=timedelta(hours=1))

    @task
    def controle_qualite() -> dict:
        """Porte de qualité : arrête le DAG si la recherche hybride est moins bonne que le seuil."""
        metrics = json.loads((PROJECT_DIR / "data" / "eval" / "metrics.json").read_text())
        hybrid = metrics["hybrid"]
        seuil = float(get_current_context()["params"]["min_ndcg"])
        log.info("hybride : nDCG@10 = %.3f, P@10 = %.3f (seuil %.2f)",
                 hybrid["ndcg@10"], hybrid["p@10"], seuil)
        if hybrid["ndcg@10"] < seuil:
            raise AirflowFailException(
                f"nDCG@10 = {hybrid['ndcg@10']:.3f} < {seuil} : nouvel index refusé")
        return {m: v["ndcg@10"] for m, v in metrics.items()}

    @task
    def verifier_service() -> None:
        """Le service de recherche voit-il le nouvel index ? Il charge le catalogue au démarrage :
        s'il a changé de taille, il faut redémarrer search-service."""
        report = json.loads((PROJECT_DIR / "data" / "processed" / "index_report.json").read_text())
        try:
            with urllib.request.urlopen(f"{SEARCH_SERVICE_URL}/health", timeout=5) as r:
                health = json.load(r)
        except OSError as e:
            log.warning("Service de recherche injoignable (%s) : rien à vérifier", e)
            return
        if health["products"] != report["products"]:
            log.warning("Le service sert %d produits, l'index en contient %d : "
                        "docker compose restart search-service", health["products"],
                        report["products"])
        else:
            log.info("Le service sert bien les %d produits indexés", report["products"])

    verifier_donnees() >> preparer >> [indexer, jeu_de_test]
    [indexer, jeu_de_test] >> evaluer >> controle_qualite() >> verifier_service()


pipeline_recherche()
