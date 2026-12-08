# Timetable Service — CampusConnect

Microservice Django REST Framework pour créer les emplois du temps, attribuer les salles,
gérer les disponibilités des enseignants et détecter les conflits.

## Structure

`config/` contient la configuration Django. `timetables/` porte le domaine, les modèles,
l'API, l'administration Django et `services/conflicts.py`, qui centralise la détection des
chevauchements. Le service possède sa propre base PostgreSQL et ne dépend pas des tables
d'authentification : enseignants, salles et cours y sont référencés par leurs identifiants locaux.

## Démarrage

Prérequis : Python 3.12+, PostgreSQL 15+ et `uv` (ou `pip`). Créer une base `timetable_db`
et un utilisateur `timetable_user`, puis copier `.env.example` vers `.env` et renseigner le mot
de passe.

```bash
cd timetable_service
uv sync
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver 8084
```

Avec pip, installer `requirements.txt`, puis exécuter les mêmes commandes Django dans
l'environnement virtuel.

## API

Toutes les routes sont sous `/api/timetables/` et utilisent JSON :

| Méthode | Route | Rôle |
|---|---|---|
| GET/POST | `teachers/` | Lister/créer les enseignants |
| GET/PUT/PATCH/DELETE | `teachers/{id}/` | Gérer un enseignant |
| GET/POST | `rooms/` | Lister/créer les salles |
| GET/PUT/PATCH/DELETE | `rooms/{id}/` | Gérer une salle |
| GET/POST | `courses/` | Lister/créer les cours et leur groupe |
| GET/PUT/PATCH/DELETE | `courses/{id}/` | Gérer un cours |
| GET/POST | `/{id}/` et `/` | Consulter/créer/modifier/supprimer un créneau |
| GET | `conflicts/` | Auditer les conflits déjà présents |

Un créneau précise le cours, l'enseignant, la salle, le jour, les heures et, facultativement,
sa période de validité. La création ou modification renvoie HTTP 400 avec le détail des créneaux
en conflit si l'enseignant, la salle ou le groupe est déjà occupé. Les créneaux qui se suivent
sans se chevaucher sont acceptés. Filtres disponibles : `weekday`, `teacher`, `room`, `course`,
`class_group` (pour les créneaux), `class_group` (pour les cours) et `is_available` (pour les salles).
Les enseignants, salles et cours disposent aussi de recherche textuelle.

## Intégration à la Gateway

Le service écoute sur le port 8084. Pour l'exposer, ajouter une route `Path=/api/timetables/**`
vers l'URL du service dans la configuration de Spring Cloud Gateway. Cette configuration vit
dans le dépôt Config Server externe au présent dépôt.
