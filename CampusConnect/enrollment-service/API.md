# Contrat du service d’inscription V1

Entrée par la Gateway sous /api/enrollments/v1. Les routes ci-dessous sont relatives à ce préfixe. Les dates de dépôt sont des instants ISO 8601. Dans le portail, elles s’affichent dans le fuseau Africa/Douala. La liste publique inclut les campagnes publiées ou fermées et peut être filtrée par yearId, yearCode, offeringId, facultyCode, programCode, type et status.

| Méthode et route | Accès | Données et résultat |
|---|---|---|
| GET /campaigns | Public | Page de campagnes, 200. ADMIN peut utiliser includeDrafts=true. |
| GET /campaigns/{id} | Public après publication | Campagne et ETag, 200. |
| POST /campaigns | ADMIN | Code, yearId, offeringId, opensAt, closesAt, settings, policy. 201 avec Location et ETag. |
| PATCH /campaigns/{id} | ADMIN | Horaires, paramètres et politique en brouillon. Une prorogation publiée exige closesAt, reason et reference. 200. |
| POST /campaigns/{id}/publish ou /close | ADMIN | reason et reference facultative. 200. |
| GET ou PUT /campaigns/{id}/catalog | ADMIN | Lecture ou import d’un catalogue versionné sous forme {terms}. 200. |
| GET /applications | Étudiant ou ADMIN | Page filtrée par campaignId, status, from (inclus), to (exclu) et q. 200. |
| POST /applications | Étudiant ou ADMIN | campaignId, type, fields facultatif. Au guichet, applicant avec firstName, lastName et email facultatif. 201 avec Location et ETag. |
| GET ou PATCH /applications/{id} | Titulaire ou ADMIN | Lecture, ou mise à jour {fields} du brouillon ou des champs autorisés en correction. 200. |
| POST /applications/{id}/documents | Titulaire ou ADMIN | Multipart file et type. PDF passif, PNG ou JPEG, limite 5 Mio. 201 et ETag du dossier. |
| GET /applications/{id}/documents/{docId}/content | Titulaire ou ADMIN | Pièce privée en téléchargement. Lecture par un agent auditée. |
| POST /applications/{id}/submit | Titulaire ou ADMIN | Dépôt ou resoumission. Corps vide. 200. |
| POST /applications/{id}/withdraw | Titulaire ou ADMIN | Retrait motivé avec reason. 200. |
| POST /applications/{id}/review | ADMIN | Prise en charge d’un dossier soumis. Corps vide. 200. |
| POST /applications/{id}/decision | ADMIN | decision, reason ou reference. Pour REQUEST_CHANGES, targets et deadline. Pour APPROVE, retakeSubjectIds facultatif. 200. |
| PUT /applications/{id}/student-link | ADMIN | studentId. Lien vérifié auprès de Student. 200. |
| PUT /applications/{id}/checks/{type} | ADMIN | status, reference, verifiedOn et reason. Référence et date obligatoires pour VERIFIED, motif pour REJECTED. 200. |
| GET /applications/{id}/revisions ou /audit | ADMIN | Versions soumises et journal des événements, 200. |
| POST /applications/{id}/finalize | ADMIN | Corps vide. 201 avec enrollmentId, reference et Location. |
| GET /enrollments/{id} | Titulaire ou ADMIN | Inscription, choix, catalogue et UE de reprise autorisées. 200. |
| GET ou PUT /enrollments/{id}/terms/{termId}/subjects | Titulaire ou ADMIN | Lecture du brouillon ou écriture de subjectIds et catalogVersion. 201 à la création, 200 ensuite. |
| POST /enrollments/{id}/terms/{termId}/subjects/confirm | Titulaire ou ADMIN | Confirme les choix et fige les UE et crédits du catalogue. 200. |
| GET /enrollments/{id}/certificate | Titulaire ou ADMIN | Fiche d’inscription PDF. 200 pour une inscription ACTIVE. |
| GET /enrollments/{id}/terms/{termId}/subjects/certificate | Titulaire ou ADMIN | Fiche d’UE PDF distincte après confirmation. 200. |

## Formes de commande

- settings contient communique, description, feesXaf et types (FIRST_ADMISSION ou REENROLLMENT).
- policy contient requiredFields, documentTypes, requiredDocuments, requiredChecks et allowLateCorrections. Les listes sont des codes distincts et les pièces obligatoires sont déclarées dans documentTypes.
- Une cible de correction s’écrit field:CODE ou document:CODE. Une correction soumise exige un changement de chaque élément demandé. Le serveur fixe le dépôt et conserve le numéro de politique.
- Un semestre du catalogue contient termId, minimumCredits, maximumCredits et subjects. Une UE contient id, title, credits, category (REQUIRED, OPTIONAL ou RETAKE) et excludes. Le tableau excludes contient les codes d’UE incompatibles dans le même semestre.

Les pages renvoient items, page, size et totalItems, avec page à partir de 0 et size entre 1 et 100. Les mutations d’une ressource existante attendent If-Match, par exemple "v3". La création d’un choix d’UE attend If-None-Match: *. POST /campaigns, POST /applications et POST /applications/{id}/finalize exigent Idempotency-Key. Une répétition exacte reçoit le résultat initial. La même clé avec un autre contenu reçoit 409. Les erreurs donnent code, message, details et requestId. Les réponses privées sont accompagnées de Cache-Control: no-store.

## Accès interservices

La Gateway ne route pas /internal/students/v1/**. Enrollment utilise X-Enrollment-Service-Token pour les lectures Student suivantes, avec une temporisation réseau bornée.

- GET /internal/students/v1/offerings/{offeringId} donne année, offre, codes et libellés, disponibilité et date de début d’année.
- GET /internal/students/v1/records/{studentId} donne la correspondance d’identité lors de la liaison et de la finalisation.
- GET /internal/students/v1/records/{studentId}/academic-records/{yearId}/registration-context donne studentId, authUserId, yearId, offeringId, status et recordVersion. La version observée est conservée à la finalisation.

Une indisponibilité Student renvoie 503 STUDENT_UNAVAILABLE sur les opérations concernées. Les consultations des dossiers et les téléchargements existants restent possibles. Chaque service garde sa propre base.
