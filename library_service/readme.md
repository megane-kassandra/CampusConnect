# 📚 Library Service — CampusConnect

Microservice de gestion de bibliothèque universitaire pour l'application **CampusConnect** (TP INF4057). Développé avec **Django 5** et **Django REST Framework (DRF)**, ce service gère le catalogue de livres, les emprunts, les retours par QR Code et les réservations.

---

## 🏗️ Architecture et Technologies

- **Langage / Framework** : Python 3.12, Django 5.2, Django REST Framework
- **Base de données** : PostgreSQL (Production/Docker) / SQLite (Développement local)
- **Gestionnaire de dépendances** : `uv`
- **Intégrations** : Spring Cloud Config Server (configuration), Eureka (découverte des services), API Gateway (Spring Cloud)

### 📊 Modèle de Données (Entities)

| Entité | Champs principaux | Relations |
| :--- | :--- | :--- |
| **Book** (Livre) | `id`, `title`, `author`, `isbn` (unique), `stock`, `image`, `description`, `category` | - |
| **Loan** (Emprunt) | `id`, `user_id`, `user_name`, `loan_date`, `due_date`, `return_date`, `status`, `qr_token`, `validated_by` | `book` (FK) |
| **Reservation** | `id`, `user_id`, `user_name`, `status`, `created_at` | `book` (FK) |

---

## ✨ Fonctionnalités Principales

1. **Gestion du Catalogue (CRUD)**
   - Ajout, modification et suppression de livres (réservé aux **ADMIN** et **LECTURER**).
   - Upload d'images de couverture et description.
   - Catégories (`ROMAN`, `SCIENCE`, `DROIT`, `INFORMATIQUE`, `AUTRE`).
2. **Système d'Emprunt**
   - Emprunt avec date de retour prévue (`due_date`) lorsque `stock > 0`. Décrémente le stock.
   - Génération d'un **QR Code unique** (`qr_token`) pour chaque emprunt.
3. **Retour par QR Code**
   - Validation du retour par scan du `qr_token` (réservé aux **ADMIN** et **LECTURER**).
   - Incrémente le stock du livre et passe le statut à `RENDU`.
4. **File d'Attente (Réservations)**
   - Réservation possible si le stock est à `0`.
   - Dès qu'un livre est retourné, le premier étudiant de la file (FIFO) passe au statut `NOTIFIE`.
5. **Sécurité**
   - Filtrage des emprunts : un étudiant ne voit que ses propres emprunts (`user_id`).
   - Permissions personnalisées (`core.permissions.IsAdminOrLecturer`) prêtes pour le JWT du service Auth.

---

## 🚀 Installation et Démarrage Rapide

### 1. Prérequis

- Python 3.12+ et `uv` installé.

### 2. Installation

```bash
cd library_service
uv sync
```

### 3. Variables d'environnement (`.env`)

Créez un fichier `.env` à la racine pour le développement local :

```env
DJANGO_SECRET_KEY=django-secret-key-for-library-dev-123456789
JWT_SECRET=ceci-est-un-secret-de-test-tres-long-pour-le-jwt-123456789
DB_ENGINE=sqlite
CONFIG_SERVER_ENABLED=false
EUREKA_ENABLED=false
```

### 4. Base de données & Lancement

```bash
# Créer les tables
uv run python manage.py makemigrations
uv run python manage.py migrate

# Lancer le serveur sur le port 8087
uv run python manage.py runserver 0.0.0.0:8087
```

### 5. Via Docker (Recommandé pour l'intégration)

Le service peut être intégré à votre `docker-compose.yml` global :

```yaml
  library-db:
    image: postgres:16
    environment:
      - POSTGRES_DB=library_db
      - POSTGRES_USER=library_user
      - POSTGRES_PASSWORD=library_pass_2026
    ports:
      - "5436:5432"

  library-service:
    build: ./library_service
    ports:
      - "8087:8087"
    environment:
      - DB_ENGINE=postgres
      - DB_NAME=library_db
      - DB_USER=library_user
      - DB_PASSWORD=library_pass_2026
      - DB_HOST=library-db
      - DB_PORT=5432
    depends_on:
      - library-db
```

---

## 🔌 Endpoints de l'API REST (DRF)

Toutes les routes sont préfixées par `/api/library/`. Les réponses sont au format JSON.

### 📖 Livres (Books)

1. **Lister les livres (avec filtres)**
   `GET /api/library/books/`
   Paramètres optionnels : `?search=python&category=SCIENCE`

   Réponse (`200 OK`) :
   ```json
   {
     "count": 1,
     "results": [
       {
         "id": 1,
         "title": "Apprendre Python",
         "author": "John Doe",
         "isbn": "1234567890",
         "stock": 5,
         "category": "INFORMATIQUE",
         "description": "Un excellent livre.",
         "image": "/media/books/python.jpg"
       }
     ]
   }
   ```

2. **Ajouter un livre (Admin/Lecturer)**
   `POST /api/library/books/`

   Payload :
   ```json
   {
     "title": "Nouveau Livre",
     "author": "Auteur",
     "isbn": "9999999999",
     "stock": 3,
     "category": "ROMAN",
     "description": "Résumé..."
   }
   ```
   Réponse (`201 Created`) : Retourne l'objet créé.

3. **Modifier / Supprimer**
   - `PUT /api/library/books/{id}/` (Modification complète)
   - `PATCH /api/library/books/{id}/` (Modification partielle)
   - `DELETE /api/library/books/{id}/` (Suppression)

### 🤝 Emprunts (Loans)

1. **Voir les emprunts**
   `GET /api/library/loans/`
   *(Si le rôle est `STUDENT`, ne renvoie que ses emprunts. Si `ADMIN` ou `LECTURER`, renvoie tout.)*

2. **Créer un emprunt**
   `POST /api/library/loans/`

   Payload :
   ```json
   {
     "book": 1,
     "user_name": "Jean Etudiant",
     "due_date": "2026-12-20"
   }
   ```

3. **Valider un retour par QR Code (Admin/Lecturer)**
   `POST /api/library/loans/return/`

   Payload :
   ```json
   {
     "qr_token": "cc-qr-9f82b1c4-7a3e-4e11-8d01-123456789abc"
   }
   ```

### 📌 Réservations (Reservations)

1. **Voir la file d'attente**
   `GET /api/library/reservations/`

2. **Réserver un livre**
   `POST /api/library/reservations/`

   Payload :
   ```json
   {
     "book": 1,
     "user_name": "Jean Etudiant"
   }
   ```

---

## 🔒 Sécurité et Rôles (Mock vs JWT)

Actuellement, pour faciliter les tests, le système utilise un système de rôles simulé accessible dans l'interface web (bouton en haut à droite).

- **STUDENT** : Peut emprunter, réserver et voir uniquement ses emprunts.
- **LECTURER** : Peut faire tout ce qu'un étudiant fait, + ajouter/modifier des livres, + scanner les retours.
- **ADMIN** : Accès total.

*Note pour l'intégration future* : La classe `core.permissions.IsAdminOrLecturer` est déjà prête. Il suffira de remplacer la logique de session par le décodage du token JWT (`Authorization: Bearer <token>`) fourni par le service Auth.

---

## 🖥️ Interface Web (Bonus)

Une interface HTML (Bootstrap) est fournie pour tester le service sans avoir à utiliser Postman :

- Catalogue : `http://localhost:8087/web/`
- Emprunts & QR Codes : `http://localhost:8087/web/loans/`
- File d'attente : `http://localhost:8087/web/reservations/`
- Scanner un retour : `http://localhost:8087/web/scan-return/`

---

## 🧪 Tests

```bash
uv run pytest
```

*Documentation technique générée pour le TP INF4057 — CampusConnect.*
