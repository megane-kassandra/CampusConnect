from rest_framework import viewsets
from .models import Book
from .serializers import BookSerializer
from core.permissions import IsAdminOrLecturer

class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all().order_by('id') # <-- Ajout du order_by
    serializer_class = BookSerializer
    permission_classes = [IsAdminOrLecturer]
