from django.db import models

class Book(models.Model):
    CATEGORY_CHOICES = [
        ('ROMAN', 'Roman'),
        ('SCIENCE', 'Science'),
        ('DROIT', 'Droit'),
        ('INFORMATIQUE', 'Informatique'),
        ('AUTRE', 'Autre'),
    ]
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255)
    isbn = models.CharField(max_length=13, unique=True)
    stock = models.PositiveIntegerField(default=1)
    image = models.ImageField(upload_to='books/', blank=True, null=True)
    description = models.TextField(blank=True, null=True, help_text="Résumé du livre")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='AUTRE')

    def __str__(self): return self.title
