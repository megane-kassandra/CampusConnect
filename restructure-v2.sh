cd "$HOME/Bureau/TP INF4057/CampusConnect"

# Vérifier la structure
ls -d auth_service config_service eureka_service gateway_service
# → les 4 doivent apparaître

ls CampusConnect-auth_service 2>&1
# → "No such file or directory"

# Vérifier les workflows
grep -E 'paths:|working-directory:|context:' .github/workflows/auth-quality.yml
# → paths: ['auth_service/**', ...]
#   working-directory: auth_service
#   context: auth_service

# Vérifier pas de .env
git ls-files | grep '\.env$' || echo "✅ pas de .env"

# Commit + push
git add -A
git commit -m "refactor: structure équipe (services à la racine)

- auth_service/ déplacé depuis CampusConnect-auth_service/
- config/eureka/gateway remplacés par versions avec Dockerfile
- docker-compose.yml, deploy/, service_template/ à la racine
- cloudflared untracké (conservé sur disque)
- Workflows CI : préfixe retiré
- .gitignore complété (logs, scripts jetables)"

git push origin main
