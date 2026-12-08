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
