#!/usr/bin/env bash
# diag-structure.sh — montre ce qui est tracké vs dupliqué
set -uo pipefail
cd "$HOME/Bureau/TP INF4057/CampusConnect"

echo "=== Structure racine ==="
ls -la

echo ""
echo "=== Structure CampusConnect-auth_service/ ==="
ls -la CampusConnect-auth_service/ 2>/dev/null || echo "(absent)"

echo ""
echo "=== Fichiers trackés dans Git par chemin racine ==="
git ls-files | awk -F/ '{
  if ($1 == "CampusConnect-auth_service") print "NESTED: " $1"/"$2
  else print "ROOT:   " $1
}' | sort | uniq -c | sort -rn | head -30

echo ""
echo "=== Doublons identifiés ==="
for svc in config_service eureka_service gateway_service; do
  if [[ -d "$svc" ]] && [[ -d "CampusConnect-auth_service/$svc" ]]; then
    echo "⚠ DOUBLON : $svc/ (racine) + CampusConnect-auth_service/$svc/ (nested)"
  fi
done

echo ""
echo "=== Fichiers à surveiller (pas de commit) ==="
git status --porcelain | grep -E '(\.env$|\.log$|\.venv/|htmlcov/|reports/|cloudflared)' | head

echo ""
echo "=== Branches configurées ==="
git branch -vv
