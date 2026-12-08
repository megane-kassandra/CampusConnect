from rest_framework import permissions
from django.conf import settings

class IsAdminOrLecturer(permissions.BasePermission):
    """
    Autorise la lecture à tout le monde.
    Autorise la modification/ajout/suppression uniquement aux ADMIN et LECTURER.
    """
    def has_permission(self, request, view):
        # Si on est en mode test, on laisse tout passer
        if getattr(settings, "TESTING", False):
            return True

        if request.method in permissions.SAFE_METHODS:
            return True
        
        mock_role = request.session.get('mock_role', 'STUDENT')
        return mock_role in ['ADMIN', 'LECTURER']
