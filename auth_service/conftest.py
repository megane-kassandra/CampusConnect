import pytest


@pytest.fixture(autouse=True)
def _isolated(settings):
    """Moteur facial simulé (aucun modèle requis), Eureka/Config Server coupés, conteneur recréé à chaque test."""
    from authentication.container import reset_container
    from facial_auth.engines import build_engine
    settings.FACE_ENGINE = "fake"
    settings.EUREKA_ENABLED = False
    build_engine.cache_clear()
    reset_container()
    yield
    build_engine.cache_clear()
    reset_container()
