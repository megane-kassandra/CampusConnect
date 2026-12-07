FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8081 FACE_MODELS_DIR=/app/models
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Modèles faciaux (≈15 Mo, empreinte SHA-256 vérifiée) intégrés à l'image.
RUN DJANGO_DEBUG=true python manage.py download_face_models 2>&1 | tail -1
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8081
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/health'%os.environ.get('PORT','8081'),timeout=4)"
ENTRYPOINT ["./docker-entrypoint.sh"]
