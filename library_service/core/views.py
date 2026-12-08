from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    return Response({'status': 'UP'})

def not_found(request, exception):
    from django.http import JsonResponse
    return JsonResponse({'error': 'Not Found'}, status=404)

def server_error(request):
    from django.http import JsonResponse
    return JsonResponse({'error': 'Server Error'}, status=500)
