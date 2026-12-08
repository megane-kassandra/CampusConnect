#!/usr/bin/env bash
set -e

SERVICE_DIR="$(pwd)"
info() { printf '\033[1;34m[webui]\033[0m %s\n' "$*"; }

# 1. Création de l'application webui
info "Création de l'application webui..."
mkdir -p webui/templates/webui
touch webui/__init__.py

cat > webui/apps.py << 'EOF'
from django.apps import AppConfig

class WebuiConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'webui'
EOF

# 2. Les Vues (Views)
info "Création des vues..."
cat > webui/views.py << 'EOF'
from django.shortcuts import render, redirect
from django.views.generic import ListView, CreateView
from django.urls import reverse_lazy
from catalog.models import Book
from loans.models import Loan

class BookListView(ListView):
    model = Book
    template_name = 'webui/book_list.html'
    context_object_name = 'books'

class BookCreateView(CreateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

def borrow_book(request, pk):
    book = Book.objects.get(pk=pk)
    if book.stock > 0:
        book.stock -= 1
        book.save()
        # Simulation d'un emprunt par un utilisateur (UUID fictif)
        Loan.objects.create(book=book, user_id="00000000-0000-0000-0000-000000000000")
    return redirect('book-list')

class LoanListView(ListView):
    model = Loan
    template_name = 'webui/loan_list.html'
    context_object_name = 'loans'
EOF

# 3. Les URLs
info "Création des URLs..."
cat > webui/urls.py << 'EOF'
from django.urls import path
from . import views

urlpatterns = [
    path('', views.BookListView.as_view(), name='book-list'),
    path('add/', views.BookCreateView.as_view(), name='book-add'),
    path('borrow/<int:pk>/', views.borrow_book, name='book-borrow'),
    path('loans/', views.LoanListView.as_view(), name='loan-list'),
]
EOF

# 4. Les Templates HTML (avec Bootstrap 5)
info "Création des templates HTML..."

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
            <div class="navbar-nav ms-auto">
                <a class="nav-link" href="{% url 'book-list' %}">Catalogue</a>
                <a class="nav-link" href="{% url 'loan-list' %}">Mes Emprunts</a>
                <a class="btn btn-light btn-sm ms-3" href="{% url 'book-add' %}">+ Ajouter un livre</a>
            </div>
        </div>
    </nav>
    <div class="container">
        {% block content %}{% endblock %}
    </div>
</body>
</html>
EOF

cat > webui/templates/webui/book_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<h2 class="mb-4">Catalogue des livres</h2>
<div class="row">
    {% for book in books %}
    <div class="col-md-4 mb-4">
        <div class="card shadow-sm h-100">
            <div class="card-body">
                <h5 class="card-title">{{ book.title }}</h5>
                <h6 class="card-subtitle mb-2 text-muted">{{ book.author }}</h6>
                <p class="card-text small">ISBN: {{ book.isbn }}</p>
                <p class="card-text">Stock : <span class="badge bg-info">{{ book.stock }}</span></p>
                {% if book.stock > 0 %}
                    <a href="{% url 'book-borrow' book.pk %}" class="btn btn-success w-100">Emprunter</a>
                {% else %}
                    <button class="btn btn-secondary w-100" disabled>Indisponible</button>
                {% endif %}
            </div>
        </div>
    </div>
    {% empty %}
    <div class="alert alert-warning">Aucun livre dans la bibliothèque.</div>
    {% endfor %}
</div>
{% endblock %}
EOF

cat > webui/templates/webui/book_form.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card shadow">
            <div class="card-header bg-primary text-white">
                <h4 class="mb-0">Ajouter un livre</h4>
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

cat > webui/templates/webui/loan_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<h2 class="mb-4">Mes Emprunts</h2>
<table class="table table-striped table-hover shadow-sm">
    <thead class="table-dark">
        <tr>
            <th>Livre</th>
            <th>Date d'emprunt</th>
            <th>Date de retour</th>
        </tr>
    </thead>
    <tbody>
        {% for loan in loans %}
        <tr>
            <td>{{ loan.book.title }}</td>
            <td>{{ loan.loan_date|date:"d/m/Y H:i" }}</td>
            <td>{{ loan.return_date|default:"Non rendu" }}</td>
        </tr>
        {% empty %}
        <tr><td colspan="3" class="text-center">Aucun emprunt en cours.</td></tr>
        {% endfor %}
    </tbody>
</table>
{% endblock %}
EOF

# 5. Modification du settings.py pour ajouter l'app et les templates
info "Mise à jour de config/settings.py..."
python3 -c "
import re
path = 'config/settings.py'
with open(path, 'r') as f:
    content = f.read()

# Ajouter l'app webui
if '\"webui\"' not in content:
    content = content.replace('\"reservations\",', '\"reservations\",\n    \"webui\",')

# Ajouter la configuration TEMPLATES si elle n'existe pas
if 'TEMPLATES =' not in content:
    templates_config = '''
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
            ],
        },
    },
]
'''
    content = content.replace('WSGI_APPLICATION =', templates_config + '\nWSGI_APPLICATION =')

with open(path, 'w') as f:
    f.write(content)
"

# 6. Modification du urls.py principal
info "Mise à jour de config/urls.py..."
python3 -c "
path = 'config/urls.py'
with open(path, 'r') as f:
    content = f.read()

if 'webui.urls' not in content:
    content = content.replace(
        'urlpatterns = [',
        'urlpatterns = [\n    path(\"web/\", include(\"webui.urls\")),'
    )

with open(path, 'w') as f:
    f.write(content)
"

echo "=================================================="
info "✅ Interface Web générée avec succès !"
echo "Pour la tester :"
echo "  1. uv run python manage.py runserver 0.0.0.0:8087"
echo "  2. Ouvrez votre navigateur sur http://localhost:8087/web/"
echo "=================================================="
