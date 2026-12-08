# CampusConnect — Auth, Student et Inscriptions

Projet TP INF4057 de gestion universitaire en microservices. Le portail web est servi par Django ; la Gateway donne accès à Auth, Student et Inscription depuis une seule adresse.

| Fonction | Service | État |
|---|---|---|
| Inscription, connexion, compte, QR personnel, biométrie | Auth (Django) | Disponible |
| Dossier étudiant, référentiel académique, rattachements, audit | Student (Spring Boot, Java 17) | Disponible |
| Campagnes, admission, guichet, contrôles, inscription annuelle, UE, fiches PDF | Inscription (Spring Boot, Java 17) | Disponible |
| Configuration, découverte, routage | Config Server, Eureka, Gateway | Inclus |
| Dossier par faculté, transferts, concours, mobilité | Extensions | Lots suivants |

Trois bases PostgreSQL distinctes (`auth_db`, `student_db`, `enrollment_db`). Le matricule vient d'Auth.

---

## 1. Démarrage rapide (Linux et Windows)

La même commande fonctionne partout : `python scripts/campus.py …` (sous Windows, `py scripts\campus.py …` fonctionne aussi).

### Prérequis

| | Linux | Windows 10/11 |
|---|---|---|
| Docker | Docker Engine + plugin **Compose v2** | **Docker Desktop**, moteur Linux (WSL 2) |
| Python | 3.9 ou plus (3.12 conseillé) | idem, depuis python.org ou le Microsoft Store |
| Mémoire | 8 Go de RAM conseillés (5 JVM + Python + 3 PostgreSQL) | idem ; si besoin, limitez WSL 2 à 6 Go dans `%UserProfile%\.wslconfig` |
| Disque / réseau | ~5 Go ; Internet pour la première construction | idem |
| Ports libres | 8080 à 8083, 8761, 8888, 5433, 5434 | idem |

Sous Windows, ouvrez PowerShell dans le dossier du projet. Si vous clonez avec Git, le fichier `.gitattributes` force les fins de ligne LF (indispensable pour les scripts exécutés dans les conteneurs).

### Lancer

```bash
python scripts/campus.py doctor        # vérifie Docker, Compose et les ports
python scripts/campus.py mode demo     # (facultatif) mot de passe seul, sans biométrie ni modèles faciaux
python scripts/campus.py up            # génère les secrets, construit, démarre, attend que tout soit prêt
```

Ouvrez **http://localhost:8080/app/**. La première construction dure plusieurs minutes (téléchargement Maven, images). Connexion de la scolarité : `ADMIN_EMAIL` et `ADMIN_PASSWORD` dans **`auth_service/.env`** (généré automatiquement, jamais à versionner).

| Commande | Effet |
|---|---|
| `status [--wait 240]` | Santé des services, enregistrement Eureka, routes de la Gateway |
| `logs [service]` | Journaux (`gateway`, `auth-service`, `student-service`, `enrollment-service`, `tunnel`) |
| `ps` | État des conteneurs |
| `down` | Arrêt, **données conservées** (`down --volumes` efface les bases) |
| `mode demo` / `mode full` | Bascule mot de passe seul / parcours biométrique, puis relancer `up` |
| `recette` | Scénario de bout en bout (mode `demo` requis) |

Équivalent sans l'outil : `python scripts/init-local.py` puis `docker compose --env-file auth_service/.env up -d --build` (l'option `--env-file` est obligatoire pour `ps`, `logs` et `down` aussi).

| Adresse | Utilité |
|---|---|
| http://localhost:8080/app/ | Portail complet (passez toujours par la Gateway) |
| http://localhost:8080/actuator/health | Santé de la Gateway |
| http://localhost:8081/health | Auth (diagnostic direct) |
| http://localhost:8082/actuator/health/readiness · :8083 | Student · Inscription |
| http://localhost:8761/ | Eureka (AUTH-SERVICE, STUDENT-SERVICE, ENROLLMENT-SERVICE) |
| http://localhost:8888/actuator/health | Config Server |

### Mode démo ou mode complet

- **demo** : `AUTH_ENABLED_METHODS=PASSWORD`, aucune étape biométrique obligatoire, modèles faciaux non téléchargés. Idéal pour la scolarité, les inscriptions et la recette.
- **full** : mot de passe + empreinte (clé d'accès WebAuthn) + visage. L'image Auth télécharge alors des modèles vérifiés par empreinte SHA-256 (~15 Mo). Les tests biométriques sur téléphone exigent HTTPS (section 2).

---

## 2. Tester sur son téléphone avec Cloudflare

Pourquoi un tunnel : la **caméra** et **WebAuthn** (empreinte) n'existent que dans un contexte sécurisé, c'est-à-dire HTTPS ou `localhost`. L'adresse IP de votre PC sur le Wi‑Fi (`http://192.168…`) ne convient donc pas, et les ports de Compose ne sont de toute façon ouverts que sur `127.0.0.1`. Cloudflare Tunnel donne une URL HTTPS publique vers la Gateway, sans ouvrir de port ni installer `cloudflared` : il tourne dans Compose (profil `phone`).

### Méthode A — Tunnel rapide (recommandé pour tester)

```bash
python scripts/campus.py up --phone    # démarre la pile + le tunnel, affiche l'URL et un QR code
python scripts/campus.py phone         # réaffiche l'URL (utile après coup)
```

Ouvrez sur le téléphone l'URL `https://….trycloudflare.com/app/` (scannez le QR code ; `pip install qrcode` l'active dans le terminal). L'outil vérifie ensuite de bout en bout que Django voit bien l'origine **https** de l'URL publique ; sinon il affiche un avertissement. Le portail affiche lui aussi un bandeau rouge si l'origine vue par le serveur diffère de celle du navigateur.

À savoir :

- **L'URL change à chaque démarrage du tunnel.** Les clés d'accès (empreinte) sont liées au nom d'hôte : après un nouveau tunnel, il faut réenrôler l'empreinte. Pour une URL stable, utilisez la méthode B.
- **Quiconque connaît l'URL accède au portail** tant que le tunnel tourne. Utilisez le mot de passe admin généré (pas un mot de passe faible), et arrêtez avec `down` après le test. Option : dans `auth_service/.env`, `CLOUDFLARED_EXTRA_ARGS=--allowed-mail vous@exemple.com` impose un code reçu par e‑mail avant l'accès (pas de vérification automatique possible dans ce cas).
- Limites Cloudflare des tunnels rapides : 200 requêtes simultanées, pas de SSE, aucune garantie de disponibilité.
- Le DNS d'une nouvelle URL met parfois une à deux minutes à se propager : si le téléphone dit « introuvable », attendez et réessayez.
- Réseau qui bloque QUIC (UDP) : `CLOUDFLARED_EXTRA_ARGS=--protocol http2` dans `auth_service/.env`, puis `up --phone`.
- Les limites par IP d'Auth (10 inscriptions/heure, 20 appels publics/minute) sont **partagées** par tous les clients derrière la Gateway. Pour un test à plusieurs, ajoutez `THROTTLE_REGISTER_PER_HOUR=100` dans `auth_service/.env`.

### Méthode B — Tunnel nommé (URL stable, domaine Cloudflare requis)

1. Dans le tableau de bord Cloudflare (Zero Trust → Networks → Tunnels), créez un tunnel et copiez son **jeton**. Ajoutez un nom d'hôte public (ex. `campus.exemple.cm`) avec le service **`http://gateway:8080`**. Les intitulés des menus peuvent évoluer ; la documentation officielle fait foi.
2. Dans `auth_service/.env` : `CLOUDFLARE_TUNNEL_TOKEN=…` et ajoutez le domaine à `DJANGO_ALLOWED_HOSTS` (en gardant `localhost,127.0.0.1,auth-service`) ainsi que `CSRF_TRUSTED_ORIGINS=https://campus.exemple.cm`.
3. `python scripts/campus.py up --named-tunnel`, puis `python scripts/campus.py phone --url https://campus.exemple.cm`.

Les clés d'accès restent valides d'un démarrage à l'autre. Protégez l'accès avec Cloudflare Access si le domaine est public.

### Méthode C — USB sans Internet (Android)

Activez le débogage USB, branchez le téléphone, puis `adb reverse tcp:8080 tcp:8080` et ouvrez **http://localhost:8080/app/** dans Chrome du téléphone. `localhost` est un contexte sécurisé : caméra et clés d'accès fonctionnent.

### Check-list de test sur téléphone

1. Le portail s'ouvre, sans bandeau rouge « Configuration proxy à corriger ».
2. Création d'un compte Étudiant (mode `full` : enrôlement de l'empreinte puis du visage ; autorisez la caméra).
3. Connexion par mot de passe, puis par empreinte et par visage.
4. Onglet **Mon compte** : le QR s'affiche et son lien commence par `https://`.
5. Parcours d’inscription (section 4) en largeur mobile, y compris dépôt d'une pièce depuis l'appareil photo et téléchargement d'une fiche PDF.

---

## 3. Scénario Student → scolarité → étudiant

1. **Étudiant** — Ouvrez le portail, créez un compte de type *Étudiant* et terminez les étapes d’inscription configurées dans Auth.
2. **Mon dossier étudiant** — Connectez-vous et ouvrez cet onglet. La première ouverture crée la fiche avec le matricule Auth. À ce stade, le dossier attend un rattachement ou une année courante.
3. **Référentiel académique** — Dans une autre session de navigateur, connectez le compte de scolarité. Ouvrez **Scolarité**, puis **Référentiel académique**. Créez par exemple l’année `2026-2027`, du `2026-09-01` au `2027-06-30`, et définissez-la comme courante.
4. **Offre** — Ajoutez une offre, par exemple faculté `FS` / *Faculté des sciences*, filière `GL` / *Génie logiciel*, niveau `M1` / *Master 1*.
5. **Rattachement** — Dans **Scolarité → Étudiants**, recherchez le matricule de l’étudiant. Ouvrez son dossier, choisissez l’année et l’offre, enregistrez le brouillon, puis sélectionnez **Valider le rattachement**.
6. **Vérification** — Rouvrez **Mon dossier étudiant** dans la session étudiante. L’année, la faculté, la filière et le niveau apparaissent. La scolarité retrouve les opérations dans **Journal du dossier**.

Pour corriger une affectation validée, choisissez une autre offre active de la même année et saisissez le motif demandé. En changeant l’année courante, le rattachement validé précédent rejoint l’historique étudiant. Pour répercuter une modification du nom faite dans Auth, l’étudiant utilise **Actualiser mon identité**.

---

## 4. Parcours d’inscription universitaire

1. **Référentiel Student** — Dans **Scolarité**, créez l’année et l’offre (ex. *Informatique L1*). La scolarité utilise aussi cet écran pour valider l’affectation annuelle de l’étudiant.
2. **Campagne** — Avec le compte ADMIN, ouvrez **Inscriptions → Gérer les campagnes**. Sélectionnez l’offre, les dates de Douala et le parcours. Par exemple, utilisez le champ `DIPLOME`, une pièce `DIPLOME` et les formalités `PAYMENT, MEDICAL`. Ces codes et les frais annoncés sont des paramètres du pilote. Publiez le brouillon pour le rendre visible dans **Campagnes**.
3. **Dépôt** — L’étudiant connecté ouvre un dossier depuis **Campagnes**. Au guichet, l’agent peut rechercher le candidat et ouvrir un dossier sans compte. Renseignez les champs obligatoires, déposez les pièces et soumettez le dossier.
4. **Instruction** — L’agent prend le dossier en charge et enregistre une décision motivée ou référencée. Une demande de correction précise les éléments concernés et l’échéance. Chaque soumission est conservée. La resoumission après clôture dépend de la politique.
5. **Finalisation** — Depuis la fiche approuvée, recherchez et liez la fiche Student. La scolarité vérifie les formalités prévues, puis sélectionne **Finaliser l’inscription**. Le service vérifie l’identité, l’année, l’offre et la validation Student. Une inscription annuelle active est unique.
6. **UE et documents** — Dans la campagne, la scolarité importe un catalogue JSON. Le portail présente un exemple au format attendu. Dans **Mes inscriptions**, l’étudiant télécharge la fiche d’inscription, enregistre son choix d’UE, confirme les crédits puis télécharge la fiche UE distincte.
7. **Réinscription** — Créez une offre de la nouvelle année avec les mêmes **codes d’établissement et de filière**. Publiez une campagne `REENROLLMENT`, ouvrez le dossier et préparez le rattachement Student de cette année. La finalisation vérifie l’existence d’une inscription antérieure active dans la même filière. Les années et choix précédents restent accessibles.

**Importer dans un dossier existant** — Fusionnez le nouveau dossier `enrollment-service/`, les fichiers de configuration et les changements du portail avec votre projet Student. Gardez le même projet Compose, le fichier `auth_service/.env` et les volumes Auth et Student. Relancez `python scripts/init-local.py`, qui ajoute les variables Enrollment manquantes, puis la commande Compose de la section 1. Flyway crée uniquement le schéma de la nouvelle base.

---

---

## 5. Démarrage sans Docker (Linux, macOS, WSL)

Réservé au développement. **Prérequis** : JDK 17 ou 21, Maven 3.9+, Python 3.12, PostgreSQL 16 sur le port **5433**. Sous Windows, utilisez Docker Desktop (section 1) ou WSL.

Exécutez `python scripts/init-local.py`. Créez les bases `auth_db`, `student_db`, `enrollment_db` avec leurs propriétaires `auth_user`, `student_user`, `enrollment_user` et les mots de passe `DB_PASSWORD`, `STUDENT_DB_PASSWORD`, `ENROLLMENT_DB_PASSWORD` de `auth_service/.env`. Avec une seule instance PostgreSQL, exportez `ENROLLMENT_DB_URL=jdbc:postgresql://localhost:5433/enrollment_db`.

Dans chaque terminal, depuis la racine :

```bash
set -a; . ./auth_service/.env; set +a
export CONFIG_SERVER_URL=http://localhost:8888 EUREKA_URL=http://localhost:8761/eureka/
```

| Terminal | Commande depuis la racine |
|---|---|
| 1 — Config Server | `CONFIG_NATIVE_PATH="file:$PWD/config-repo/" mvn -f config_service/pom.xml spring-boot:run` |
| 2 — Eureka | `mvn -f eureka_service/pom.xml spring-boot:run` |
| 3 — Auth | voir ci-dessous |
| 4 — Student | `CONFIG_SERVER_ENABLED=true EUREKA_ENABLED=true EUREKA_INSTANCE_HOSTNAME=localhost mvn -f student-service/pom.xml spring-boot:run` |
| 5 — Inscription | `CONFIG_SERVER_ENABLED=true EUREKA_ENABLED=true EUREKA_INSTANCE_HOSTNAME=localhost mvn -f enrollment-service/pom.xml spring-boot:run` |
| 6 — Gateway | `mvn -f gateway_service/pom.xml spring-boot:run` |

Terminal Auth :

```bash
cd auth_service && python3.12 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export DB_ENGINE=postgresql DB_HOST=localhost DB_PORT=5433 DB_NAME=auth_db DB_USER=auth_user
export CONFIG_SERVER_ENABLED=true EUREKA_ENABLED=true EUREKA_INSTANCE_HOST=localhost ENABLE_TEST_UI=true
python manage.py migrate && python manage.py seed_admin
python manage.py download_face_models      # mode full uniquement
python manage.py runserver 127.0.0.1:8081 --noreload
```

---

## 6. API, tests et structure

Le contrat est dans [student-service/openapi.yml](student-service/openapi.yml). La Gateway conserve le préfixe `/api/students/v1`. Student valide localement le jeton d’accès Auth. L’appel Auth `GET /api/auth/me` est réservé à la création initiale et à la synchronisation d’identité.

```bash
# Exécute les tests d’intégration sur Linux ou macOS avec PostgreSQL embarqué
mvn -f student-service/pom.xml verify
# Rapport de couverture
# student-service/target/site/jacoco/index.html

# Suite Auth, dans son environnement Python
cd auth_service
pip install -r requirements-dev.txt
pytest
```

Le test Student couvre l’initialisation concurrente, les rôles, le refus des jetons inadaptés, la synchronisation d’identité, la validation annuelle, les versions obsolètes, les corrections, l’historique et l’annulation de la transaction si l’audit échoue. Il exécute les migrations sur PostgreSQL embarqué. Lancez-le comme utilisateur standard. Sous Windows, utilisez WSL.

La suite Student atteint **96,7 % de couverture des lignes** avec un seuil Maven de 95 %. Le parcours de bout en bout a été vérifié avec la Gateway, Eureka, Config Server, Auth, Student, Inscription et leurs trois bases PostgreSQL 16. Compose a été contrôlé avec `config --quiet`. Le lancement des conteneurs et la biométrie réelle restent à tester sur la machine de déploiement.

Le contrat d’inscription figure dans [enrollment-service/API.md](enrollment-service/API.md). La Gateway conserve `/api/enrollments/v1`. Le port interne Enrollment est **8083**. Les lectures internes de Student passent entre services avec `ENROLLMENT_INTERNAL_TOKEN` et ne sont pas routées par la Gateway. Le jeton d’accès Auth reste requis pour les opérations personnelles et administratives.

```bash
mvn -f enrollment-service/pom.xml verify
# Sur une pile de démonstration isolée, avec l’inscription Auth en mode mot de passe seul
# ADMIN_EMAIL et ADMIN_PASSWORD doivent être exportés dans le terminal
python scripts/recette-inscription.py
```

La recette crée des données fictives. Elle teste le guichet, le remplacement d’une pièce, les droits, la version du rattachement Student, les doublons, le rejeu de la finalisation, les UE et la réinscription. Le portail se vérifie depuis `/app/` sur téléphone et ordinateur. Les tests Maven couvrent aussi les bornes d’ouverture et de clôture, le contrôle d’ETag et le rejet des pièces non conformes. La recette a aussi été vérifiée avec une panne Student, une erreur forcée d’audit, une restauration PostgreSQL et la relecture des pièces et PDF. Le navigateur a été vérifié en largeur mobile (390 px) et sur ordinateur.

Les écritures sur des rattachements existants envoient l’en-tête `If-Match` avec l’ETag courant. Après un conflit `412`, rechargez le dossier, comparez les données et soumettez de nouveau si nécessaire.

| Dossier | Contenu |
|---|---|
| `auth_service/` | Django, portail web, comptes, biométrie et QR |
| `student-service/` | Fiche, référentiel, rattachements et contrat interne d’inscription |
| `enrollment-service/` | Campagnes, dossiers, pièces, décisions, contrôles, inscription, UE et PDFs |
| `config_service/`, `eureka_service/`, `gateway_service/` | Infrastructure Java |
| `config-repo/` | Configuration locale lue par le Config Server |
| `scripts/` | Initialisation des secrets de développement |

---

## 7. Limites fonctionnelles et exploitation

| Message ou symptôme | Vérification |
|---|---|
| Onglets Student ou Inscription indisponibles sur 8081 | Ouvrez le portail sur **8080** pour passer par la Gateway. |
| Gateway retourne 503 au démarrage | Vérifiez les trois instances dans Eureka et laissez le temps au registre d’être rafraîchi. Consultez ensuite les journaux. |
| Student répond 401 immédiatement | Vérifiez que le JWT d’accès est en cours de validité et qu’Auth et Student utilisent le même `JWT_SECRET`. |
| « Rattachement académique en attente de validation » | Définissez une année courante dans le référentiel, préparez le dossier de cette année et validez-le. |
| La recherche ne trouve aucun dossier | L’étudiant doit avoir ouvert **Mon dossier étudiant** au moins une fois. Vérifiez aussi l’année et les filtres. |
| 412 en modifiant le dossier | Une autre opération a changé sa version. Rechargez avant de confirmer à nouveau. |
| 422 au moment de l’affectation | L’offre a été désactivée ou appartient à une autre année. |
| 422 au moment de finaliser | Vérifiez la liaison, les formalités requises et le rattachement validé dans Student pour l’offre de la campagne. |
| 503 STUDENT_UNAVAILABLE | Vérifiez la santé Student et l’identité de service partagée entre les deux modules. |
| 409 IDEMPOTENCY_KEY_REUSED | Réutilisez une clé uniquement pour rejouer exactement la même commande. |
| L’application ne se connecte plus à un volume existant | Rétablissez le mot de passe PostgreSQL déjà utilisé par ce volume. |

Cette version utilise le rôle **ADMIN** existant pour la scolarité. Les habilitations par faculté, la charge de 500 utilisateurs, le déploiement Kubernetes et la politique de conservation des données restent à valider avant exploitation institutionnelle. Le QR et la page CMM provisoire restent dans Auth. Le moteur de cours et la page CMM métier seront intégrés dans le lot concerné.

Les pièces sont conservées en privé dans PostgreSQL avec le dossier. Le service vérifie leur format et limite leur taille. Le contrôle livré est structurel. Une analyse antivirus dédiée, le chiffrement opérationnel des sauvegardes et les durées de conservation sont à prévoir avant un traitement institutionnel. La fiche PDF est produite par CampusConnect et n’est pas signée électroniquement.

Pour une sauvegarde cohérente, conservez ensemble les bases Auth, Student et Inscription. Sauvegardez enrollment_db avec `pg_dump -Fc`. Restaurez dans une base de test avec `pg_restore --exit-on-error`, faites pointer l’instance de test vers cette base et vérifiez les références, les pièces et la fiche PDF. Les pièces suivent la sauvegarde PostgreSQL.

Les métriques HTTP exposées par Actuator permettent de suivre les délais et erreurs de dépôt et de finalisation. Les états des files de contrôle se lisent dans la file de scolarité. Pour l’exploitation, utilisez aussi les agrégats des états et les dates de dépôt du journal. Les alertes et les objectifs de service doivent être définis avec l’équipe.

En environnement partagé, protégez les accès réseau aux services internes, imposez HTTPS au point d’entrée et fournissez les secrets via votre environnement de déploiement. La configuration Compose fournie cible un poste local.

---

## 8. Dépannage rapide (Docker, Windows, tunnel)

| Symptôme | Cause et remède |
|---|---|
| `python scripts/campus.py doctor` signale Docker arrêté | Démarrez Docker Desktop (Windows) ou `sudo systemctl start docker` (Linux). |
| Windows : `exec ./docker-entrypoint.sh: no such file or directory` | Fins de ligne CRLF dans un clone Git. Le Dockerfile les corrige désormais ; sinon `git config core.autocrlf false` puis recloner. |
| Erreur « Exécutez python scripts/init-local.py » | Commande Compose lancée sans `--env-file auth_service/.env`. Utilisez `campus.py`. |
| Gateway 503 les premières minutes | Les services s'enregistrent dans Eureka (rafraîchi toutes les 10 s). `campus.py status --wait 240`. |
| Student répond `AUTH_UNAVAILABLE` | `DJANGO_ALLOWED_HOSTS` doit contenir `auth-service` (Student appelle Auth sous ce nom). |
| Bandeau « Configuration proxy à corriger » ou clé d'accès refusée sur le tunnel | `TRUST_PROXY_HEADERS` doit valoir `true` et la Gateway doit avoir `trusted-proxies` (`config-repo/api-gateway.yml`). Sans cela elle supprime `X-Forwarded-Proto`. Relancez `up`. |
| Empreinte refusée après un nouveau tunnel rapide | Normal : la clé est liée à l'ancien nom d'hôte. Réenrôlez ou passez au tunnel nommé. |
| `429` à l'inscription | Limites par IP partagées : relevez `THROTTLE_REGISTER_PER_HOUR`. |
| « Aucune URL trycloudflare.com trouvée » | Pas d'accès à Cloudflare : testez `--protocol http2`, un autre réseau, ou la méthode C (USB). `campus.py logs tunnel` donne la cause. |
| Port déjà utilisé | Arrêtez l'autre programme (`doctor` liste les ports occupés). |

Les anciens scripts de diagnostic sont archivés dans `scripts/legacy/`.

---

## 9. Ce qui a été harmonisé dans cette version

- **Gateway** : ajout de `trusted-proxies` ; sans lui, Cloudflare ne pouvait pas transmettre `X-Forwarded-Proto` (WebAuthn et QR en échec sur HTTPS).
- **Compose** : nom de projet fixe (`campusconnect`), `TRUST_PROXY_HEADERS` à `true` (cohérent avec `.env.example`), healthcheck Gateway, tunnel Cloudflare paramétrable et tunnel nommé.
- **Scripts** : `scripts/campus.py` unique pour Linux et Windows ; `init-local.py` et `generate_env.py` écrivent en UTF-8 (les accents cassaient le `.env` sous Windows) ; la recette lit `auth_service/.env`.
- **Auth** : bandeau de diagnostic d'origine dans le portail, tests `test_proxy.py`, garde CRLF dans le Dockerfile.
- **Configuration** : `.env.example` complet (il manquait `auth-service` dans `DJANGO_ALLOWED_HOSTS`, ce qui cassait Student → Auth) ; `.gitattributes`, `.gitignore`, `.dockerignore` alignés.
- **Racine** : scripts de debug obsolètes déplacés dans `scripts/legacy/`.

Points non traités, à décider : les dossiers mélangent `auth_service` et `student-service` (tirets et underscores), et les deux `SecurityConfig` Java sont des copies. Le conteneur Auth reçoit tout `auth_service/.env`, donc aussi les mots de passe des autres bases : à restreindre avant un déploiement partagé.
