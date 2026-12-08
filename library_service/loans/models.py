import uuid
from django.db import models
from catalog.models import Book

class Loan(models.Model):
    STATUS_CHOICES = [
        ('EN_COURS', 'En cours'),
        ('RENDU', 'Rendu'),
    ]
    
    book = models.ForeignKey(Book, on_delete=models.CASCADE)
    user_id = models.UUIDField(default=uuid.uuid4, editable=False)
    user_name = models.CharField(max_length=255, blank=True, default="Étudiant Anonyme")
    loan_date = models.DateTimeField(auto_now_add=True)
    # null=True autorise les anciennes lignes à avoir une valeur vide
    due_date = models.DateField(null=True, blank=True)
    return_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='EN_COURS')
    qr_token = models.CharField(max_length=100, unique=True, blank=True)
    validated_by = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return f"{self.book.title} - {self.user_name}"
