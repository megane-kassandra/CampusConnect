# Auth Service — référence technique

Django 6 + DRF, conforme au **cahier de conception v2.0** (Factory + Strategy). Guide de déploiement et de test sur téléphone : [`../README.md`](../README.md).

## Structure

```text
authentication/            cœur : modèles, domaine, services, API, container.py (racine de composition)
  domain/                  enums, exceptions (code HTTP + code applicatif), policy, dto
  strategies/              Authentication (ABC), Enrollable (ABC), PasswordAuthentication
  factories/               AuthenticationFactory : ne contient que les méthodes activées par la configuration
  services/                AuthenticationService (façade), RegistrationService, TokenService, QRCodeService,
                           QRTokenCodec, AuditService, throttle (RateLimiter, LoginThrottle)
  adapters/                BiometricCrypto (Fernet), QRImageRenderer
  api/                     vues DRF, serializers, exception_handler, permissions par jeton
  discovery.py             client Eureka (register / heartbeat / deregister)
facial_auth/               FaceAuthentication + FaceService + moteurs (OnnxFaceEngine, FakeFaceEngine)
fingerprint_auth/          FingerprintAuthentication + WebAuthnService
webui/                     page de test /app/ et page CMM provisoire /cmm/<id> (ENABLE_TEST_UI)
config/                    réglages, client Config Server
```

Règles : une stratégie ne crée jamais de jeton ni ne touche à `HttpRequest` ; seule `AuthenticationService` émet les jetons,
écrit l'audit et limite les tentatives ; `container.py` est le seul fichier qui assemble les apps.

## Endpoints

| Méthode | Chemin | Jeton | Rôle |
|---|---|---|---|
| POST | `/api/auth/register` | public | Étape 1 : identifiants → `registrationToken` (30 min) |
| POST | `/api/auth/register/resume` | public | Reprendre une inscription interrompue |
| GET | `/api/auth/register/status` | inscription | Progression |
| POST | `/api/auth/register/consent` · `/api/auth/biometrics/consent` | inscription ou accès | Consentement `{kind: FINGERPRINT\|FACE}` ; `DELETE ?kind=` = retrait + suppression |
| POST | `/api/auth/register/fingerprint/options` · `/verify` | inscription ou accès | Enrôlement passkey |
| POST | `/api/auth/register/face/challenge` · `/api/auth/register/face` | inscription ou accès | Défi de vivacité · 3 à 6 images (multipart `frames`) |
| POST | `/api/auth/register/complete` | inscription | Finalisation : STUDENT → ACTIVE + matricule + QR ; LECTURER/ADMIN → PENDING_APPROVAL |
| POST | `/api/auth/login` | public | `{identifier (email ou matricule), password}` |
| POST | `/api/auth/webauthn/login/options` · `/verify` | public | Connexion empreinte |
| POST | `/api/auth/face/challenge` · `/api/auth/face/verify` | public | Connexion visage 1:1 (identifiant + défi + images) |
| POST | `/api/auth/refresh` · `/logout` | public · accès | Rotation du refresh token (rejeu = famille révoquée) · révocation |
| GET | `/api/auth/me` · `/me/qr` · `/me/qr/image` | accès | Compte, QR (url + image) |
| GET | `/api/auth/qr/{token}` | public | Scan : 302 vers la page CMM (ou `200 {redirectUrl}` avec `Accept: application/json`) |
| GET/DELETE | `/api/auth/webauthn/credentials[/{id}]` · DELETE `/api/auth/face` | accès | Gérer ses passkeys / son visage |
| GET | `/api/auth/registrations` · `/users` · `/audit` | ADMIN | Listes paginées (`page`, `pageSize`) |
| POST | `/api/auth/users/{id}/approve` · `/reject` · `/qr/revoke` · `/qr/regenerate` · PATCH `/role` | ADMIN | Gestion |
| GET | `/health` | public | `{"status":"UP"}` |

Erreurs : `{"code": "...", "message": "...", "details": {...}}` — `INVALID_CREDENTIALS`, `ACCOUNT_NOT_ACTIVE` (`details.status`), `ACCOUNT_LOCKED` (423 + `Retry-After`),
`METHOD_DISABLED`, `CONSENT_REQUIRED`, `LIVENESS_FAILED`, `FACE_QUALITY_INSUFFICIENT` (`details.reason`), `BIOMETRIC_NOT_ENROLLED`, `CHALLENGE_EXPIRED`,
`WEBAUTHN_VERIFICATION_FAILED`, `EMAIL_ALREADY_EXISTS`, `REGISTRATION_INCOMPLETE` (`details.missingSteps`), `REGISTRATION_EXPIRED`, `QR_INVALID`, `QR_REVOKED`, `QR_NOT_AVAILABLE`, `TOO_MANY_REQUESTS`.

## Configuration

Priorité : variable d'environnement > Config Server (`config-repo/auth-service.yml`) > défaut. Les secrets viennent **uniquement** de l'environnement. Référence complète : `.env.example`.

| Variable | Défaut | Effet |
|---|---|---|
| `AUTH_ENABLED_METHODS` | `PASSWORD,FINGERPRINT,FACE` | Méthodes de connexion actives (sinon `403 METHOD_DISABLED`) |
| `REGISTRATION_REQUIRED_STEPS` | `FINGERPRINT,FACE` | Étapes obligatoires ; **vide = démo P1** |
| `FACE_THRESHOLD` | `0.40` | Similarité cosinus minimale (à calibrer sur vos appareils) |
| `FACE_LIVENESS_TURN` / `FACE_LIVENESS_NEUTRAL_MAX` | `0.20` / `0.16` | Amplitude de rotation de la tête exigée / écart maximal de la pose « de face » |
| `QR_PUBLIC_BASE_URL` / `CMM_PAGE_URL` | vide / `/cmm` | URL publique des QR / page CMM cible |
| `WEBAUTHN_RP_ID` / `WEBAUTHN_ORIGIN` | vides | Vides = déduits de l'hôte de la requête. À fixer en production |
| `EUREKA_ENABLED`, `EUREKA_URL`, `EUREKA_INSTANCE_HOST` | `false` … | Enregistrement auprès d'Eureka |

## Tests

```bash
pip install -r requirements-dev.txt
python manage.py download_face_models      # facultatif : active les tests du vrai moteur facial
pytest                                     # 70 tests ; pytest --cov=authentication --cov=facial_auth --cov=fingerprint_auth
```

## Ajouter une méthode de connexion

(a) valeur dans `AuthMethod` ; (b) classe dans une app (hérite de `Authentication`, et de `Enrollable` si elle s'enrôle) ; (c) une ligne dans `container.py` ;
(d) ses tests. Une stratégie retourne un `AuthResult(user, method, amr)` ou lève une `DomainError`.

## Choix qui s'écartent de l'ancienne version du dépôt

* **AWS Rekognition (1:N) remplacé** par un moteur local 1:1 (SCRFD + ArcFace, onnxruntime) : conforme à D5/D7 (embeddings chiffrés, images jamais stockées), sans clé AWS ni frais.
* Modèle `User` personnalisé (UUID, statut, rôle, matricule) : **supprimez l'ancienne `db.sqlite3`** avant `migrate` (le modèle utilisateur a changé).
* Les anciennes pages de démo WebAuthn / caméra (sessions Django + CSRF) sont remplacées par `/app/`, qui utilise les vrais endpoints à jetons.

---

## ⚙️ Prérequis système

Ce dépôt **ne versionne aucun binaire volumineux**. Deux outils doivent être installés localement avant de tester le service Auth sur un téléphone réel.

### 1. `cloudflared` — tunnel HTTPS pour l'empreinte et la caméra

**Pourquoi ?** WebAuthn (empreinte) et la caméra n'existent **que** dans un contexte sécurisé : HTTPS ou `localhost`. Un simple `http://192.168.x.x:8081` ne fonctionne pas. Pour tester depuis un téléphone réel, il faut un tunnel HTTPS vers `http://localhost:8081`. `cloudflared` fait ça gratuitement.

**Pourquoi pas dans le dépôt ?** C'est un binaire de **~40 Mo**, spécifique à la plateforme (Linux amd64). Git stocke chaque version d'un fichier pour toujours : versionner un binaire gonfle `.git/objects/` définitivement, même après suppression. Convention universelle : on versionne la **recette**, pas le gâteau.

**Installation (une seule fois) :**

```bash
# Méthode 1 — paquet système Debian/Kali (recommandé, mises à jour auto)
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o /tmp/cloudflared.deb
sudo dpkg -i /tmp/cloudflared.deb
cloudflared --version       # doit afficher "cloudflared version ..."

# Méthode 2 — binaire local (sans sudo)
mkdir -p ~/bin
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
     -o ~/bin/cloudflared
chmod +x ~/bin/cloudflared
export PATH="$HOME/bin:$PATH"     # à ajouter dans ~/.zshrc ou ~/.bashrc
cloudflared --version
