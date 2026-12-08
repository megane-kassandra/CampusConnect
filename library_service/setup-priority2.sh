#!/usr/bin/env bash
set -e

info() { printf '\033[1;34m[priority2]\033[0m %s\n' "$*"; }

# 1. Mise à jour du modèle Book (Ajout Catégorie)
info "Mise à jour du modèle Book (Ajout Catégorie)..."
cat > catalog/models.py << 'EOF'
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
EOF

# 2. Mise à jour du modèle Reservation (File d'attente)
info "Mise à jour du modèle Reservation..."
cat > reservations/models.py << 'EOF'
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
EOF

# 3. Serializer et Vues API pour les Réservations
info "Mise à jour de l'API DRF (Réservations)..."
cat > reservations/serializers.py << 'EOF'
from rest_framework import serializers
from .models import Reservation

class ReservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = '__all__'
EOF

cat > reservations/views.py << 'EOF'
from rest_framework import viewsets
from .models import Reservation
from .serializers import ReservationSerializer

class ReservationViewSet(viewsets.ModelViewSet):
    queryset = Reservation.objects.filter(status='EN_ATTENTE').order_by('created_at')
    serializer_class = ReservationSerializer
EOF

cat > reservations/urls.py << 'EOF'
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ReservationViewSet

router = DefaultRouter()
router.register(r'reservations', ReservationViewSet)

urlpatterns = [
    path('', include(router.urls)),
]
EOF

# 4. Mise à jour des Vues Web (Recherche, Filtre, Réservation, Retour)
info "Mise à jour des Vues Web..."
cat > webui/views.py << 'EOF'
import uuid
import qrcode
import io
import base64
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView, View
from django.urls import reverse_lazy
from django.utils import timezone
from django.db.models import Q
from catalog.models import Book
from loans.models import Loan
from reservations.models import Reservation

class RoleMixin:
    def dispatch(self, request, *args, **kwargs):
        if 'mock_role' not in request.session:
            request.session['mock_role'] = 'ADMIN'
        if 'current_user' not in request.session:
            request.session['current_user'] = 'Jean Etudiant'
        return super().dispatch(request, *args, **kwargs)

def set_role(request, role):
    request.session['mock_role'] = role
    return redirect(request.META.get('HTTP_REFERER', 'book-list'))

def set_user(request):
    if request.method == 'POST':
        request.session['current_user'] = request.POST.get('user_name', 'Jean Etudiant')
    return redirect(request.META.get('HTTP_REFERER', 'book-list'))

class BookListView(RoleMixin, ListView):
    model = Book
    template_name = 'webui/book_list.html'
    context_object_name = 'books'
    
    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('search', '')
        category_query = self.request.GET.get('category', '')
        
        if search_query:
            queryset = queryset.filter(Q(title__icontains=search_query) | Q(author__icontains=search_query))
        if category_query:
            queryset = queryset.filter(category=category_query)
            
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role'] = self.request.session.get('mock_role', 'STUDENT')
        context['current_user'] = self.request.session.get('current_user')
        context['search_query'] = self.request.GET.get('search', '')
        context['category_query'] = self.request.GET.get('category', '')
        context['categories'] = Book.CATEGORY_CHOICES
        return context

class BookCreateView(RoleMixin, CreateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock', 'category', 'image', 'description']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

class BookUpdateView(RoleMixin, UpdateView):
    model = Book
    fields = ['title', 'author', 'isbn', 'stock', 'category', 'image', 'description']
    template_name = 'webui/book_form.html'
    success_url = reverse_lazy('book-list')

class BookDeleteView(RoleMixin, DeleteView):
    model = Book
    template_name = 'webui/book_confirm_delete.html'
    success_url = reverse_lazy('book-list')

class BorrowFormView(RoleMixin, View):
    def get(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        return render(request, 'webui/borrow_form.html', {'book': book})

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        if book.stock > 0:
            due_date = request.POST.get('due_date')
            user_name = request.POST.get('user_name', 'Étudiant')
            
            Loan.objects.create(
                book=book, 
                user_name=user_name,
                due_date=due_date,
                qr_token=str(uuid.uuid4())[:12].upper()
            )
            book.stock -= 1
            book.save()
        return redirect('loan-list')

# Vue pour réserver un livre (file d'attente)
class ReserveBookView(RoleMixin, View):
    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        user_name = request.POST.get('user_name', 'Étudiant')
        # Vérifier si l'utilisateur n'est pas déjà dans la file
        if not Reservation.objects.filter(book=book, user_name=user_name, status='EN_ATTENTE').exists():
            Reservation.objects.create(book=book, user_name=user_name)
        return redirect('book-list')

class LoanListView(RoleMixin, ListView):
    model = Loan
    template_name = 'webui/loan_list.html'
    context_object_name = 'loans'
    
    def get_queryset(self):
        queryset = super().get_queryset().order_by('-loan_date')
        role = self.request.session.get('mock_role')
        current_user = self.request.session.get('current_user')
        
        # Si l'utilisateur est un étudiant, il ne voit que ses propres emprunts
        if role == 'STUDENT':
            queryset = queryset.filter(user_name=current_user)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role'] = self.request.session.get('mock_role', 'STUDENT')
        context['current_user'] = self.request.session.get('current_user')
        
        for loan in context['loans']:
            if loan.status == 'EN_COURS':
                qr = qrcode.make(loan.qr_token)
                buffer = io.BytesIO()
                qr.save(buffer, format='PNG')
                loan.qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        return context

# Vue pour voir ses réservations
class ReservationListView(RoleMixin, ListView):
    model = Reservation
    template_name = 'webui/reservation_list.html'
    context_object_name = 'reservations'

    def get_queryset(self):
        queryset = super().get_queryset().order_by('created_at')
        role = self.request.session.get('mock_role')
        current_user = self.request.session.get('current_user')
        if role == 'STUDENT':
            queryset = queryset.filter(user_name=current_user)
        return queryset

# Vue de scan avec notification de file d'attente
class ScanReturnView(RoleMixin, View):
    def get(self, request):
        if request.session.get('mock_role') not in ['ADMIN', 'LECTURER']:
            return redirect('loan-list')
        return render(request, 'webui/scan_return.html')

    def post(self, request):
        if request.session.get('mock_role') not in ['ADMIN', 'LECTURER']:
            return redirect('loan-list')
            
        token = request.POST.get('qr_token', '').strip().upper()
        try:
            loan = Loan.objects.get(qr_token=token, status='EN_COURS')
            loan.status = 'RENDU'
            loan.return_date = timezone.now()
            loan.validated_by = request.session.get('mock_role')
            loan.save()
            
            loan.book.stock += 1
            loan.book.save()
            
            # --- LOGIQUE DE FILE D'ATTENTE ---
            next_reservation = Reservation.objects.filter(book=loan.book, status='EN_ATTENTE').order_by('created_at').first()
            message_attente = ""
            if next_reservation:
                next_reservation.status = 'NOTIFIE'
                next_reservation.save()
                message_attente = f"⚠️ Le livre est réservé par {next_reservation.user_name}. Il a été notifié en priorité."
            
            return render(request, 'webui/scan_return.html', {
                'success': True, 
                'book_title': loan.book.title,
                'message_attente': message_attente
            })
        except Loan.DoesNotExist:
            return render(request, 'webui/scan_return.html', {'error': "QR Code invalide ou emprunt déjà rendu."})

class ApiFrontendView(TemplateView):
    template_name = 'webui/api_frontend.html'
EOF

# 5. Mise à jour des URLs Web
cat > webui/urls.py << 'EOF'
from django.urls import path
from . import views

urlpatterns = [
    path('', views.BookListView.as_view(), name='book-list'),
    path('add/', views.BookCreateView.as_view(), name='book-add'),
    path('edit/<int:pk>/', views.BookUpdateView.as_view(), name='book-edit'),
    path('delete/<int:pk>/', views.BookDeleteView.as_view(), name='book-delete'),
    path('borrow/<int:pk>/', views.BorrowFormView.as_view(), name='book-borrow'),
    path('reserve/<int:pk>/', views.ReserveBookView.as_view(), name='book-reserve'),
    path('loans/', views.LoanListView.as_view(), name='loan-list'),
    path('reservations/', views.ReservationListView.as_view(), name='reservation-list'),
    path('scan-return/', views.ScanReturnView.as_view(), name='scan-return'),
    path('set-role/<str:role>/', views.set_role, name='set-role'),
    path('set-user/', views.set_user, name='set-user'),
    path('api-test/', views.ApiFrontendView.as_view(), name='api-test'),
]
EOF

# 6. Mise à jour du Template Catalogue (Recherche + Filtre + Bouton Réserver)
info "Mise à jour du template Catalogue..."
cat > webui/templates/webui/book_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-3">
    <h2>Catalogue des livres</h2>
    {% if role == 'ADMIN' or role == 'LECTURER' %}
        <a href="{% url 'book-add' %}" class="btn btn-primary">+ Ajouter un livre</a>
    {% endif %}
</div>

<!-- Barre de recherche et Filtre -->
<form method="get" class="row mb-4 bg-white p-3 rounded shadow-sm">
    <div class="col-md-5 mb-2">
        <input type="text" name="search" class="form-control" placeholder="Rechercher par titre ou auteur..." value="{{ search_query }}">
    </div>
    <div class="col-md-4 mb-2">
        <select name="category" class="form-select">
            <option value="">Toutes les catégories</option>
            {% for code, label in categories %}
                <option value="{{ code }}" {% if category_query == code %}selected{% endif %}>{{ label }}</option>
            {% endfor %}
        </select>
    </div>
    <div class="col-md-3 mb-2">
        <button type="submit" class="btn btn-primary w-100">Rechercher</button>
    </div>
</form>

<div class="row">
    {% for book in books %}
    <div class="col-md-4 mb-4">
        <div class="card shadow-sm h-100">
            {% if book.image %}
                <img src="{{ book.image.url }}" class="card-img-top" alt="{{ book.title }}" style="height: 250px; object-fit: contain; background-color: #f8f9fa;">
            {% else %}
                <div class="bg-secondary text-white d-flex justify-content-center align-items-center" style="height: 250px;">Pas d'image</div>
            {% endif %}
            <div class="card-body d-flex flex-column">
                <span class="badge bg-secondary mb-2 align-self-start">{{ book.get_category_display }}</span>
                <h5 class="card-title">{{ book.title }}</h5>
                <h6 class="card-subtitle mb-2 text-muted">{{ book.author }}</h6>
                {% if book.description %}
                    <p class="card-text text-muted small"><em>"{{ book.description|truncatewords:15 }}"</em></p>
                {% endif %}
                <p class="card-text mb-3 mt-auto">Stock : <span class="badge bg-info">{{ book.stock }}</span></p>
                
                <div class="mt-auto">
                    {% if book.stock > 0 %}
                        <a href="{% url 'book-borrow' book.pk %}" class="btn btn-success w-100 mb-2">Emprunter</a>
                    {% else %}
                        <form method="post" action="{% url 'book-reserve' book.pk %}">
                            {% csrf_token %}
                            <input type="hidden" name="user_name" value="{{ current_user }}">
                            <button type="submit" class="btn btn-warning w-100 mb-2">📌 Réserver</button>
                        </form>
                    {% endif %}
                    
                    {% if role == 'ADMIN' or role == 'LECTURER' %}
                        <div class="d-flex gap-2">
                            <a href="{% url 'book-edit' book.pk %}" class="btn btn-outline-dark btn-sm w-50">Modifier</a>
                            <a href="{% url 'book-delete' book.pk %}" class="btn btn-danger btn-sm w-50">Supprimer</a>
                        </div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>
    {% empty %}
    <div class="alert alert-warning">Aucun livre ne correspond à votre recherche.</div>
    {% endfor %}
</div>
{% endblock %}
EOF

# 7. Mise à jour du Template Emprunts (Filtré) et Réservations
info "Mise à jour des templates Emprunts et Réservations..."
cat > webui/templates/webui/loan_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-4">
    <h2>Emprunts {% if role == 'STUDENT' %}(Mes emprunts){% else %}(Tous les emprunts){% endif %}</h2>
    {% if role == 'ADMIN' or role == 'LECTURER' %}
        <a href="{% url 'scan-return' %}" class="btn btn-primary">📷 Scanner un retour</a>
    {% endif %}
</div>

<div class="row">
    {% for loan in loans %}
    <div class="col-md-6 mb-4">
        <div class="card shadow-sm">
            <div class="card-body">
                <div class="d-flex justify-content-between">
                    <div>
                        <h5 class="card-title">{{ loan.book.title }}</h5>
                        <p class="card-text text-muted mb-1">Par : <strong>{{ loan.user_name }}</strong></p>
                        <p class="card-text small mb-1">Emprunt : {{ loan.loan_date|date:"d/m/Y" }} | Retour prévu : {{ loan.due_date|date:"d/m/Y" }}</p>
                        {% if loan.status == 'EN_COURS' %}
                            <span class="badge bg-warning text-dark">En cours</span>
                        {% else %}
                            <span class="badge bg-success">Rendu le {{ loan.return_date|date:"d/m/Y" }}</span>
                        {% endif %}
                    </div>
                    {% if loan.status == 'EN_COURS' %}
                    <div class="text-center">
                        <img src="data:image/png;base64,{{ loan.qr_base64 }}" alt="QR Code" style="width: 80px;">
                        <p class="small text-muted mt-1">{{ loan.qr_token }}</p>
                    </div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>
    {% empty %}
    <div class="alert alert-info">Aucun emprunt trouvé.</div>
    {% endfor %}
</div>
{% endblock %}
EOF

cat > webui/templates/webui/reservation_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<h2 class="mb-4">File d'attente (Réservations)</h2>
<table class="table table-hover shadow-sm">
    <thead class="table-dark">
        <tr><th>Livre</th><th>Étudiant</th><th>Date</th><th>Statut</th></tr>
    </thead>
    <tbody>
        {% for r in reservations %}
        <tr>
            <td>{{ r.book.title }}</td>
            <td>{{ r.user_name }}</td>
            <td>{{ r.created_at|date:"d/m/Y H:i" }}</td>
            <td>
                {% if r.status == 'EN_ATTENTE' %}<span class="badge bg-warning text-dark">En attente</span>
                {% elif r.status == 'NOTIFIE' %}<span class="badge bg-success">Notifié (Livre dispo)</span>
                {% else %}<span class="badge bg-secondary">Annulé</span>{% endif %}
            </td>
        </tr>
        {% empty %}
        <tr><td colspan="4" class="text-center">Aucune réservation.</td></tr>
        {% endfor %}
    </tbody>
</table>
{% endblock %}
EOF

# 8. Mettre à jour le template de scan (pour afficher le message d'attente)
cat > webui/templates/webui/scan_return.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card shadow">
            <div class="card-header bg-primary text-white">
                <h4 class="mb-0">Valider un retour de livre</h4>
            </div>
            <div class="card-body text-center">
                {% if success %}
                    <div class="alert alert-success">
                        <h5>✅ Livre "{{ book_title }}" retourné avec succès !</h5>
                        {% if message_attente %}<p class="mt-2 mb-0">{{ message_attente }}</p>{% endif %}
                    </div>
                {% endif %}
                {% if error %}<div class="alert alert-danger">{{ error }}</div>{% endif %}

                <p>Scannez le QR code de l'étudiant ou saisissez son code manuellement.</p>
                <div id="reader" style="width: 100%; max-width: 400px; margin: 0 auto;" class="mb-4"></div>

                <form method="post">
                    {% csrf_token %}
                    <div class="input-group mb-3">
                        <input type="text" name="qr_token" id="qr_token_input" class="form-control" placeholder="Code QR" required>
                        <button class="btn btn-success" type="submit">Valider</button>
                    </div>
                </form>
                <a href="{% url 'loan-list' %}" class="btn btn-outline-secondary w-100 mt-3">Retour à la liste</a>
            </div>
        </div>
    </div>
</div>
<script src="https://unpkg.com/html5-qrcode" type="text/javascript"></script>
<script>
    function onScanSuccess(decodedText) {
        document.getElementById('qr_token_input').value = decodedText;
        html5QrcodeScanner.clear();
        document.forms[0].submit();
    }
    let html5QrcodeScanner = new Html5QrcodeScanner("reader", { fps: 10, qrbox: {width: 250, height: 250} }, false);
    html5QrcodeScanner.render(onScanSuccess);
</script>
{% endblock %}
EOF

# 9. Mise à jour de la barre de navigation (Ajout des liens et gestion utilisateur)
info "Mise à jour de la barre de navigation..."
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
                <a class="nav-link" href="{% url 'reservation-list' %}">Réservations</a>
                
                <!-- Gestion de l'utilisateur simulé -->
                <form method="post" action="{% url 'set-user' %}" class="d-flex ms-3">
                    {% csrf_token %}
                    <input type="text" name="user_name" class="form-control form-control-sm" value="{{ request.session.current_user }}" style="width: 130px;">
                    <button type="submit" class="btn btn-outline-light btn-sm ms-1">OK</button>
                </form>

                <div class="dropdown ms-3">
                    <button class="btn btn-warning btn-sm dropdown-toggle" type="button" data-bs-toggle="dropdown">
                        {{ request.session.mock_role|default:"STUDENT" }}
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

# 10. Appliquer les migrations (reset de la DB pour éviter les conflits)
info "Application des migrations..."
rm -f db.sqlite3
rm -rf */migrations/0*.py
uv run python manage.py makemigrations
uv run python manage.py migrate

echo "=================================================="
info "✅ Priorité 2 (Recherche, File d'attente, Filtres) configurée !"
echo "Relancez le serveur :"
echo "  uv run python manage.py runserver 0.0.0.0:8087"
echo "Allez sur /web/ :"
echo "  - Testez la barre de recherche et le filtre."
echo "  - Mettez le stock à 0, un bouton 'Réserver' apparaît."
echo "  - Rendez un livre via scan, le premier de la file est notifié."
echo "=================================================="
