#!/usr/bin/env bash
# check-all.sh — Diagnostique et corrige la configuration CI/CD CampusConnect
#
# Usage :
#   ./check-all.sh           # diagnostic seul (safe, ne modifie rien)
#   ./check-all.sh --apply   # corrige ce qui manque (avec confirmations)

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUB="CampusConnect-auth_service"
AUTH="$SUB/auth_service"
APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

PASS=0; FAIL=0; FIXED=0
FAILED=()

# ─── Couleurs ────────────────────────────────────────────────
if [[ -t 1 ]]; then
  C_OK=$'\033[32m'; C_NO=$'\033[31m'; C_WARN=$'\033[33m'
  C_INFO=$'\033[36m'; C_B=$'\033[1m'; C_RST=$'\033[0m'
else
  C_OK=; C_NO=; C_WARN=; C_INFO=; C_B=; C_RST=
fi

# ─── Helpers ─────────────────────────────────────────────────
section() { echo; echo "${C_B}━━━ $1 ━━━${C_RST}"; }

check() {
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then
    echo "  ${C_OK}✅${C_RST} $label"
    ((PASS++))
    return 0
  else
    echo "  ${C_NO}❌${C_RST} $label"
    ((FAIL++))
    FAILED+=("$label")
    return 1
  fi
}

# Fix simple : applique la commande, compte comme résolu
fix_simple() {
  local label="$1"; shift
  if [[ $APPLY -eq 0 ]]; then
    echo "     ${C_WARN}→ fix disponible : $label${C_RST}"
    return
  fi
  echo "     ${C_INFO}→ correction : $label${C_RST}"
  if "$@" >/dev/null 2>&1; then
    echo "     ${C_OK}✅ corrigé${C_RST}"
    ((FIXED++))
  else
    echo "     ${C_NO}⚠ échec de la correction${C_RST}"
  fi
}

confirm() {
  local q="$1"
  if [[ $APPLY -eq 0 ]]; then
    return 1
  fi
  read -rp "  ${C_WARN}$q [y/N] ${C_RST}" -n 1 r
  echo
  [[ "$r" == "y" || "$r" == "Y" ]]
}

# ─── Header ──────────────────────────────────────────────────
echo "${C_B}═══════════════════════════════════════════════════════════${C_RST}"
echo "${C_B}  CampusConnect — Diagnostic / Correctif${C_RST}"
echo "${C_B}  Mode : $([[ $APPLY -eq 1 ]] && echo 'APPLY (corrige)' || echo 'DRY-RUN (lecture seule)')${C_RST}"
echo "${C_B}  Racine : $ROOT${C_RST}"
echo "${C_B}═══════════════════════════════════════════════════════════${C_RST}"

cd "$ROOT"

# ═════════════════════════════════════════════════════════════
# 1. CONTEXTE GIT
# ═════════════════════════════════════════════════════════════
section "1. Contexte Git"

check "Dépôt Git détecté" \
  git rev-parse --git-dir

check "Pas de conflit Git en cours" \
  bash -c '! test -f .git/MERGE_HEAD && ! test -d .git/rebase-merge && ! test -d .git/rebase-apply'

check "Branche = main" \
  bash -c '[[ "$(git rev-parse --abbrev-ref HEAD)" == "main" ]]'

if ! git rev-parse --verify main >/dev/null 2>&1; then
  fix_simple "créer branche main" \
    bash -c "git checkout -b main 2>/dev/null || git checkout main"
elif [[ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]]; then
  fix_simple "basculer sur main" git checkout main
fi

check "origin configuré" \
  bash -c 'git config --get remote.origin.url'

check "origin/main existe" \
  bash -c 'git fetch origin --quiet && git rev-parse --verify origin/main'

# Vérifier si main local est en retard/divergent
if git rev-parse --verify origin/main >/dev/null 2>&1 && \
   git rev-parse --verify main >/dev/null 2>&1; then
  BEHIND=$(git rev-list --count main..origin/main 2>/dev/null || echo 0)
  AHEAD=$(git rev-list --count origin/main..main 2>/dev/null || echo 0)
  if [[ "$BEHIND" -gt 0 && "$AHEAD" -gt 0 ]]; then
    echo "  ${C_WARN}⚠${C_RST} main divergent (local +$AHEAD, remote +$BEHIND commits)"
    if confirm "Faire 'git merge origin/main' maintenant ?"; then
      git merge origin/main -m "merge: origin/main → main local" || \
        echo "  ${C_NO}⚠ merge échoué — résoudre manuellement${C_RST}"
    fi
  elif [[ "$BEHIND" -gt 0 ]]; then
    echo "  ${C_WARN}⚠${C_RST} main en retard de $BEHIND commit(s) sur origin/main"
    if confirm "Faire 'git merge --ff-only origin/main' ?"; then
      git merge --ff-only origin/main 2>/dev/null || \
        echo "  ${C_NO}⚠ merge ff impossible — divergence${C_RST}"
    fi
  elif [[ "$AHEAD" -gt 0 ]]; then
    echo "  ${C_INFO}ℹ${C_RST} main en avance de $AHEAD commit(s) (prêt à push)"
  fi
fi

check "Aucun .env réel non ignoré" \
  bash -c '! git status --porcelain 2>/dev/null | grep -qE "\.env$"'

check "Aucun .env tracké dans Git" \
  bash -c '! git ls-files | grep -qE "\.env$"'

# ═════════════════════════════════════════════════════════════
# 2. FICHIERS CRITIQUES
# ═════════════════════════════════════════════════════════════
section "2. Fichiers critiques"

check "Dockerfile Auth existe" \
  test -f "$AUTH/Dockerfile"

check "Dockerfile contient 'chown -R app:app /app'" \
  grep -q "chown -R app:app /app" "$AUTH/Dockerfile"

check ".dockerignore Auth exclut .env" \
  bash -c "grep -qE '^\.env$' '$AUTH/.dockerignore' 2>/dev/null"

check "Dockerfile Config existe" \
  test -f "$SUB/config_service/Dockerfile"

check "Dockerfile Eureka existe" \
  test -f "$SUB/eureka_service/Dockerfile"

check "Dockerfile Gateway existe" \
  test -f "$SUB/gateway_service/Dockerfile"

check "mvnw Config exécutable (bit +x dans Git)" \
  bash -c "git ls-files -s '$SUB/config_service/mvnw' | grep -q '^100755'"

check "mvnw Eureka exécutable" \
  bash -c "git ls-files -s '$SUB/eureka_service/mvnw' | grep -q '^100755'"

check "mvnw Gateway exécutable" \
  bash -c "git ls-files -s '$SUB/gateway_service/mvnw' | grep -q '^100755'"

# ═════════════════════════════════════════════════════════════
# 3. WORKFLOWS CI/CD
# ═════════════════════════════════════════════════════════════
section "3. Workflows GitHub Actions"

for wf in auth-quality config-ci eureka-ci gateway-ci; do
  check ".github/workflows/$wf.yml existe" \
    test -f ".github/workflows/$wf.yml"
done

check "auth-quality.yml a DB_ENGINE: postgres" \
  bash -c "grep -qE 'DB_ENGINE:\s+postgres\s*$' .github/workflows/auth-quality.yml"

# Corriger DB_ENGINE si mauvais
if ! grep -qE 'DB_ENGINE:\s+postgres\s*$' .github/workflows/auth-quality.yml 2>/dev/null; then
  fix_simple "DB_ENGINE: django.db.backends.postgresql → postgres" \
    sed -i 's|DB_ENGINE: django.db.backends.postgresql|DB_ENGINE: postgres|' \
           .github/workflows/auth-quality.yml
fi

# Vérifier la longueur des secrets CI
if [[ -f .github/workflows/auth-quality.yml ]]; then
  for k in DJANGO_SECRET_KEY JWT_SECRET QR_SIGNING_KEY; do
    LEN=$(grep -oE "$k:\s+'[^']+'" .github/workflows/auth-quality.yml | \
          sed -E "s/.*:\s+'//; s/'$//" | awk '{print length}')
    if [[ -n "$LEN" && "$LEN" -lt 32 ]]; then
      echo "  ${C_NO}❌${C_RST} $k trop court ($LEN < 32)"
      ((FAIL++)); FAILED+=("$k trop court")
    else
      echo "  ${C_OK}✅${C_RST} $k ≥ 32 chars (len=$LEN)"
      ((PASS++))
    fi
  done
fi

check "auth-quality.yml a --cov-fail-under" \
  grep -q -- '--cov-fail-under' .github/workflows/auth-quality.yml

# Vérifier la valeur de --cov-fail-under
COV_MIN=$(grep -oE -- '--cov-fail-under=[0-9]+' .github/workflows/auth-quality.yml 2>/dev/null | head -1 | cut -d= -f2)
if [[ -n "$COV_MIN" ]]; then
  echo "  ${C_INFO}ℹ${C_RST} Seuil couverture CI : ${COV_MIN}%"
fi

# ═════════════════════════════════════════════════════════════
# 4. TESTS
# ═════════════════════════════════════════════════════════════
section "4. Tests"

check "test_remote_config.py existe" \
  test -f "$AUTH/authentication/tests/test_remote_config.py"

check "test_tp_contract.py existe" \
  test -f "$AUTH/authentication/tests/test_tp_contract.py"

check "pytest.ini présent" \
  test -f "$AUTH/pytest.ini"

check "uv.lock présent" \
  test -f "$AUTH/uv.lock"

# Compter les tests (seulement si uv est dispo et le venv OK)
if command -v uv >/dev/null && [[ -f "$AUTH/uv.lock" ]]; then
  NB_TESTS=$( (cd "$AUTH" && uv run pytest --collect-only -q 2>/dev/null | grep -cE '^test_' || echo 0) )
  if [[ "$NB_TESTS" -ge 80 ]]; then
    echo "  ${C_OK}✅${C_RST} $NB_TESTS tests collectés (≥ 80)"
    ((PASS++))
  else
    echo "  ${C_NO}❌${C_RST} seulement $NB_TESTS tests collectés"
    ((FAIL++))
  fi
fi

# ═════════════════════════════════════════════════════════════
# 5. QUALITY/
# ═════════════════════════════════════════════════════════════
section "5. Scripts qualité"

for f in run_quality.sh run_hey.sh coverage.ini auth-load.jmx auth.postman_collection.json; do
  check "quality/$f existe" \
    test -f "$AUTH/quality/$f"
done

check "quality/ ne contient pas d'artefacts lourds" \
  bash -c "! find '$AUTH/quality' -name '*.xml' -o -name 'coverage.xml' 2>/dev/null | grep -q ."

# ═════════════════════════════════════════════════════════════
# 6. DOCS/RÉSULTATS
# ═════════════════════════════════════════════════════════════
section "6. Snapshot résultats (docs/resultats/)"

check "docs/resultats/ existe" \
  test -d "docs/resultats"

check "docs/resultats/README.md existe" \
  test -f "docs/resultats/README.md"

if [[ $APPLY -eq 1 ]] && [[ ! -d docs/resultats ]]; then
  echo "  ${C_INFO}→ création du dossier docs/resultats/${C_RST}"
  mkdir -p docs/resultats
  cat > docs/resultats/README.md << 'EOF'
# Résultats de tests — CampusConnect Auth Service

Snapshot des résultats. Voir aussi les artifacts GitHub Actions.

| Fichier | Source |
|---|---|
| `coverage-summary.txt` | `pytest --cov-report=term-missing` |
| `pytest-summary.txt` | `pytest --collect-only -q` |
| `hey-health.txt` | `hey -n 5000 -c 100 /health` |
EOF
  ((FIXED++))
fi

# ═════════════════════════════════════════════════════════════
# 7. .GITIGNORE
# ═════════════════════════════════════════════════════════════
section "7. .gitignore"

GI_OK=1
for pattern in 'htmlcov/' 'reports/' '.coverage' '*.log' '.env'; do
  if ! grep -qE "^${pattern//\//\\/}$" .gitignore 2>/dev/null; then
    GI_OK=0
    echo "  ${C_NO}❌${C_RST} .gitignore ne contient pas : $pattern"
    ((FAIL++)); FAILED+=("gitignore manque $pattern")
  fi
done
if [[ $GI_OK -eq 1 ]]; then
  echo "  ${C_OK}✅${C_RST} .gitignore couvre tous les artefacts"
  ((PASS++))
fi

if [[ $GI_OK -eq 0 ]]; then
  fix_simple "compléter .gitignore" bash -c "cat >> .gitignore << 'EOF'

htmlcov/
reports/
.coverage
coverage.xml
.pytest_cache/
*.log
!docs/resultats/*.txt
!docs/resultats/*.html
EOF
"
fi

# ═════════════════════════════════════════════════════════════
# 8. COMMIT & PUSH (si --apply et tout OK)
# ═════════════════════════════════════════════════════════════
section "8. Commit & push"

NB_CHANGES=$(git status --porcelain 2>/dev/null | wc -l)
echo "  ${C_INFO}ℹ${C_RST} $NB_CHANGES fichier(s) modifié(s) ou non suivi(s)"

if [[ "$NB_CHANGES" -eq 0 ]]; then
  echo "  ${C_OK}✅${C_RST} Working tree propre"
  ((PASS++))
else
  echo "  ${C_WARN}⚠${C_RST} Working tree non propre — voir ci-dessous"
  git status --short | head -20
fi

# Dernière vérif critique : aucun .env dans les fichiers à ajouter
if git status --porcelain | grep -E '\.env$' >/dev/null 2>&1; then
  echo "  ${C_NO}⛔ .env DÉTECTÉ — refus de committer${C_RST}"
  echo "  Retirer avec : git reset HEAD <fichier>"
  FAIL=$((FAIL + 1))
elif [[ $APPLY -eq 1 ]] && [[ "$NB_CHANGES" -gt 0 ]]; then
  if confirm "Ajouter les fichiers pertinents et committer ?"; then
    git add \
      .github/ \
      .gitignore \
      docs/ \
      "$SUB/auth_service/Dockerfile" \
      "$SUB/auth_service/.dockerignore" \
      "$SUB/auth_service/.gitignore" \
      "$SUB/auth_service/.env.central.example" \
      "$SUB/auth_service/requirements.txt" \
      "$SUB/auth_service/uv.lock" \
      "$SUB/auth_service/authentication/" \
      "$SUB/auth_service/config/" \
      "$SUB/auth_service/quality/" \
      "$SUB/config_service/" \
      "$SUB/eureka_service/" \
      "$SUB/gateway_service/" \
      "$SUB/docker-compose.yml" \
      "$SUB/run-config-server.sh" \
      "$SUB/config-repo/" 2>/dev/null

    git commit -m "ci: configuration fonctionnelle + tests + snapshot résultats" || \
      echo "  ${C_WARN}⚠ rien à committer${C_RST}"

    if confirm "Pousser sur origin/main maintenant ?"; then
      git push -u origin main
    fi
  fi
fi

# ═════════════════════════════════════════════════════════════
# BILAN
# ═════════════════════════════════════════════════════════════
echo
echo "${C_B}═══════════════════════════════════════════════════════════${C_RST}"
echo "${C_B}  BILAN${C_RST}"
echo "${C_B}═══════════════════════════════════════════════════════════${C_RST}"
echo "  ${C_OK}✅ OK    : $PASS${C_RST}"
echo "  ${C_NO}❌ Échecs : $FAIL${C_RST}"
[[ $APPLY -eq 1 ]] && echo "  ${C_INFO}🔧 Fixés : $FIXED${C_RST}"

if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo
  echo "  ${C_B}Éléments à traiter :${C_RST}"
  for f in "${FAILED[@]}"; do echo "    • $f"; done
fi

echo
if [[ $FAIL -eq 0 ]]; then
  echo "  ${C_OK}🎉 Tout est en ordre.${C_RST}"
  exit 0
elif [[ $APPLY -eq 0 ]]; then
  echo "  ${C_WARN}Relance avec --apply pour corriger automatiquement.${C_RST}"
  echo "  ${C_WARN}Attention : lis d'abord le rapport ci-dessus.${C_RST}"
  exit 1
else
  echo "  ${C_WARN}Certains problèmes persistent après correction.${C_RST}"
  exit 1
fi
