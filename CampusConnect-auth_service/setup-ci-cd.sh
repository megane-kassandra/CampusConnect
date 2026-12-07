#!/usr/bin/env bash
# setup-ci-cd.sh — Configure GitHub Actions CI/CD pour les 4 services CampusConnect.
# Usage : ./setup-ci-cd.sh
# Idempotent : peut être relancé sans risque.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  CampusConnect — Setup CI/CD GitHub Actions"
echo "  Racine : $ROOT"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# ─────────────────────────────────────────────────────────────
# 0. Vérifications préalables
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Vérifications préalables..."

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "  ✗ Pas un dépôt Git. Abandon."
  exit 1
fi
echo "  ✓ Dépôt Git détecté"

for d in auth_service config_service eureka_service gateway_service; do
  if [[ ! -d "$d" ]]; then
    echo "  ✗ Dossier manquant : $d"
    exit 1
  fi
done
echo "  ✓ Les 4 services sont présents"

REMOTE_URL="$(git config --get remote.origin.url || true)"
if [[ -z "$REMOTE_URL" ]]; then
  echo "  ⚠ Aucun remote 'origin' configuré — GHCR poussera vers \${{ github.repository_owner }}"
else
  echo "  ✓ Remote origin : $REMOTE_URL"
fi

# ─────────────────────────────────────────────────────────────
# 1. Créer .github/workflows/
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Création du dossier .github/workflows/..."
mkdir -p .github/workflows
echo "  ✓ OK"

# ─────────────────────────────────────────────────────────────
# 2. Workflow Auth (Django + uv + PostgreSQL)
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Écriture de .github/workflows/auth-quality.yml..."
cat > .github/workflows/auth-quality.yml << 'YAML'
name: Auth Service — CI/CD

on:
  push:
    branches: [main]
    paths: ['auth_service/**', '.github/workflows/auth-quality.yml']
  pull_request:
    branches: [main]
    paths: ['auth_service/**', '.github/workflows/auth-quality.yml']

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{ github.repository_owner }}/campusconnect-auth
  PYTHON_VERSION: '3.12'

jobs:
  test:
    name: Tests + Couverture
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: auth_service
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: postgres
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: auth_test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
        ports:
          - 5432:5432

    env:
      DB_ENGINE: django.db.backends.postgresql
      DB_NAME: auth_test
      DB_USER: postgres
      DB_PASSWORD: postgres
      DB_HOST: localhost
      DB_PORT: '5432'
      CONFIG_SERVER_ENABLED: 'false'
      CONFIG_SERVER_REQUIRED: 'false'
      EUREKA_ENABLED: 'false'
      DJANGO_DEBUG: 'true'
      DJANGO_SECRET_KEY: 'ci-secret-key-for-tests-only'
      JWT_SECRET: 'ci-jwt-secret-for-tests-only'
      QR_SIGNING_KEY: 'ci-qr-secret-for-tests-only'
      BIOMETRIC_KEY: 'ci-biometric-key-for-tests-only'

    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v3
        with:
          version: '0.12.12'
          python-version: ${{ env.PYTHON_VERSION }}
          enable-cache: true

      - name: Sync dependencies
        run: uv sync --locked --no-install-project

      - name: Run migrations
        run: uv run python manage.py migrate --noinput

      - name: Run tests with coverage
        run: |
          uv run pytest \
            --junitxml=reports/pytest.xml \
            --cov=authentication \
            --cov=facial_auth \
            --cov=fingerprint_auth \
            --cov-branch \
            --cov-report=term-missing \
            --cov-report=xml:reports/coverage.xml \
            --cov-fail-under=95

      - name: Upload test reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: auth-test-reports
          path: auth_service/reports/
          retention-days: 7

  docker:
    name: Build & Push image
    needs: test
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write

    steps:
      - uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Log in to GHCR
        uses: docker/login-action@v3
        with:
          registry: ${{ env.REGISTRY }}
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Build and push
        uses: docker/build-push-action@v5
        with:
          context: auth_service
          push: true
          tags: |
            ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }}
            ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max
YAML
echo "  ✓ auth-quality.yml créé"

# ─────────────────────────────────────────────────────────────
# 3. Workflows Spring Boot (Config, Eureka, Gateway)
# ─────────────────────────────────────────────────────────────
write_spring_workflow() {
  local service_dir="$1"     # config_service / eureka_service / gateway_service
  local service_label="$2"   # "Config Server" / "Eureka Server" / "API Gateway"
  local image_suffix="$3"    # config / eureka / gateway
  local file=".github/workflows/${image_suffix}-ci.yml"

  cat > "$file" << YAML
name: ${service_label} — CI/CD

on:
  push:
    branches: [main]
    paths: ['${service_dir}/**', '.github/workflows/${image_suffix}-ci.yml']
  pull_request:
    branches: [main]
    paths: ['${service_dir}/**', '.github/workflows/${image_suffix}-ci.yml']

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: \${{ github.repository_owner }}/campusconnect-${image_suffix}

jobs:
  build-and-test:
    name: Build + Tests Maven
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: ${service_dir}

    steps:
      - uses: actions/checkout@v4

      - name: Set up JDK 21
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '21'
          cache: 'maven'

      - name: Build and test
        run: ./mvnw -B clean verify

      - name: Upload test reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: ${image_suffix}-test-reports
          path: ${service_dir}/target/surefire-reports/
          retention-days: 7

  docker:
    name: Build & Push image
    needs: build-and-test
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write

    steps:
      - uses: actions/checkout@v4

      - name: Set up JDK 21
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '21'
          cache: 'maven'

      - name: Package JAR
        run: ./mvnw -B -DskipTests package
        working-directory: ${service_dir}

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Log in to GHCR
        uses: docker/login-action@v3
        with:
          registry: \${{ env.REGISTRY }}
          username: \${{ github.actor }}
          password: \${{ secrets.GITHUB_TOKEN }}

      - name: Build and push
        uses: docker/build-push-action@v5
        with:
          context: ${service_dir}
          push: true
          tags: |
            \${{ env.REGISTRY }}/\${{ env.IMAGE_NAME }}:\${{ github.sha }}
            \${{ env.REGISTRY }}/\${{ env.IMAGE_NAME }}:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max
YAML
  echo "  ✓ ${image_suffix}-ci.yml créé"
}

write_spring_workflow "config_service"  "Config Server" "config"
write_spring_workflow "eureka_service"  "Eureka Server" "eureka"
write_spring_workflow "gateway_service" "API Gateway"   "gateway"

# ─────────────────────────────────────────────────────────────
# 4. Dockerfile minimal pour les services Spring (si absents)
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Vérification des Dockerfiles Spring..."

write_spring_dockerfile() {
  local dir="$1"
  local port="$2"
  local dockerfile="$dir/Dockerfile"

  if [[ -f "$dockerfile" ]]; then
    echo "  · $dir/Dockerfile déjà présent (skip)"
    return
  fi

  cat > "$dockerfile" << DOCKERFILE
FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY target/*.jar app.jar
EXPOSE ${port}
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \\
  CMD wget -qO- http://127.0.0.1:${port}/actuator/health || exit 1
ENTRYPOINT ["java","-jar","/app/app.jar"]
DOCKERFILE
  echo "  ✓ $dir/Dockerfile créé (port $port)"
}

write_spring_dockerfile "config_service"  "8888"
write_spring_dockerfile "eureka_service"  "8761"
write_spring_dockerfile "gateway_service" "8080"

# Note : Eureka n'a pas d'actuator selon le README, on adapte le healthcheck
if grep -q actuator eureka_service/pom.xml 2>/dev/null; then
  :
else
  # Eureka sans actuator → healthcheck sur le dashboard
  cat > eureka_service/Dockerfile << 'DOCKERFILE'
FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY target/*.jar app.jar
EXPOSE 8761
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD wget -qO- http://127.0.0.1:8761/ || exit 1
ENTRYPOINT ["java","-jar","/app/app.jar"]
DOCKERFILE
  echo "  ✓ eureka_service/Dockerfile ajusté (pas d'actuator → test sur /)"
fi

# ─────────────────────────────────────────────────────────────
# 5. Permissions mvnw exécutable
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Correction des permissions mvnw..."
for d in config_service eureka_service gateway_service; do
  if [[ -f "$d/mvnw" ]]; then
    chmod +x "$d/mvnw"
    git update-index --chmod=+x "$d/mvnw" 2>/dev/null || true
    echo "  ✓ $d/mvnw exécutable"
  fi
done

# ─────────────────────────────────────────────────────────────
# 6. .dockerignore pour les services Spring
# ─────────────────────────────────────────────────────────────
echo ""
echo "▶ Ajout des .dockerignore Spring (si absents)..."

for d in config_service eureka_service gateway_service; do
  if [[ ! -f "$d/.dockerignore" ]]; then
    cat > "$d/.dockerignore" << 'DOCKERIGNORE'
target/
.git/
.gitignore
*.md
.mvn/wrapper/maven-wrapper.jar.tmp
DOCKERIGNORE
    echo "  ✓ $d/.dockerignore créé"
  else
    echo "  · $d/.dockerignore déjà présent (skip)"
  fi
done

# ─────────────────────────────────────────────────────────────
# 7. Résumé final
# ─────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  ✅ Setup terminé"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📁 Fichiers créés/modifiés :"
echo ""
ls -1 .github/workflows/*.yml 2>/dev/null | sed 's/^/    /'
echo ""
for d in config_service eureka_service gateway_service; do
  [[ -f "$d/Dockerfile" ]]    && echo "    $d/Dockerfile"
  [[ -f "$d/.dockerignore" ]] && echo "    $d/.dockerignore"
done
echo ""
echo "📋 Étapes suivantes :"
echo ""
echo "  1. Vérifier le diff :        git status"
echo "  2. Committer :               git add .github/ config_service/ eureka_service/ gateway_service/"
echo "                               git commit -m 'ci: workflows GitHub Actions + Dockerfile Spring'"
echo "  3. Pousser :                 git push origin main"
echo "  4. Suivre les runs :         https://github.com/\$(git config --get remote.origin.url | sed 's|.*/||;s|.git$||')/actions"
echo "  5. Rendre les images publiques (optionnel) :"
echo "     GitHub → ton profil → Packages → chaque image → Package settings → Change visibility → Public"
echo ""
echo "⚠️  Premier run Auth : le seuil --cov-fail-under=95 va échouer"
echo "   si la couverture est encore à 94 %. Ajoute le test manquant"
echo "   (facial_auth/tests/test_download_face_models.py) ou baisse"
echo "   temporairement le seuil dans .github/workflows/auth-quality.yml."
echo ""
