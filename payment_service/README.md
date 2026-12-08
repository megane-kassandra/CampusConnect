# Payment Service — CampusConnect

Microservice de gestion des paiements pour l'application CampusConnect. 
Développé avec Spring Boot 4, PostgreSQL et intégré avec l'agrégateur de paiement Fapshi (Mobile Money).

## 🏗️ Architecture

Ce service respecte l'architecture hexagonale (Ports & Adapters) et le pattern **Transactional Outbox** pour la communication asynchrone avec Kafka.

*   **Langage** : Java 17
*   **Framework** : Spring Boot 4.2.0
*   **Base de données** : PostgreSQL (port 5435)
*   **Message Broker** : Kafka (port 9092)
*   **Port applicatif** : 8088

## 🚀 Démarrage rapide (Développement)

### Prérequis
*   Java 17 (ou 21)
*   Docker & Docker Compose
*   Le **Config Server** (port 8888) et **Eureka** (port 8762) doivent être lancés.

### Lancement de l'infrastructure (Bases de données)
```bash
docker compose up -d
