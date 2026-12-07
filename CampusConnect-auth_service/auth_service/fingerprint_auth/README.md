# fingerprint_auth — empreinte via WebAuthn

Stratégie `FingerprintAuthentication` (+ `WebAuthnService`, indépendant de HTTP). Le serveur ne reçoit jamais l'empreinte :
seulement une **clé publique** et une **preuve signée** (challenge 32 octets, 5 min, usage unique ; origine, RP ID,
`sign_count` et `user_verification=required` vérifiés). RP ID et origine sont déduits de l'hôte de la requête (tunnel HTTPS) ou
fixés par `WEBAUTHN_RP_ID` / `WEBAUTHN_ORIGIN` en production. Détails d'usage : README racine, section « Tester sur téléphone ».

Limite assumée : WebAuthn prouve une *vérification utilisateur locale* (empreinte, visage ou PIN selon l'appareil), pas que c'était une empreinte.
