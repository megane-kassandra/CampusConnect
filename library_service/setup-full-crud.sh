#!/usr/bin/env bash
set -e

info() { printf '\033[1;34m[crud-complet]\033[0m %s\n' "$*"; }

# 1. Installer Pillow (requis pour ImageField)
info "Installation de Pillow..."
uv add pillow

# 2. Mettre à jour le modèle Book (Image + Description)
info "Mise à jour du modèle Book (Image + Description)..."
cat > catalog/models.py << 'EOF'
from django.db import models

class Book(models.Model):
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255)
    isbn = models.CharField(max_length=13, unique=True)
    stock = models.PositiveIntegerField(default=1)
    # Upload d'image
    image = models.ImageField(upload_to='books/', blank=True, null=True)
    # Description
    description = models.TextField(blank=True, null=True, help_text="Résumé du livre")

    def __str__(self): return self.title
EOF

# 3. Configurer les médias dans settings.py
info "Configuration des fichiers médias..."
python3 -c "
path = 'config/settings.py'
with open(path, 'r') as f:
    content = f.read()

media_config = '''
# Configuration pour les fichiers uploadés (images)
import os
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
'''

if 'MEDIA_URL' not in content:
    content += media_config
    with open(path, 'w') as f:
        f.write(content)
"

# 4. Configurer les URLs pour les médias
info "Configuration des URLs pour les médias..."
python3 -c "
path = 'config/urls.py'
with open(path, 'r') as f:
    content = f.read()

if 'static(settings.MEDIA_URL' not in content:
    content = content.replace(
        'urlpatterns = [',
        'from django.conf import settings\nfrom django.conf.urls.static import static\n\nurlpatterns = ['
    )
    content += '\nif settings.DEBUG:\n    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)\n'
    
    with open(path, 'w') as f:
        f.write(content)
"

# 5. Mettre à jour les vues (Ajouter image et description aux formulaires)
info "Mise à jour des vues..."
cat > webui/views.py << 'EOF'
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from catalog.models import Book
from loans.models import Loan

class RoleMixin:
    def dispatch(self, request, *args, **kwargs):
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
    # On inclut 'image' et 'description'
    fields = ['title', 'author', 'isbn', 'stock', 'image', 'description']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

class BookUpdateView(RoleMixin, UpdateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock', 'image', 'description']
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

# 6. Mettre à jour le formulaire (avec enctype pour l'image)
info "Mise à jour du formulaire HTML..."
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
                <!-- enctype="multipart/form-data" est OBLIGATOIRE pour l'upload d'image -->
                <form method="post" enctype="multipart/form-data">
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

# 7. Mettre à jour la liste (Image + Description)
info "Mise à jour de la liste HTML..."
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
            {% if book.image %}
                <img src="{{ book.image.url }}" class="card-img-top" alt="{{ book.title }}" style="height: 250px; object-fit: contain; background-color: #f8f9fa;">
            {% else %}
                <div class="bg-secondary text-white d-flex justify-content-center align-items-center" style="height: 250px;">
                    Pas d'image
                </div>
            {% endif %}
            <div class="card-body d-flex flex-column">
                <h5 class="card-title">{{ book.title }}</h5>
                <h6 class="card-subtitle mb-2 text-muted">{{ book.author }}</h6>
                <p class="card-text small mb-1">ISBN: {{ book.isbn }}</p>
                
                <!-- Affichage de la description (tronquée) -->
                {% if book.description %}
                    <p class="card-text text-muted small"><em>"{{ book.description|truncatewords:20 }}"</em></p>
                {% endif %}
                
                <p class="card-text mb-3 mt-auto">Stock : <span class="badge bg-info">{{ book.stock }}</span></p>
                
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

# 8. Appliquer les migrations
info "Application des migrations (Image + Description)..."
uv run python manage.py makemigrations
uv run python manage.py migrate

echo "=================================================="
info "✅ CRUD complet avec Image et Description !"
echo "Relancez le serveur :"
echo "  uv run python manage.py runserver 0.0.0.0:8087"
echo "Puis allez sur http://localhost:8087/web/ pour tester."
echo "=================================================="
