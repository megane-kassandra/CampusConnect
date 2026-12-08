# Payment Service (CampusConnect)

Spring Boot 4.2.0, Java 17, PostgreSQL, Kafka. Port 8088. Nom Eureka : `PAYMENT-SERVICE`.

## Démarrer

```bash
docker compose up -d                 # payment_db (5435) et Kafka (9092)
./run-dev.sh                         # http://localhost:8088/actuator/health
```

Ordre de démarrage : Config Server (8888) → Eureka (8761) → payment_db et Kafka → Payment Service → Gateway.

## Configuration

Valeurs non secrètes : dépôt de configuration (`payment-service.yml`, `-dev`, `-docker`).
Secrets : `.env` uniquement (`JWT_SECRET` identique à celui d'Auth, `SPRING_DATASOURCE_PASSWORD`,
`FAPSHI_API_USER`, `FAPSHI_API_KEY`).

Fournisseur de paiement : `app.payment.provider` = `mock` (par défaut, aucun argent réel) ou `fapshi` (Sandbox).

## Tests

```bash
./mvnw verify                        # Testcontainers (Docker requis) + rapport JaCoCo
# rapport : target/site/jacoco/index.html (objectif TP : 95 %)
```

## Ce qui est déjà en place

Projet, migration Flyway `V1` (paiements, historique des statuts, boîte d'envoi), Dockerfile,
`docker-compose.yml`, `run-dev.sh`, CI `.github/workflows/payment-ci.yml`.
Le code métier (couches `domain`, `application`, `web`, `infrastructure`) reste à écrire.

## Ne pas oublier

- Aucun `StripPrefix` dans la route Gateway : les chemins commencent par `/api/payments`.
- Le webhook Fapshi est public : traiter son contenu comme un simple déclencheur et confirmer le statut
  par `GET /payment-status/{transId}`.
