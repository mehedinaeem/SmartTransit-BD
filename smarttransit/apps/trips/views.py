"""Session-authenticated, read-only passenger trip APIs."""
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework.authentication import SessionAuthentication
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import Capability, HasCapability
from apps.vehicles.models import Vehicle

from .models import Trip
from .serializers import TripSeatStateSerializer
from .services import get_trip_seat_states


@method_decorator(never_cache, name='dispatch')
class TripSeatsView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasCapability]
    required_capability = Capability.VIEW_PUBLIC_TRANSPORT
    renderer_classes = [JSONRenderer]
    http_method_names = ['get', 'head', 'options']

    @extend_schema(
        operation_id='trip_seat_states', tags=['Passenger trips'],
        description='Ordered seat layout and state. Physical state is UNKNOWN; blocked seats take precedence over active reservations. Fare is per seat in BDT, or null when unconfigured. Availability is a snapshot, not a reservation guarantee.',
        responses={200: TripSeatStateSerializer(many=True)},
    )
    def get(self, request, trip_id):
        trip = get_object_or_404(
            Trip.objects.filter(vehicle__active=True, route__active=True).exclude(
                vehicle__status=Vehicle.Status.RETIRED,
            ), pk=trip_id,
        )
        return Response(TripSeatStateSerializer(get_trip_seat_states(trip), many=True).data)
