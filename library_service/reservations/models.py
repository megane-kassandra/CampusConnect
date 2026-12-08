import uuid
from django.db import models
from catalog.models import Book

class Reservation(models.Model):
    STATUS_CHOICES = [
        ('EN_ATTENTE', 'En attente'),
        ('NOTIFIE', 'Notifié'),
        ('ANNULE', 'Annulé'),
    ]
    book = models.ForeignKey(Book, on_delete=models.CASCADE)
    user_id = models.UUIDField(default=uuid.uuid4, editable=False)
    user_name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='EN_ATTENTE')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user_name} attend {self.book.title}"
