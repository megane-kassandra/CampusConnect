#!/usr/bin/env bash
# fix-workflows-paths.sh — Déplace les workflows à la racine Git et corrige tous les chemins.
set -euo pipefail

cd "$HOME/Bureau/TP INF4057/CampusConnect/CampusConnect-auth_service"

GIT_ROOT="$(git rev-parse --show-toplevel)"
echo "Git root : $GIT_ROOT"

# ── 0. Sécurité : ne pas écraser de workflows existants à la racine
mkdir -p "$GIT_ROOT/.github/workflows"
EXISTING=$(ls -A "$GIT_ROOT/.github/workflows"/*.yml 2>/dev/null || true)
if [[ -n "$EXISTING" ]]; then
  echo "⚠  Workflows déjà présents à $GIT_ROOT/.github/workflows/ :"
  echo "$EXISTING"
  read -p "Écraser ? [y/N] " -n 1 -r; echo
  [[ $REPLY =~ ^[Yy]$ ]] || { echo "Abandon."; exit 1; }
fi

# ── 1. Déplacer les workflows
echo ""
echo "▶ Déplacement des workflows vers la racine Git..."
for f in .github/workflows/*.yml; do
  [[ -f "$f" ]] || continue
  base=$(basename "$f")
  echo "  $f → $GIT_ROOT/.github/workflows/$base"
  mv "$f" "$GIT_ROOT/.github/workflows/$base"
done

# ── 2. Nettoyer le dossier .github vide côté sous-projet
rmdir .github/workflows .github 2>/dev/null || true

# ── 3. Patcher les chemins dans chaque workflow
cd "$GIT_ROOT/.github/workflows"
echo ""
echo "▶ Correction des chemins dans les workflows..."

PREFIX="CampusConnect-auth_service"

for f in auth-quality.yml config-ci.yml eureka-ci.yml gateway-ci.yml; do
  [[ -f "$f" ]] || { echo "  (skip $f — absent)"; continue; }
  echo "  Patch $f..."

  for svc in auth_service config_service eureka_service gateway_service; do
    # paths filters : 'xxx_service/**' → 'CampusConnect-auth_service/xxx_service/**'
    sed -i "s|'${svc}/\*\*'|'${PREFIX}/${svc}/**'|g" "$f"
    # working-directory: xxx_service → working-directory: CampusConnect-auth_service/xxx_service
    sed -i "s|working-directory: ${svc}\$|working-directory: ${PREFIX}/${svc}|g" "$f"
    # context: xxx_service → context: CampusConnect-auth_service/xxx_service
    sed -i "s|context: ${svc}\$|context: ${PREFIX}/${svc}|g" "$f"
    # path: xxx_service/... → path: CampusConnect-auth_service/xxx_service/...
    sed -i "s|path: ${svc}/|path: ${PREFIX}/${svc}/|g" "$f"
  done
done

# ── 4. Vérification
echo ""
echo "▶ Vérification (chemins clés) :"
for f in auth-quality.yml config-ci.yml eureka-ci.yml gateway-ci.yml; do
  [[ -f "$f" ]] || continue
  echo ""
  echo "── $f ──"
  grep -nE "paths:|working-directory:|context:|path:" "$f" | head -12
done

# ── 5. Validation YAML
echo ""
echo "▶ Validation YAML :"
for f in *.yml; do
  python3 -c "import yaml; yaml.safe_load(open('$f')); print('  OK   $f')"
done

echo ""
echo "✅ Terminé. Pense à :"
echo "   git status"
echo "   git add CampusConnect-auth_service/.github CampusConnect/.github"
echo "   git commit -m 'ci: workflows à la racine + chemins corrigés'"
echo "   git push origin main"
