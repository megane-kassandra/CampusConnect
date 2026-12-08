from rest_framework import viewsets
from .models import Reservation
from .serializers import ReservationSerializer

class ReservationViewSet(viewsets.ModelViewSet):
    queryset = Reservation.objects.filter(status='EN_ATTENTE').order_by('created_at')
    serializer_class = ReservationSerializer
