from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication

from apps.accounts.permissions import Capability, HasCapability
from apps.vehicles.nearby import find_nearby_vehicles
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.devices.authentication import DeviceKeyAuthentication, IsGPSDevice
from apps.vehicles.ingestion import ingest_vehicle_location

from .serializers import (
    GPSIngestionErrorSerializer, GPSIngestionResponseSerializer, VehicleLocationPacketSerializer,
    NearbyVehicleQuerySerializer, NearbyVehicleResponseSerializer,
)


@method_decorator(never_cache, name="dispatch")
class VehicleLocationIngestionView(APIView):
    authentication_classes = [DeviceKeyAuthentication]
    permission_classes = [IsGPSDevice]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]
    http_method_names = ["post", "options"]

    def initialize_request(self, request, *args, **kwargs):
        self.received_at = timezone.now()
        return super().initialize_request(request, *args, **kwargs)

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        code = "invalid_packet" if isinstance(exc, serializers.ValidationError) else getattr(exc, "default_code", "request_failed")
        response.data = {"success": False, "error": {"code": code, "details": response.data}}
        return response

    @extend_schema(
        operation_id="ingest_vehicle_location", tags=["Hardware GPS"],
        description="Device-key-only GNSS ingestion. New samples return 201 and publish a vehicle.location event after commit. Identical retries return 200 without adding history or another event. Changed data for the same device/timestamp returns 409.",
        request=VehicleLocationPacketSerializer,
        responses={
            201: GPSIngestionResponseSerializer, 200: GPSIngestionResponseSerializer,
            400: GPSIngestionErrorSerializer, 401: GPSIngestionErrorSerializer,
            403: GPSIngestionErrorSerializer, 404: GPSIngestionErrorSerializer,
            409: GPSIngestionErrorSerializer,
            415: GPSIngestionErrorSerializer,
        },
    )
    def post(self, request):
        serializer = VehicleLocationPacketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = ingest_vehicle_location(request.auth, serializer.validated_data, received_at=self.received_at)
        body = GPSIngestionResponseSerializer({
            "success": True, "vehicle_id": result.vehicle.vehicle_code,
            "received_at": self.received_at, "duplicate": result.duplicate,
            "location": result.location,
        }).data
        return Response(body, status=status.HTTP_200_OK if result.duplicate else status.HTTP_201_CREATED)


@method_decorator(never_cache, name="dispatch")
class NearbyVehiclesView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasCapability]
    required_capability = Capability.VIEW_PUBLIC_TRANSPORT
    renderer_classes = [JSONRenderer]
    http_method_names = ['get', 'head', 'options']

    @extend_schema(
        operation_id='nearby_vehicles', tags=['Passenger vehicles'],
        description='PostGIS radius search over fresh latest vehicle positions. Requires a browser session. Distances are straight-line kilometers; seat occupancy is currently unavailable (null). At most 100 results, nearest first.',
        parameters=[NearbyVehicleQuerySerializer],
        responses={200: NearbyVehicleResponseSerializer},
    )
    def get(self, request):
        query = NearbyVehicleQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return Response(NearbyVehicleResponseSerializer(find_nearby_vehicles(**query.validated_data)).data)
