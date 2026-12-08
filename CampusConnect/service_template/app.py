"""Modèle de microservice CampusConnect (Python/Flask) : à copier, renommer, compléter.

1. Remplacez SERVICE_NAME / PORT (ou variables d'environnement).
2. Ajoutez vos routes sous /api/<votre-prefixe>/... protégées par @require_jwt().
3. Ajoutez la route dans api-gateway.yml (voir README, « Ajouter un service »).
"""
import os

from flask import Flask, g, jsonify

from auth_jwt import require_jwt
from eureka_client import EurekaClient

SERVICE_NAME = os.getenv("SERVICE_NAME", "COURSE-SERVICE")      # nom Eureka = lb://COURSE-SERVICE dans la Gateway
PORT = int(os.getenv("PORT", "8083"))

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify(status="UP")


@app.get("/api/courses/ping")
@require_jwt()
def ping():
    return jsonify(service=SERVICE_NAME, user=g.user["email"], role=g.user["role"], matricule=g.user.get("matricule"))


@app.get("/api/courses/admin-only")
@require_jwt("ADMIN", "LECTURER")
def staff():
    return jsonify(message="réservé aux enseignants et administrateurs")


if __name__ == "__main__":
    if os.getenv("EUREKA_ENABLED", "true").lower() == "true":
        EurekaClient(os.getenv("EUREKA_URL", "http://localhost:8761/eureka"), SERVICE_NAME,
                     os.getenv("EUREKA_INSTANCE_HOST", ""), PORT).start()
    app.run(host="0.0.0.0", port=PORT)
