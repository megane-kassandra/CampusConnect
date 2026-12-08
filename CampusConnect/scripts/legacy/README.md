# Scripts historiques

Ces scripts datent des premiers essais du Config Server et de la Gateway. Ils ne font **pas** partie du
démarrage actuel (Docker Compose, voir le README racine) et sont conservés pour mémoire.

| Script | Remarque |
|---|---|
| `run-config-server.sh` | Config Server en mode Git. Attend un script `init-config-repo.sh` qui n'existe plus ; le mode `native` de Compose le remplace. |
| `debug-config-server.sh` | Diagnostic du Config Server en mode Git (`.env.config`). |
| `diagnose.sh`, `diagnose2.sh` | Diagnostic du 404 Actuator de la Gateway. Chemin codé en dur (`~/Bureau/TP INF4057/CampusConnect`). |

Pour diagnostiquer la pile actuelle, utilisez `python scripts/campus.py status` et `python scripts/campus.py logs`.
