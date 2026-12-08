FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt . 
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
ENV PORT=8083
CMD ["sh", "-c", "python app.py"]
