"""The hardware packet contract and numeric/UTC acknowledgement format."""
import math
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from apps.vehicles.models import VehicleLocation


class FiniteCoordinateField(serializers.FloatField):
    def to_internal_value(self, data):
        if isinstance(data, bool):
            self.fail("invalid")
        value = super().to_internal_value(data)
        if not math.isfinite(value):
            self.fail("invalid")
        return value


class ExplicitTimestampField(serializers.DateTimeField):
    default_error_messages = {"offset_required": "Use an ISO 8601 timestamp with Z or an explicit UTC offset."}

    def to_internal_value(self, data):
        try:
            value = data if isinstance(data, datetime) else parse_datetime(data) if isinstance(data, str) and len(data) <= 64 else None
        except ValueError:
            value = None
        if value is None or timezone.is_naive(value):
            self.fail("offset_required")
        return super().to_internal_value(value)


class HardwareFixField(serializers.BooleanField):
    def to_internal_value(self, data):
        if not isinstance(data, bool):
            self.fail("invalid")
        return data


class VehicleLocationPacketSerializer(serializers.Serializer):
    vehicle_id = serializers.CharField(max_length=32, help_text="Vehicle code, for example BUS-06; not the vehicle UUID.")
    latitude = FiniteCoordinateField(min_value=-90, max_value=90)
    longitude = FiniteCoordinateField(min_value=-180, max_value=180)
    speed = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("9999.99"))
    heading = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("359.99"))
    satellites = serializers.IntegerField(min_value=0, max_value=32767, required=False, allow_null=True, default=None)
    hdop = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("9999.99"), required=False, allow_null=True, default=None)
    gps_fix = HardwareFixField()
    timestamp = ExplicitTimestampField(default_timezone=dt_timezone.utc)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            unexpected = set(data) - set(self.fields)
            if unexpected:
                raise serializers.ValidationError({"non_field_errors": ["Unexpected fields: " + ", ".join(sorted(unexpected))]})
        return super().to_internal_value(data)

    def validate_gps_fix(self, value):
        if not value:
            raise serializers.ValidationError("A valid GNSS fix is required.", code="no_gps_fix")
        return value


class VehicleLocationResponseSerializer(serializers.ModelSerializer):
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    speed_kmh = serializers.DecimalField(max_digits=6, decimal_places=2, coerce_to_string=False)
    heading = serializers.DecimalField(max_digits=5, decimal_places=2, coerce_to_string=False)
    hdop = serializers.DecimalField(max_digits=6, decimal_places=2, coerce_to_string=False, allow_null=True)
    gps_timestamp = serializers.DateTimeField(default_timezone=dt_timezone.utc)
    received_at = serializers.DateTimeField(default_timezone=dt_timezone.utc)

    class Meta:
        model = VehicleLocation
        fields = ("id", "latitude", "longitude", "speed_kmh", "heading", "satellites", "hdop", "gps_fix", "gps_timestamp", "received_at")
        read_only_fields = fields

    def get_latitude(self, obj) -> float:
        return obj.location.y

    def get_longitude(self, obj) -> float:
        return obj.location.x


class GPSIngestionResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    vehicle_id = serializers.CharField()
    received_at = serializers.DateTimeField(default_timezone=dt_timezone.utc)
    duplicate = serializers.BooleanField()
    location = VehicleLocationResponseSerializer()


class GPSIngestionErrorSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    error = serializers.DictField()
