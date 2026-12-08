import logging
logger = logging.getLogger(__name__)

def register(enabled, server_url, app_name, host, port):
    if not enabled:
        return False
    try:
        import py_eureka_client.eureka_client as eureka_client
        eureka_client.init(
            eureka_server=server_url, app_name=app_name, instance_host=host, instance_port=port,
            health_check_url=f"http://{host}:{port}/health", home_page_url=f"http://{host}:{port}/health",
        )
        return True
    except Exception as exc:
        logger.warning("Enregistrement Eureka impossible : %s", exc)
        return False
