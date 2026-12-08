FROM python:3.12-slim
WORKDIR /app

# Installation de uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Copier les fichiers de dépendances
COPY pyproject.toml uv.lock ./

# Installer les dépendances (sans le mode dev)
RUN uv sync --frozen --no-dev

# Copier le reste du code
COPY . .

EXPOSE 8087
CMD ["uv", "run", "python", "manage.py", "runserver", "0.0.0.0:8087"]
