FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

# Version de uv épinglée (celle que vous utilisez en local)
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    EMBEDDING_CACHE_DIR=/app/models

# 1) Dépendances d'abord : cette couche reste en cache tant que
#    pyproject.toml / uv.lock ne changent pas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Modèles ensuite : téléchargés une fois, avant le code, donc pas retéléchargés
#    à chaque modification de src. Mêmes noms que dans core/config.py.
ARG EMBEDDING_MODEL=snowflake/snowflake-arctic-embed-m
ARG RERANKER_MODEL=Xenova/ms-marco-MiniLM-L-6-v2
RUN python -c "import os; from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; d = os.environ['EMBEDDING_CACHE_DIR']; TextEmbedding(model_name='$EMBEDDING_MODEL', cache_dir=d); TextCrossEncoder(model_name='$RERANKER_MODEL', cache_dir=d)"

# 3) Puis le code : change souvent, ne reconstruit que les couches suivantes.
COPY src ./src
RUN uv sync --frozen --no-dev

# 4) Migrations et corpus : le conteneur peut construire sa propre base.
COPY alembic.ini ./
COPY alembic ./alembic
COPY data/corpus ./data/corpus
COPY data/eval ./data/eval

# Ne pas exécuter en root dans le conteneur
RUN useradd --create-home appuser && chown -R appuser /app/models
USER appuser

# 5) Vérification rapide : les modèles sont déjà en cache, le conteneur démarre sans réseau.
RUN python -m copilot.providers.warmup

EXPOSE 8000
CMD ["uvicorn", "copilot.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
