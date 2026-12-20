from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.devices.authentication import DeviceKeyAuthentication
from apps.devices.models import Device
from .serializers import OccupancyPacketSerializer, OccupancyResponseSerializer
from .services.ingestion import ingest_occupancy


class IsRaspberryPi(BasePermission):
    def has_permission(self, request, view):
        return (isinstance(request.auth, Device) and request.auth.active
                and request.auth.device_type == Device.DeviceType.RASPBERRY_PI)


@method_decorator(never_cache, name='dispatch')
class OccupancyIngestionView(APIView):
    authentication_classes = [DeviceKeyAuthentication]
    permission_classes = [IsRaspberryPi]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]
    http_method_names = ['post', 'options']

    def initialize_request(self, request, *args, **kwargs):
        self.received_at = timezone.now()
        return super().initialize_request(request, *args, **kwargs)

    @extend_schema(operation_id='ingest_occupancy', tags=['Hardware occupancy'],
        request=OccupancyPacketSerializer, responses={201: OccupancyResponseSerializer, 200: OccupancyResponseSerializer},
        description='Raspberry Pi device-key-only inference metadata. No passenger images or video accepted. Computer vision: Training and Testing. Raspberry Pi: Integration in Progress.')
    def post(self, request):
        serializer = OccupancyPacketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = ingest_occupancy(request.auth, serializer.validated_data, received_at=self.received_at)
        return Response(OccupancyResponseSerializer(result).data, status=200 if result['duplicate'] else 201)
