from datetime import timezone as dt_timezone
from decimal import Decimal

from rest_framework import serializers

from apps.vehicles.api.serializers import ExplicitTimestampField
from .states import PhysicalState


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) - set(self.fields):
            raise serializers.ValidationError({'non_field_errors': ['Unexpected fields are not accepted; send inference metadata only.']})
        return super().to_internal_value(data)


class SeatInferenceSerializer(StrictSerializer):
    seat_id = serializers.CharField(max_length=8, help_text='Configured seat code, for example A1.')
    physical_state = serializers.ChoiceField(choices=PhysicalState.choices)
    confidence = serializers.DecimalField(max_digits=6, decimal_places=5, min_value=Decimal('0'), max_value=Decimal('1'))


class OccupancyPacketSerializer(StrictSerializer):
    vehicle_id = serializers.CharField(max_length=32, help_text='Vehicle code, not UUID.')
    timestamp = ExplicitTimestampField(default_timezone=dt_timezone.utc)
    model_version = serializers.CharField(max_length=100)
    seats = SeatInferenceSerializer(many=True, allow_empty=False, max_length=200)

    def validate_seats(self, seats):
        codes = [seat['seat_id'].casefold() for seat in seats]
        if len(codes) != len(set(codes)):
            raise serializers.ValidationError('Seat codes must not repeat within a packet.')
        return seats


class OccupancyResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    vehicle_id = serializers.CharField()
    events_created = serializers.IntegerField()
    duplicate = serializers.BooleanField()
    received_at = serializers.DateTimeField()
