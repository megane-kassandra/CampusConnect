#!/usr/bin/env bash
set -e

info() { printf '\033[1;34m[loans-qr]\033[0m %s\n' "$*"; }

# 1. Installer les dépendances pour les QR codes
info "Installation de qrcode..."
uv add qrcode pillow

# 2. Mettre à jour le modèle Loan
info "Mise à jour du modèle Loan..."
cat > loans/models.py << 'EOF'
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
    due_date = models.DateField()
    return_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='EN_COURS')
    qr_token = models.CharField(max_length=100, unique=True, blank=True)
    validated_by = models.CharField(max_length=255, blank=True, null=True)

    def __str__(self):
        return f"{self.book.title} - {self.user_name}"
EOF

# 3. Mettre à jour le serializer DRF
info "Mise à jour du Serializer DRF..."
cat > loans/serializers.py << 'EOF'
from rest_framework import serializers
from .models import Loan

class LoanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Loan
        fields = '__all__'
EOF

# 4. Mettre à jour les vues API (DRF)
info "Mise à jour des vues API DRF..."
cat > loans/views.py << 'EOF'
from rest_framework import viewsets
from .models import Loan
from .serializers import LoanSerializer

class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.all().order_by('-loan_date')
    serializer_class = LoanSerializer
EOF

# 5. Mettre à jour les URLs API
cat > loans/urls.py << 'EOF'
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import LoanViewSet

router = DefaultRouter()
router.register(r'loans', LoanViewSet)

urlpatterns = [
    path('', include(router.urls)),
]
EOF

# 6. Mettre à jour les vues Web (HTML)
info "Mise à jour des vues Web (Frontend)..."
cat > webui/views.py << 'EOF'
import uuid
import qrcode
import io
import base64
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView, View
from django.urls import reverse_lazy
from django.utils import timezone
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

# Vue pour afficher le formulaire d'emprunt avec choix de date
class BorrowFormView(RoleMixin, View):
    def get(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        return render(request, 'webui/borrow_form.html', {'book': book})

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        if book.stock > 0:
            due_date = request.POST.get('due_date')
            user_name = request.POST.get('user_name', 'Étudiant')
            
            # Créer l'emprunt avec un token unique
            loan = Loan.objects.create(
                book=book, 
                user_name=user_name,
                due_date=due_date,
                qr_token=str(uuid.uuid4())[:12].upper()
            )
            book.stock -= 1
            book.save()
        return redirect('loan-list')

class LoanListView(RoleMixin, ListView):
    model = Loan
    template_name = 'webui/loan_list.html'
    context_object_name = 'loans'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role'] = self.request.session.get('mock_role', 'STUDENT')
        
        # Générer les QR codes en Base64 pour chaque prêt en cours
        for loan in context['loans']:
            if loan.status == 'EN_COURS':
                qr = qrcode.make(loan.qr_token)
                buffer = io.BytesIO()
                qr.save(buffer, format='PNG')
                loan.qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        return context

# Vue pour valider un retour en scannant un QR code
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
            # Valider le retour
            loan.status = 'RENDU'
            loan.return_date = timezone.now()
            loan.validated_by = request.session.get('mock_role')
            loan.save()
            
            # Remettre en stock
            loan.book.stock += 1
            loan.book.save()
            
            return render(request, 'webui/scan_return.html', {'success': True, 'book_title': loan.book.title})
        except Loan.DoesNotExist:
            return render(request, 'webui/scan_return.html', {'error': "QR Code invalide ou emprunt déjà rendu."})

class ApiFrontendView(TemplateView):
    template_name = 'webui/api_frontend.html'
EOF

# 7. Mettre à jour les URLs Web
cat > webui/urls.py << 'EOF'
from django.urls import path
from . import views

urlpatterns = [
    path('', views.BookListView.as_view(), name='book-list'),
    path('add/', views.BookCreateView.as_view(), name='book-add'),
    path('edit/<int:pk>/', views.BookUpdateView.as_view(), name='book-edit'),
    path('delete/<int:pk>/', views.BookDeleteView.as_view(), name='book-delete'),
    path('borrow/<int:pk>/', views.BorrowFormView.as_view(), name='book-borrow'),
    path('loans/', views.LoanListView.as_view(), name='loan-list'),
    path('scan-return/', views.ScanReturnView.as_view(), name='scan-return'),
    path('set-role/<str:role>/', views.set_role, name='set-role'),
    path('api-test/', views.ApiFrontendView.as_view(), name='api-test'),
]
EOF

# 8. Mettre à jour le formulaire d'emprunt
info "Création du formulaire d'emprunt..."
cat > webui/templates/webui/borrow_form.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card shadow">
            <div class="card-header bg-success text-white">
                <h4 class="mb-0">Emprunter : {{ book.title }}</h4>
            </div>
            <div class="card-body">
                <form method="post">
                    {% csrf_token %}
                    <div class="mb-3">
                        <label class="form-label">Votre nom</label>
                        <input type="text" name="user_name" class="form-control" required placeholder="Ex: Jean Dupont">
                    </div>
                    <div class="mb-3">
                        <label class="form-label">Date de retour prévue</label>
                        <input type="date" name="due_date" class="form-control" required>
                    </div>
                    <button type="submit" class="btn btn-success w-100">Confirmer l'emprunt</button>
                    <a href="{% url 'book-list' %}" class="btn btn-outline-secondary w-100 mt-2">Annuler</a>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}
EOF

# 9. Mettre à jour la liste des emprunts (avec QR Codes)
info "Mise à jour de la liste des emprunts (avec QR Codes)..."
cat > webui/templates/webui/loan_list.html << 'EOF'
{% extends 'webui/base.html' %}
{% block content %}
<div class="d-flex justify-content-between align-items-center mb-4">
    <h2>Liste des Emprunts</h2>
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
                        <p class="card-text text-muted mb-1">Emprunté par : <strong>{{ loan.user_name }}</strong></p>
                        <p class="card-text small mb-1">Date d'emprunt : {{ loan.loan_date|date:"d/m/Y" }}</p>
                        <p class="card-text small mb-1">Retour prévu : {{ loan.due_date|date:"d/m/Y" }}</p>
                        
                        {% if loan.status == 'EN_COURS' %}
                            <span class="badge bg-warning text-dark">En cours</span>
                        {% else %}
                            <span class="badge bg-success">Rendu le {{ loan.return_date|date:"d/m/Y" }}</span>
                            <span class="badge bg-info">Validé par : {{ loan.validated_by }}</span>
                        {% endif %}
                    </div>
                    
                    {% if loan.status == 'EN_COURS' %}
                    <div class="text-center">
                        <img src="data:image/png;base64,{{ loan.qr_base64 }}" alt="QR Code" style="width: 100px;">
                        <p class="small text-muted mt-1">Code: {{ loan.qr_token }}</p>
                    </div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>
    {% empty %}
    <div class="alert alert-info">Aucun emprunt enregistré.</div>
    {% endfor %}
</div>
{% endblock %}
EOF

# 10. Créer la page de scan (avec HTML5-QRCode pour la caméra)
info "Création de la page de scan..."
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
                    </div>
                {% endif %}
                {% if error %}
                    <div class="alert alert-danger">{{ error }}</div>
                {% endif %}

                <p>Scannez le QR code de l'étudiant ou saisissez son code manuellement.</p>

                <!-- Scanner Caméra -->
                <div id="reader" style="width: 100%; max-width: 400px; margin: 0 auto;" class="mb-4"></div>

                <!-- Formulaire Manuel -->
                <form method="post">
                    {% csrf_token %}
                    <div class="input-group mb-3">
                        <input type="text" name="qr_token" id="qr_token_input" class="form-control" placeholder="Ex: A1B2C3D4E5F6" required>
                        <button class="btn btn-success" type="submit">Valider</button>
                    </div>
                </form>
                
                <a href="{% url 'loan-list' %}" class="btn btn-outline-secondary w-100 mt-3">Retour à la liste</a>
            </div>
        </div>
    </div>
</div>

<!-- Script pour scanner avec la caméra -->
<script src="https://unpkg.com/html5-qrcode" type="text/javascript"></script>
<script>
    function onScanSuccess(decodedText, decodedResult) {
        // Remplir le champ et soumettre le formulaire automatiquement
        document.getElementById('qr_token_input').value = decodedText;
        html5QrcodeScanner.clear(); // Arrêter le scanner
        document.forms[0].submit(); // Soumettre
    }

    let html5QrcodeScanner = new Html5QrcodeScanner(
        "reader", { fps: 10, qrbox: {width: 250, height: 250} }, /* verbose= */ false);
    html5QrcodeScanner.render(onScanSuccess);
</script>
{% endblock %}
EOF

# 11. Appliquer les migrations
info "Application des migrations..."
uv run python manage.py makemigrations
uv run python manage.py migrate

echo "=================================================="
info "✅ Système d'emprunt et de retour par QR Code configuré !"
echo "Relancez le serveur :"
echo "  uv run python manage.py runserver 0.0.0.0:8087"
echo "Allez sur /web/ pour tester :"
echo "  1. Emprunter un livre (choisir une date)."
echo "  2. Voir le QR code généré dans Mes Emprunts."
echo "  3. Mode ADMIN -> Scanner un retour."
echo "=================================================="
