# CampusConnect — Auth Service prêt à l'emploi

Projet TP INF4057 / 4057 : application de gestion universitaire en microservices.
Ce dépôt contient le **service d'authentification (Django)** désormais fonctionnel de bout en bout, plus l'infrastructure Spring existante
(`config_service`, `eureka_service`, `gateway_service`).

| Fonction | État |
|---|---|
| Inscription par étapes (identifiants → empreinte → visage → finalisation), reprise, expiration 24 h + purge | ✅ |
| Connexion mot de passe (email ou matricule), **empreinte (WebAuthn)**, **visage 1:1 avec vivacité** | ✅ |
| JWT d'accès 15 min (HS256) + refresh 7 j avec rotation et détection de rejeu, déconnexion | ✅ |
| QR code personnel (jeton signé HMAC, révocable/régénérable), scan → redirection page CMM | ✅ |
| Rôles STUDENT / LECTURER / ADMIN, approbation par un ADMIN, journal d'audit, limitation anti-force-brute | ✅ |
| Enregistrement Eureka, lecture de la config via Config Server (facultatifs) | ✅ (testés avec des serveurs simulés) |
| Docker (Compose + PostgreSQL + tunnel HTTPS) | ✅ écrit, **non exécuté ici** |
| Interface de test mobile `/app/` (tout ce qui précède, dans le navigateur du téléphone) | ✅ |

**Vérifié** : 70 tests automatiques (couverture 94 %), dont le vrai moteur facial sur un vrai visage ; démarrage sous gunicorn avec `DJANGO_DEBUG=false` ; un JWT émis par Auth accepté par le modèle de microservice.
**Non vérifié ici (à faire de votre côté)** : le téléphone réel (empreinte, caméra), Docker, le trio Config/Eureka/Gateway réel, le réglage du seuil facial et de la vivacité avec vos visages (voir « Limites »).

---

## 1. Démarrage rapide (sans Docker)

Prérequis : Python 3.12, Git.

```bash
cd auth_service
rm -f db.sqlite3                       # l'ancien modèle utilisateur a changé : base à recréer
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # (avec uv : uv venv && uv pip install -r requirements.txt)
python scripts/generate_env.py         # crée .env avec de vrais secrets + le mot de passe admin
python manage.py migrate
python manage.py download_face_models  # ≈ 15 Mo, SHA-256 vérifié
python manage.py seed_admin            # ADMIN_EMAIL / ADMIN_PASSWORD du .env
python manage.py runserver 0.0.0.0:8081
```

Contrôle : `curl http://localhost:8081/health` → `{"status":"UP"}`. Sur le PC, ouvrez http://localhost:8081/app/ .
Tests : `pip install -r requirements-dev.txt && pytest`.

> Par défaut, l'inscription **exige** empreinte *et* visage (conformité AUTH-02/03). Pour une démo « identifiants seulement » : `REGISTRATION_REQUIRED_STEPS=` (vide) dans `.env`.

---

## 2. Tester depuis le téléphone (empreinte + visage + QR)

### Pourquoi il faut HTTPS
L'empreinte (WebAuthn) et la caméra n'existent que dans un **contexte sécurisé** : HTTPS, ou `localhost`. Un simple `http://192.168.x.x:8081` ne fonctionne pas.
Le plus simple est un **tunnel HTTPS** vers le port 8081 du PC : le téléphone ouvre une URL `https://….trycloudflare.com` au certificat valide, sans rien installer dessus.
Le service déduit tout seul son RP ID et son URL publique depuis cette adresse.

### Option A — Tunnel Cloudflare (recommandée)
```bash
# Linux (une fois)
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared && chmod +x cloudflared
# Service déjà lancé sur 8081, puis :
./cloudflared tunnel --url http://localhost:8081
```
Repérez l'URL `https://xxxx.trycloudflare.com` dans la sortie, ouvrez `https://xxxx.trycloudflare.com/app/` sur le téléphone.

### Option B — ngrok
`ngrok http 8081` puis ouvrez `https://….ngrok-free.app/app/`. (Un domaine ngrok statique évite le problème des passkeys ci-dessous.)

### Option C — Android branché en USB (aucun tunnel)
Débogage USB activé, puis `adb reverse tcp:8081 tcp:8081` et ouvrez `http://localhost:8081/app/` dans **Chrome Android** : `localhost` est un contexte sécurisé.

### Option D — Docker Compose + tunnel
```bash
python auth_service/scripts/generate_env.py
docker compose --profile phone up -d --build      # Compose v2.24+
docker compose logs tunnel | grep trycloudflare    # URL à ouvrir
```

> ⚠️ Un tunnel rend le service **accessible publiquement** tant qu'il tourne. Utilisez-le pour des tests, avec des comptes jetables, puis coupez-le.
> ⚠️ **Passkeys et URL** : une passkey est liée au nom de domaine. L'URL d'un tunnel « rapide » change à chaque lancement : les empreintes enregistrées avant ne fonctionneront plus
> (le visage, lui, n'en dépend pas). Gardez le même tunnel pendant toute la session de test, ou utilisez un domaine stable.

### Scénario de test complet (sur le téléphone)

1. **Inscription étudiant** — onglet *Inscription* : remplir le formulaire → *Créer mon compte*. Cochez le consentement.
2. **Empreinte** — *Enregistrer mon empreinte* : le téléphone demande l'empreinte (Android) ou Face ID/Touch ID (iPhone). Une ✅ apparaît.
3. **Visage** — *Enregistrer mon visage* : autorisez la caméra, regardez l'écran **de face**, puis, quand le message l'indique, tournez doucement la tête vers le côté demandé **de l'écran** (l'aperçu est en miroir). Un seul visage dans le cadre, bonne lumière, 40 à 60 cm.
4. **Finaliser** → statut `ACTIVE`, **matricule** `CC2026xxxxx` et **QR code** générés.
5. **Connexion** — onglet *Connexion* : par **mot de passe** (email ou matricule), par **empreinte**, par **visage** (saisir l'identifiant d'abord).
6. **Mon compte** — voir profil, QR, passkeys ; ajouter une 2ᵉ empreinte (5 max), (ré)enrôler/supprimer le visage, retirer le consentement (suppression effective), rafraîchir le jeton, se déconnecter.
7. **Scanner le QR** — avec l'appareil photo d'un autre téléphone (ou ouvrez l'URL du QR) : redirection vers la page CMM **provisoire** `/cmm/<id>` qui exige la connexion et n'autorise que le propriétaire, un enseignant ou un admin.
8. **Rôles** — créez un compte *Enseignant* : il finit en `PENDING_APPROVAL` et ne peut pas se connecter (`ACCOUNT_NOT_ACTIVE`). Onglet *Admin* (compte du seed) → *Approuver* ; son QR est généré à ce moment. Essayez aussi *Régénérer QR* (l'ancien scan renvoie 410) et *Journal d'audit*.
9. **Sécurité** — 5 mots de passe faux → `ACCOUNT_LOCKED` (423) 15 min ; une photo fixe devant la caméra → `LIVENESS_FAILED`.

### Dépannage

| Message / symptôme | Cause probable |
|---|---|
| « HTTPS (ou localhost) … requis » | Vous êtes en `http://IP`. Utilisez un tunnel (A/B/D) ou l'option C. |
| `DisallowedHost` / 400 | Hôte absent de `DJANGO_ALLOWED_HOSTS` (les domaines trycloudflare/ngrok/loca.lt sont déjà autorisés en dev). |
| `FACE_ENGINE_UNAVAILABLE` (503) | Modèles absents : `python manage.py download_face_models`. |
| `FACE_QUALITY_INSUFFICIENT` + `details.reason` | `no_face`, `multiple_faces`, `face_too_small`, `bad_lighting`, `blurry`, `low_detection_score` : rapprochez-vous, éclairez-vous, tenez le téléphone stable. |
| `LIVENESS_FAILED` `no_head_turn` | Rotation trop faible ou dans le mauvais sens. Tournez plus franchement, **vers le côté de l'écran indiqué**. Si le problème persiste pour tout le monde, baissez `FACE_LIVENESS_TURN` (ex. `0.15`). |
| `LIVENESS_FAILED` `no_frontal_frame` | Vous n'étiez pas de face au début : regardez l'écran au départ. |
| `INVALID_CREDENTIALS` au visage alors que c'est vous | Seuil trop strict : testez `FACE_THRESHOLD=0.35`. Ré-enrôlez-vous dans les mêmes conditions de lumière. |
| `WEBAUTHN_VERIFICATION_FAILED` | Passkey créée sous une autre URL (tunnel changé), ou vérification annulée. Recréez la passkey. |
| `CHALLENGE_EXPIRED` | Défi de vivacité (60 s) ou WebAuthn (5 min) expiré/déjà utilisé : recommencez l'étape. |
| `429 TOO_MANY_REQUESTS` | Limitation par IP (inscription : 10/h, scan QR : 30/min, endpoints publics : 20/min). |
| Aucune empreinte proposée sur Android | Pas d'empreinte enregistrée dans le téléphone, ou verrouillage d'écran absent. |

---

## 3. Déployer

### Docker Compose (Auth + PostgreSQL)
```bash
python auth_service/scripts/generate_env.py
docker compose up -d --build       # http://localhost:8081  (migrations, collectstatic et seed admin automatiques)
```
L'image intègre les modèles faciaux (téléchargés au build, SHA-256 vérifié) et tourne avec gunicorn, utilisateur non root, `DJANGO_DEBUG=false`.
En production : `ENABLE_TEST_UI=false`, vrais secrets via l'environnement du serveur (jamais dans Git), HTTPS devant le service, `WEBAUTHN_RP_ID` = votre domaine,
`WEBAUTHN_ORIGIN` = `https://votre-domaine`, `QR_PUBLIC_BASE_URL` = `https://votre-domaine`, `DJANGO_ALLOWED_HOSTS` = votre domaine, et planifiez `python manage.py purge_expired_registrations` (cron quotidien).

### Brancher Auth sur l'infrastructure Spring existante
Ordre de démarrage : **Config Server (8888) → Eureka (8761) → Auth (8081) → Gateway (8080)**.

1. Copiez `config-repo/auth-service.yml` et `config-repo/api-gateway.yml` dans votre dépôt de configuration (`~/campusconnect-config-repo`), `git commit`, puis relancez le Config Server.
   **Correction importante** : l'ancienne route Auth de la Gateway avait `StripPrefix=1`, qui transformait `/api/auth/login` en `/auth/login` (404). Elle est retirée dans `api-gateway.yml`. Alignez aussi les ports Eureka (8761 vs 8762 dans le README de la Gateway).
2. Dans `auth_service/.env` :
   ```
   EUREKA_ENABLED=true
   EUREKA_URL=http://localhost:8761/eureka
   EUREKA_INSTANCE_HOST=<IP du PC, joignable par la Gateway>
   CONFIG_SERVER_ENABLED=true
   CONFIG_SERVER_URL=http://localhost:8888
   CONFIG_CLIENT_PASSWORD=<celui de .env.config>
   TRUST_PROXY_HEADERS=true
   ```
3. Lancez Auth (`runserver` ou Docker). Vérifiez : `AUTH-SERVICE` apparaît dans http://localhost:8761, puis
   `curl -X POST http://localhost:8080/api/auth/login -H 'Content-Type: application/json' -d '{"identifier":"x","password":"y"}'` → `401 INVALID_CREDENTIALS` (preuve que la route Gateway → Auth fonctionne).
4. Pour le téléphone *via la Gateway* : pointez le tunnel sur `http://localhost:8080` ; la Gateway transmet `X-Forwarded-Host/Proto` et Auth s'en sert (`TRUST_PROXY_HEADERS=true`). La page `/app/` est servie par Auth lui-même : pour la tester, tunnelez plutôt `8081` directement.

*Ces trois étapes n'ont pas pu être exécutées contre vos vrais Config/Eureka/Gateway ici ; le client Eureka et le client Config sont testés contre des serveurs simulés.*

---

## 4. Ajouter d'autres services plus tard

Principe (cahier D8) : **un service ne rappelle jamais Auth**. Il valide le JWT **localement**, s'enregistre dans Eureka, lit sa config au Config Server, et la Gateway le route.

### Checklist (≈ 15 min par service)

1. **Créer le service** : copier `service_template/` (Python/Flask, déjà testé : validation JWT, rôles, Eureka) ou un projet Spring Boot (voir ci-dessous).
2. **Nom Eureka** unique en majuscules (`COURSE-SERVICE`) : `spring.application.name=course-service` côté Spring, `SERVICE_NAME` côté modèle Python.
3. **Route Gateway** : ajouter dans `api-gateway.yml` du dépôt de configuration (sans `StripPrefix` si le service sert déjà `/api/courses/...`) :
   ```yaml
   - id: course-service
     uri: lb://COURSE-SERVICE
     predicates:
       - Path=/api/courses/**
   ```
   puis `git commit` et redémarrer (ou `POST /actuator/refresh`) la Gateway.
4. **Configuration** : créer `course-service.yml` dans le dépôt de configuration (valeurs non secrètes). Les secrets (dont `JWT_SECRET`) restent en variables d'environnement.
5. **Sécurité** : exiger le JWT sur toutes les routes sauf `/health` (modèle Python : `@require_jwt()` ou `@require_jwt("ADMIN","LECTURER")`).
6. **Tester** : obtenir un jeton (`POST /api/auth/login`), puis `curl -H "Authorization: Bearer <accessToken>" http://localhost:8080/api/courses/ping`.

### Contrat du jeton d'accès (HS256, 15 min)
`sub` (UUID utilisateur), `email`, `role` (`STUDENT|LECTURER|ADMIN`), `matricule` (étudiants), `amr` (`pwd`, `webauthn`, `face`), `jti`, `iat`, `exp`, `iss=campusconnect-auth`.
Les jetons d'inscription (`scope=registration`, `aud` dédié) doivent être **refusés** : le modèle Python et l'exemple ci-dessous le font.
Le secret `JWT_SECRET` doit être identique à celui d'Auth (variable d'environnement). La cible RS256 + JWKS (P4) n'est pas encore implémentée : prévoyez de remplacer cette validation le moment venu.

### Service Spring Boot (JWT HS256) — *exemple non testé ici*
Dépendance : `spring-boot-starter-oauth2-resource-server`.
```java
@Configuration @EnableWebSecurity
class SecurityConfig {
  @Bean SecurityFilterChain chain(HttpSecurity http) throws Exception {
    http.csrf(c -> c.disable())
        .authorizeHttpRequests(a -> a.requestMatchers("/actuator/health").permitAll().anyRequest().authenticated())
        .oauth2ResourceServer(o -> o.jwt(j -> j.jwtAuthenticationConverter(converter())));
    return http.build();
  }
  @Bean JwtDecoder jwtDecoder(@Value("${JWT_SECRET}") String secret) {
    var key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
    var decoder = NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
    OAuth2TokenValidator<Jwt> noRegistrationScope =
        jwt -> jwt.getClaim("scope") == null ? OAuth2TokenValidatorResult.success()
                                             : OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token"));
    decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
        JwtValidators.createDefaultWithIssuer("campusconnect-auth"), noRegistrationScope));
    return decoder;
  }
  JwtAuthenticationConverter converter() {
    var authorities = new JwtGrantedAuthoritiesConverter();
    authorities.setAuthoritiesClaimName("role"); authorities.setAuthorityPrefix("ROLE_");
    var c = new JwtAuthenticationConverter(); c.setJwtGrantedAuthoritiesConverter(authorities); return c;
  }
}
```
Puis `@PreAuthorize("hasRole('ADMIN')")` ou `hasAnyRole('ADMIN','LECTURER')` sur vos contrôleurs. Le service **Student** n'a rien à modifier côté jeton (contrat inchangé) ; l'identité de l'étudiant est `sub` (UUID) et son `matricule`.

### Ajouter une méthode de connexion à Auth
Voir `auth_service/README.md` (4 étapes : enum, stratégie, ligne dans `container.py`, tests).

---

## 5. Limites à connaître (honnêtes)

* **Vivacité** : défi actif « tourner la tête » (position du nez par rapport aux yeux) + cohérence d'identité sur les 3 à 6 images. Elle bloque une **photo fixe** ou un mauvais sens de rotation ; elle ne bloque pas une **vidéo rejouée** ni un masque. Les seuils par défaut (`FACE_LIVENESS_TURN=0.20`, `FACE_THRESHOLD=0.40`) viennent du modèle et de mes essais sur une image de référence, **pas de mesures sur vos téléphones** : calibrez-les (cahier : point 8 à valider).
* **Empreinte** : WebAuthn garantit une *vérification utilisateur* sur l'appareil, pas que ce soit une empreinte (peut être un PIN ou Face ID). Écrivez-le dans le rapport comme limite assumée ; le cahier cite lui-même WebAuthn.
* **Page CMM** : provisoire (`/cmm/<id>`), elle contrôle seulement les droits ; le contenu viendra avec le Course Service (`CMM_PAGE_URL`).
* **RS256 + JWKS, métriques Prometheus, tests de charge JMeter** (P4) : non faits. Python au lieu de Java 17 : dérogation D1 à faire valider par l'enseignant.
* Le format des erreurs `{code, message, details}` est le mien : comparez-le au contrat OpenAPI v1.0.0 que je n'ai pas vu.
* Suite de la section 3.1.5 du cahier des charges (non visible sur la capture) : non couverte.
* Docker, Config Server, Eureka et Gateway réels : non exécutés dans mon environnement.
