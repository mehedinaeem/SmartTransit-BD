from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import Capability, HasCapability

from .serializers import BookingConflictSerializer, BookingRequestSerializer, BookingResponseSerializer
from .services import create_booking


@method_decorator(never_cache, name='dispatch')
class BookingCreateView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasCapability]
    required_capability = Capability.BOOK_SEATS
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]
    http_method_names = ['post', 'options']

    @extend_schema(
        operation_id='create_booking', tags=['Passenger bookings'],
        description='Create one PENDING reservation with a prototype payment choice. No payment is initiated or marked successful. Requires a session and CSRF token. Seat availability is checked under database row locks.',
        request=BookingRequestSerializer,
        responses={201: BookingResponseSerializer, 409: BookingConflictSerializer},
    )
    def post(self, request):
        serializer = BookingRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = create_booking(passenger=request.user, **serializer.validated_data)
        return Response(BookingResponseSerializer(booking).data, status=201)
