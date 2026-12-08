import pytest
from catalog.models import Book
from loans.models import Loan
from reservations.models import Reservation

@pytest.mark.django_db
class TestLibraryAPI:
    
    @pytest.fixture
    def book(self):
        return Book.objects.create(
            title="Test Book", author="Test Author", isbn="1234567890123",
            stock=2, category="SCIENCE", description="A test book"
        )

    def test_list_books(self, client, book):
        response = client.get('/api/library/books/')
        assert response.status_code == 200
        
        data = response.json()
        # Notre pagination renvoie {"data": [...], "meta": {...}}
        books = data.get('data', data) if isinstance(data, dict) else data
        
        assert len(books) == 1
        assert books[0]['title'] == "Test Book"

    def test_create_book(self, client):
        response = client.post('/api/library/books/', {
            "title": "New Book", "author": "New Author", "isbn": "9999999999999",
            "stock": 1, "category": "ROMAN"
        }, content_type="application/json")
        
        assert response.status_code == 201
        assert Book.objects.count() == 1

@pytest.mark.django_db
class TestLoansAndReservations:

    @pytest.fixture
    def book(self):
        return Book.objects.create(
            title="Loan Book", author="Author", isbn="0000000000000", stock=0
        )

    def test_reserve_out_of_stock_book(self, client, book):
        session = client.session
        session['mock_role'] = 'STUDENT'
        session['current_user'] = 'Jean Test'
        session.save()

        response = client.post(f'/web/reserve/{book.id}/', {'user_name': 'Jean Test'})
        assert response.status_code == 302 
        assert Reservation.objects.filter(book=book).count() == 1

    def test_loan_creation_api(self, client, book):
        book.stock = 1
        book.save()
        
        response = client.post('/api/library/loans/', {
            "book": book.id,
            "user_name": "Jean Test",
            "due_date": "2026-12-31"
        }, content_type="application/json")
        
        assert response.status_code == 201
        assert Loan.objects.count() == 1
