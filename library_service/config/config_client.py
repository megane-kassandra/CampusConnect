import base64, json, logging, re, urllib.error, urllib.request
logger = logging.getLogger(__name__)
_INDEX = re.compile(r"^(?P<base>.+)\[(?P<i>\d+)\]$")

def flatten_property_sources(property_sources):
    merged = {}
    for source in reversed(property_sources or []):
        merged.update(source.get("source", {}))
    return merged

def fetch_properties(url, app, profile, username, password, timeout=3.0):
    endpoint = f"{url.rstrip('/')}/{app}/{profile}"
    request = urllib.request.Request(endpoint, headers={"Accept": "application/json"})
    if username:
        token = base64.b64encode(f"{username}:{password or ''}".encode()).decode()
        request.add_header("Authorization", f"Basic {token}")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read().decode("utf-8"))
    return flatten_property_sources(body.get("propertySources"))

def load_remote_config(environ):
    if str(environ.get("CONFIG_SERVER_ENABLED", "false")).lower() != "true":
        return {}
    required = str(environ.get("CONFIG_SERVER_REQUIRED", "false")).lower() == "true"
    try:
        props = fetch_properties(
            url=environ.get("CONFIG_SERVER_URL", "http://localhost:8888"),
            app=environ.get("CONFIG_APP_NAME", "library-service"),
            profile=environ.get("CONFIG_PROFILE", "dev"),
            username=environ.get("CONFIG_SERVER_USERNAME", "config-client"),
            password=environ.get("CONFIG_CLIENT_PASSWORD", ""),
            timeout=float(environ.get("CONFIG_SERVER_TIMEOUT", "3")),
        )
        return props
    except Exception as exc:
        if required:
            raise RuntimeError(f"Config Server injoignable ({exc})") from exc
        logger.warning("Config Server injoignable, valeurs par défaut utilisées : %s", exc)
        return {}
