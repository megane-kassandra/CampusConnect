#!/usr/bin/env bash
# Lance le Payment Service en développement (Config Server, Eureka, payment_db et Kafka doivent tourner).
cd "$(dirname "$0")" || exit 1
set -a
[ -f ../.env.config ] && source ../.env.config      # CONFIG_CLIENT_PASSWORD
[ -f .env ] && source .env
set +a
export SPRING_PROFILES_ACTIVE="${SPRING_PROFILES_ACTIVE:-dev}"
[ -n "${JWT_SECRET:-}" ] || { echo "JWT_SECRET vide dans .env (doit être celui d'auth_service)" >&2; exit 1; }
exec ./mvnw spring-boot:run
