#!/usr/bin/env bash
set -e

SERVICE_DIR="$(pwd)"
info() { printf '\033[1;34m[crud]\033[0m %s\n' "$*"; }

# 1. Mise à jour du modèle (Ajout de l'image)
info "Mise à jour du modèle Book..."
cat > catalog/models.py << 'EOF'
from django.db import models

class Book(models.Model):
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255)
    isbn = models.CharField(max_length=13, unique=True)
    stock = models.PositiveIntegerField(default=1)
    image_url = models.URLField(max_length=500, blank=True, null=True) # Nouveau champ

    def __str__(self): return self.title
EOF

# 2. Mise à jour du Serializer
info "Mise à jour du Serializer..."
cat > catalog/serializers.py << 'EOF'
from rest_framework import serializers
from .models import Book

class BookSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = '__all__'
EOF

# 3. Création d'une permission personnalisée
info "Création de la permission IsAdminOrLecturer..."
cat > core/permissions.py << 'EOF'
from rest_framework import permissions

class IsAdminOrLecturer(permissions.BasePermission):
    """
    Autorise la lecture à tout le monde.
    Autorise la modification/ajout/suppression uniquement aux ADMIN et LECTURER.
    """
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        
        # Simulation pour le web (ou via JWT pour l'API)
        mock_role = request.session.get('mock_role', 'STUDENT')
        return mock_role in ['ADMIN', 'LECTURER']
EOF

# 4. Mise à jour de l'API (Catalog)
info "Mise à jour de l'API Catalog..."
cat > catalog/views.py << 'EOF'
from rest_framework import viewsets
from .models import Book
from .serializers import BookSerializer
from core.permissions import IsAdminOrLecturer

class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all()
    serializer_class = BookSerializer
    permission_classes = [IsAdminOrLecturer]
EOF

cat > catalog/urls.py << 'EOF'
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import BookViewSet

router = DefaultRouter()
router.register(r'books', BookViewSet)

urlpatterns = [
    path('', include(router.urls)),
]
EOF

# 5. Mise à jour des Vues Web (Frontend)
info "Mise à jour des vues Web..."
cat > webui/views.py << 'EOF'
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from catalog.models import Book
from loans.models import Loan

class RoleMixin:
    def dispatch(self, request, *args, **kwargs):
        # On force le rôle ADMIN par défaut pour que tu puisses tester
        if 'mock_role' not in request.session:
            request.session['mock_role'] = 'ADMIN'
        return super().dispatch(request, *args, **kwargs)

def set_role(request, role):
    request.session['mock_role'] = role
    return redirect(request.META.get('HTTP_REFERER', 'book-list'))

class BookListView(RoleMixin, ListView):
    model = Book
    template_name = 'webui/book_list.html'
    context_object_name = 'books'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role'] = self.request.session.get('mock_role', 'STUDENT')
        return context

class BookCreateView(RoleMixin, CreateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock', 'image_url']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

class BookUpdateView(RoleMixin, UpdateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock', 'image_url']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

class BookDeleteView(RoleMixin, DeleteView):
    model = Book
    template_name = 'webui/book_confirm_delete.html'
    success_url = reverse_lazy('book-list')

def borrow_book(request, pk):
    book = get_object_or_404(Book, pk=pk)
    if book.stock > 0:
        book.stock -= 1
        book.save()
        Loan.objects.create(book=book, user_id="00000000-0000-0000-0000-000000000000")
    return redirect('book-list')

class LoanListView(ListView):
    model = Loan
    template_name = 'webui/loan_list.html'
    context_object_name = 'loans'
EOF

# 6. Mise à jour des URLs Web
cat > webui/urls.py << 'EOF'
from django.urls import path
from . import views

urlpatterns = [
    path('', views.BookListView.as_view(), name='book-list'),
    path('add/', views.BookCreateView.as_view(), name='book-add'),
    path('edit/<int:pk>/', views.BookUpdateView.as_view(), name='book-edit'),
    path('delete/<int:pk>/', views.BookDeleteView.as_view(), name='book-delete'),
    path('borrow/<int:pk>/', views.borrow_book, name='book-borrow'),
    path('loans/', views.LoanListView.as_view(), name='loan-list'),
    path('set-role/<str:role>/', views.set_role, name='set-role'),
]
EOF

# 7. Mise à jour des Templates
info "Mise à jour des templates HTML..."

# Base (Ajout du sélecteur de rôle)
cat > webui/templates/webui/base.html << 'EOF'
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <title>Bibliothèque CampusConnect</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body class="bg-light">
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary mb-4">
        <div class="container">
            <a class="navbar-brand" href="{% url 'book-list' %}">📚 CampusConnect Library</a>
            <div class="navbar-nav ms-auto align-items-center">
                <a class="nav-link" href="{% url 'book-list' %}">Catalogue</a>
                <a class="nav-link" href="{% url 'loan-list' %}">Mes Emprunts</a>
                
                <!-- Sélecteur de rôle de test -->
                <div class="dropdown ms-4">
                    <button class="btn btn-warning btn-sm dropdown-toggle" type="button" data-bs-toggle="dropdown">
                        Rôle actuel : {{ request.session.mock_role|default:"STUDENT" }}
                    </button>
                    <ul class="dropdown-menu">
                        <li><a class="dropdown-item" href="{% url 'set-role' 'ADMIN' %}">👑 Admin</a></li>
                        <li><a class="dropdown-item" href="{% url 'set-role' 'LECTURER' %}">👨‍🏫 Enseignant</a></li>
                        <li><a class="dropdown-item" href="{% url 'set-role' 'STUDENT' %}">🎓 Étudiant</a></li>
                    </ul>
                </div>
            </div>
        </div>
    </nav>
    <div class="container">
        {% block content %}{% endblock %}
    </div>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>
EOF

# Liste des livres (Ajout images, boutons edit/delete)
cat > webui/templates/webui/book_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-4">
    <h2>Catalogue des livres</h2>
    {% if role == 'ADMIN' or role == 'LECTURER' %}
        <a href="{% url 'book-add' %}" class="btn btn-primary">+ Ajouter un livre</a>
    {% endif %}
</div>

<div class="row">
    {% for book in books %}
    <div class="col-md-4 mb-4">
        <div class="card shadow-sm h-100">
            {% if book.image_url %}
                <img src="{{ book.image_url }}" class="card-img-top" alt="{{ book.title }}" style="height: 200px; object-fit: cover;">
            {% else %}
                <div class="bg-secondary text-white d-flex justify-content-center align-items-center" style="height: 200px;">
                    Pas d'image
                </div>
            {% endif %}
            <div class="card-body d-flex flex-column">
                <h5 class="card-title">{{ book.title }}</h5>
                <h6 class="card-subtitle mb-2 text-muted">{{ book.author }}</h6>
                <p class="card-text small mb-1">ISBN: {{ book.isbn }}</p>
                <p class="card-text mb-3">Stock : <span class="badge bg-info">{{ book.stock }}</span></p>
                
                <div class="mt-auto">
                    {% if book.stock > 0 %}
                        <a href="{% url 'book-borrow' book.pk %}" class="btn btn-success w-100 mb-2">Emprunter</a>
                    {% else %}
                        <button class="btn btn-secondary w-100 mb-2" disabled>Indisponible</button>
                    {% endif %}
                    
                    {% if role == 'ADMIN' or role == 'LECTURER' %}
                        <div class="d-flex gap-2">
                            <a href="{% url 'book-edit' book.pk %}" class="btn btn-warning btn-sm w-50">Modifier</a>
                            <a href="{% url 'book-delete' book.pk %}" class="btn btn-danger btn-sm w-50">Supprimer</a>
                        </div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>
    {% empty %}
    <div class="alert alert-warning">Aucun livre dans la bibliothèque.</div>
    {% endfor %}
</div>
{% endblock %}
EOF

# Formulaire (Ajout image)
cat > webui/templates/webui/book_form.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card shadow">
            <div class="card-header bg-primary text-white">
                <h4 class="mb-0">{% if form.instance.pk %}Modifier{% else %}Ajouter{% endif %} un livre</h4>
            </div>
            <div class="card-body">
                <form method="post">
                    {% csrf_token %}
                    {{ form.as_p }}
                    <button type="submit" class="btn btn-success w-100 mt-3">Enregistrer</button>
                    <a href="{% url 'book-list' %}" class="btn btn-outline-secondary w-100 mt-2">Annuler</a>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}
EOF

# Confirmation de suppression
cat > webui/templates/webui/book_confirm_delete.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6 text-center mt-5">
        <h2>Supprimer le livre ?</h2>
        <p>Êtes-vous sûr de vouloir supprimer <strong>{{ object.title }}</strong> ?</p>
        <form method="post">
            {% csrf_token %}
            <button type="submit" class="btn btn-danger">Oui, supprimer</button>
            <a href="{% url 'book-list' %}" class="btn btn-secondary">Annuler</a>
        </form>
    </div>
</div>
{% endblock %}
EOF

# 8. Migrations
info "Application des migrations pour ajouter image_url..."
uv run python manage.py makemigrations
uv run python manage.py migrate

echo "=================================================="
info "✅ CRUD, Images et Rôles (Admin/Enseignant) ajoutés !"
echo "Relancez le serveur :"
echo "  uv run python manage.py runserver 0.0.0.0:8087"
echo "Puis allez sur http://localhost:8087/web/"
echo "=================================================="
