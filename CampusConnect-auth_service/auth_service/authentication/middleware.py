import json
import logging
import uuid


class RequestIdMiddleware:
    """Ajoute un request_id (entrée X-Request-ID ou généré) aux réponses et aux journaux (NFR-05)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.request_id = rid[:64]
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        return response


class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname,
                "logger": record.name, "message": record.getMessage()}
        if record.exc_info:
            data["exc"] = self.formatException(record.exc_info).splitlines()[-1]
        return json.dumps(data, ensure_ascii=False)
