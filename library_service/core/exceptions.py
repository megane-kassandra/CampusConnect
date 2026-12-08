from rest_framework.views import exception_handler as drf_exception_handler

def exception_handler(exc, context):
    # Appelle le vrai gestionnaire de DRF (et non pas lui-même)
    response = drf_exception_handler(exc, context)
    if response is not None:
        response.data = {'error': response.status_text, 'details': response.data}
    return response
