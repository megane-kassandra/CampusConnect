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
