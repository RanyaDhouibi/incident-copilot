FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

# Version de uv épinglée (celle que vous utilisez en local)
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /app

# 1) Dépendances d'abord : cette couche reste en cache tant que
#    pyproject.toml / uv.lock ne changent pas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Puis le code : change souvent, ne reconstruit que cette couche.
COPY src ./src
RUN uv sync --frozen --no-dev

# 3) Migrations et corpus : le conteneur peut construire sa propre base.
COPY alembic.ini ./
COPY alembic ./alembic
COPY data/corpus ./data/corpus
COPY data/eval ./data/eval

ENV PATH="/app/.venv/bin:$PATH" \
    EMBEDDING_CACHE_DIR=/app/models

# Ne pas exécuter en root dans le conteneur
RUN useradd --create-home appuser && mkdir /app/models && chown appuser /app/models
USER appuser

# 4) Les modèles sont téléchargés ici, une fois : le conteneur démarre sans réseau.
RUN python -m copilot.providers.warmup

EXPOSE 8000
CMD ["uvicorn", "copilot.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
