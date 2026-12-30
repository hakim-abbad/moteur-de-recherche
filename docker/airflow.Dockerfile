# Airflow (orchestration du pipeline) + DVC + dépendances du moteur, pour exécuter dvc.yaml.
FROM apache/airflow:3.1.5-python3.11

# git : DVC lit le dépôt (dvc.lock, historique des paramètres et des métriques)
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
USER airflow

# Le dossier du projet monté depuis Windows n'appartient pas à l'utilisateur airflow
RUN git config --global --add safe.directory '*'

# PyTorch CPU, puis le moteur et DVC. Airflow est réinstallé à sa version exacte pour que pip
# ne le mette pas à jour en résolvant les autres dépendances.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements/search.txt /tmp/requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt "dvc>=3.50"
