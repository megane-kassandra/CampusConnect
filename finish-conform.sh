#!/usr/bin/env bash
# finish-conform.sh — Termine la restructuration là où conform-team.sh s'est arrêté
set -euo pipefail
cd "$HOME/Bureau/TP INF4057/CampusConnect"

echo "═══ Reprise de la restructuration ═══"
echo ""

# ─── 0. Vérifier qu'on est sur main ──────────────────────────
CURRENT=$(git rev-parse --abbrev-ref HEAD)
[[ "$CURRENT" == "main" ]] || { echo "⚠ pas sur main ($CURRENT)"; git checkout main; }

# ─── 1. Vérifier que auth_service/ a bien été déplacé ───────
echo "▶ Vérification de auth_service/ à la racine"
if [[ ! -f auth_service/manage.py ]]; then
  echo "  ❌ auth_service/manage.py absent — le git mv précédent a échoué"
  echo "  Restauration depuis le backup : git checkout backup-avant-conform-1796679747 -- CampusConnect-auth_service/auth_service"
  exit 1
fi
echo "  ✅ auth_service/ complet"

# ─── 2. Déplacer .env.config (non tracké → mv simple) ────────
echo ""
echo "▶ Déplacement .env.config (non tracké, mv simple)"
if [[ -f CampusConnect-auth_service/.env.config ]]; then
  [[ -f .env.config ]] && echo "  ⚠ .env.config existe déjà à la racine — garde la version racine"
  if [[ ! -f .env.config ]]; then
    mv CampusConnect-auth_service/.env.config ./.env.config
    echo "  ✅ .env.config déplacé"
  fi
else
  echo "  ℹ .env.config déjà déplacé ou absent"
fi

# ─── 3. Déplacer deploy/ et service_template/ (trackés) ─────
echo ""
echo "▶ Déplacement deploy/ et service_template/"
for f in deploy service_template; do
  if [[ -e "CampusConnect-auth_service/$f" ]]; then
    if [[ -e "$f" ]]; then
      echo "  ⚠ $f existe déjà à la racine — suppression nested"
      rm -rf "CampusConnect-auth_service/$f"
    else
      git mv "CampusConnect-auth_service/$f" "./$f"
      echo "  ✅ $f déplacé"
    fi
  fi
done

# ─── 4. README : version longue de nelson ────────────────────
echo ""
echo "▶ Remplacement README.md (version nelson, plus longue)"
if [[ -f CampusConnect-auth_service/README.md ]]; then
  OLD=$(wc -c < README.md 2>/dev/null || echo 0)
  NEW=$(wc -c < CampusConnect-auth_service/README.md)
  if [[ "$NEW" -gt "$OLD" ]]; then
    rm -f README.md
    mv CampusConnect-auth_service/README.md ./README.md
    git add README.md
    echo "  ✅ README.md remplacé (${OLD} → ${NEW} octets)"
  else
    echo "  ℹ README racine déjà plus complet (${OLD} ≥ ${NEW})"
  fi
fi

# ─── 5. Supprimer le conteneur vidé ─────────────────────────
echo ""
echo "▶ Nettoyage de CampusConnect-auth_service/"
if [[ -d CampusConnect-auth_service ]]; then
  # Lister ce qui reste
  REMAINING=$(find CampusConnect-auth_service -type f -not -path '*/.git/*' 2>/dev/null | wc -l)
  echo "  Fichiers restants : $REMAINING"
  if [[ "$REMAINING" -gt 0 ]]; then
    echo "  Contenu :"
    find CampusConnect-auth_service -type f -not -path '*/.git/*' | head -15
    read -rp "  Supprimer tout de même ? [y/N] " -n 1 r; echo
    if [[ "$r" != "y" && "$r" != "Y" ]]; then
      echo "  Abandon du nettoyage."
      exit 0
    fi
  fi
  # Untrack tout ce qui reste de ce dossier
  git rm -r --cached CampusConnect-auth_service 2>/dev/null || true
  rm -rf CampusConnect-auth_service
  echo "  ✅ CampusConnect-auth_service/ supprimé"
fi

# ─── 6. cloudflared : supprimer du disque (optionnel) ────────
echo ""
if git ls-files | grep -q cloudflared; then
  git rm --cached $(git ls-files | grep cloudflared) 2>/dev/null || true
fi
if [[ -f cloudflared ]]; then
  read -rp "  Supprimer cloudflared du disque ? [y/N] " -n 1 r; echo
  if [[ "$r" == "y" || "$r" == "Y" ]]; then
    rm -f cloudflared
    echo "  ✅ cloudflared supprimé du disque"
  else
    echo "  ℹ cloudflared conservé (untracked)"
  fi
fi
grep -q '^cloudflared$' .gitignore || echo "cloudflared" >> .gitignore

# ─── 7. Corriger les workflows CI ───────────────────────────
echo ""
echo "▶ Correction des workflows (retrait préfixe)"
if [[ -d .github/workflows ]]; then
  sed -i 's|CampusConnect-auth_service/||g' .github/workflows/*.yml
  echo "  Vérification auth-quality.yml :"
  grep -E 'paths:|working-directory:|context:' .github/workflows/auth-quality.yml | head -6
fi

# ─── 8. Compléter .gitignore ────────────────────────────────
echo ""
echo "▶ Complétion du .gitignore"
cat >> .gitignore << 'EOF'

# Scripts jetables (dev)
check-all.sh
diag-structure.sh
conform-team.sh
finish-conform.sh

# Logs
*.log

# Cloudflared (binaire re-téléchargeable, voir README)
cloudflared
EOF

# ─── 9. Bilan ───────────────────────────────────────────────
echo ""
echo "═══ Structure finale ═══"
ls -la | grep -vE '^total|^\.$|^\.\.$'

echo ""
echo "═══ git status ═══"
git status --short | head -30

echo ""
echo "✅ Restructuration terminée."
echo ""
echo "Étapes suivantes :"
echo "  1. Vérifier : ls auth_service/ config_service/ eureka_service/ gateway_service/"
echo "  2. Vérifier : grep -r 'CampusConnect-auth_service' .github/workflows/ || echo '✅ plus de préfixe'"
echo "  3. Vérifier : git ls-files | grep -E '\\.env$' || echo '✅ pas de .env'"
echo "  4. Committer : git add -A && git commit -m 'refactor: structure équipe (services à la racine)'"
echo "  5. Pousser : git push origin main"
