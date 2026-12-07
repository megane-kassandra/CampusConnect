#!/usr/bin/env bash
# conform-team.sh — Conforme la structure à origin/main (services à la racine)
set -euo pipefail
cd "$HOME/Bureau/TP INF4057/CampusConnect"

echo "═══ Conform-team : passage à la structure d'équipe ═══"
echo ""

# ─── 0. Sauvegarde branche ────────────────────────────────────
BR="backup-avant-conform-$(date +%s)"
git checkout -b "$BR" 2>/dev/null || true
git checkout main
echo "✅ Branche de sauvegarde : $BR"

# ─── 1. Vérifier état propre ─────────────────────────────────
if [[ -n "$(git status --porcelain)" ]]; then
  echo "⚠ Working tree non propre. Commits en cours :"
  git status --short
  echo ""
  read -rp "Continuer quand même ? [y/N] " -n 1 r; echo
  [[ "$r" == "y" || "$r" == "Y" ]] || { echo "Abandon."; exit 1; }
fi

# ─── 2. Déplacer auth_service (unique, nested) ────────────────
echo ""
echo "▶ Déplacement auth_service/ → racine"
[[ -d auth_service ]] && { echo "⚠ auth_service existe déjà à la racine"; exit 1; }
git mv CampusConnect-auth_service/auth_service ./auth_service

# ─── 3. Remplacer config/eureka/gateway par versions nested ───
echo ""
echo "▶ Remplacement des services Spring par versions nested"
for svc in config_service eureka_service gateway_service; do
  echo "  $svc/"
  # Supprimer racine (version origin/main)
  git rm -rf "$svc" 2>/dev/null || true
  rm -rf "$svc"
  # Déplacer nested → racine
  git mv "CampusConnect-auth_service/$svc" "./$svc"
done

# ─── 4. Déplacer les autres artefacts ────────────────────────
echo ""
echo "▶ Déplacement des artefacts complémentaires"
for f in docker-compose.yml .env.config deploy service_template; do
  if [[ -e "CampusConnect-auth_service/$f" ]]; then
    [[ -e "$f" ]] && { git rm -rf "$f" 2>/dev/null || true; rm -rf "$f"; }
    git mv "CampusConnect-auth_service/$f" "./$f"
    echo "  → $f"
  fi
done

# ─── 5. README principal : version nelson (longue) ───────────
echo ""
echo "▶ README.md (version nelson)"
if [[ -f CampusConnect-auth_service/README.md ]]; then
  OLD_SIZE=$(wc -c < README.md 2>/dev/null || echo 0)
  NEW_SIZE=$(wc -c < CampusConnect-auth_service/README.md)
  if [[ "$NEW_SIZE" -gt "$OLD_SIZE" ]]; then
    git mv README.md README-old.md 2>/dev/null || rm -f README.md
    git mv CampusConnect-auth_service/README.md ./README.md
    echo "  → README.md remplacé (${NEW_SIZE} octets)"
  fi
fi

# ─── 6. Supprimer le conteneur (dossier vidé) ────────────────
echo ""
echo "▶ Suppression du dossier CampusConnect-auth_service/"
if [[ -d CampusConnect-auth_service ]]; then
  # Ne pas perdre des fichiers non trackés utiles (docker-compose etc déjà déplacés)
  REM=$(find CampusConnect-auth_service -type f -not -path '*/.git/*' | wc -l)
  echo "  Fichiers restants : $REM"
  if [[ "$REM" -gt 0 ]]; then
    echo "  Contenu restant :"
    find CampusConnect-auth_service -type f | head -20
    read -rp "Supprimer tout de même ? [y/N] " -n 1 r; echo
    [[ "$r" == "y" || "$r" == "Y" ]] || { echo "Abandon."; exit 1; }
  fi
  rm -rf CampusConnect-auth_service
  echo "  ✅ Supprimé"
fi

# ─── 7. Supprimer cloudflared du disque ──────────────────────
echo ""
if [[ -f cloudflared ]]; then
  rm -f cloudflared
  echo "▶ cloudflared supprimé du disque (déjà git rm)"
fi
# Also if still inside a path
find . -maxdepth 2 -name cloudflared -type f -exec rm -f {} \; 2>/dev/null || true

# ─── 8. Corriger les workflows CI ────────────────────────────
echo ""
echo "▶ Correction des workflows (retrait du préfixe)"
sed -i 's|CampusConnect-auth_service/||g' .github/workflows/*.yml
sed -i 's|CampusConnect-auth_service||g' .github/workflows/*.yml

echo "  Vérification :"
grep -E 'paths:|working-directory:|context:' .github/workflows/auth-quality.yml | head -6

# ─── 9. Ignorer les scripts jetables ─────────────────────────
echo ""
echo "▶ .gitignore — scripts jetables + artefacts"
cat >> .gitignore << 'EOF'

# Scripts jetables (dev)
check-all.sh
diag-structure.sh
conform-team.sh
CampusConnect-auth_service/setup-ci-cd.sh

# Logs
*.log
EOF

# ─── 10. Bilan ───────────────────────────────────────────────
echo ""
echo "═══ Structure finale ═══"
ls -la

echo ""
echo "═══ git status ═══"
git status --short | head -30

echo ""
echo "✅ Étape 1 terminée. Vérifie la structure puis :"
echo "   git add -A"
echo "   git commit -m 'refactor: conformer à la structure d'équipe (services à la racine)'"
echo "   git push origin main"
echo ""
echo "⚠ Vérifie aussi que les workflows pointent correctement :"
echo "   cat .github/workflows/auth-quality.yml | grep -E 'paths:|working-directory:|context:'"
