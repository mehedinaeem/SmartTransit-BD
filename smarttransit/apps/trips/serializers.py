from rest_framework import serializers

from apps.occupancy.states import BookingState, PhysicalState, SeatState


class TripSeatStateSerializer(serializers.Serializer):
    seat_id = serializers.IntegerField()
    seat_code = serializers.CharField()
    row = serializers.IntegerField()
    column = serializers.IntegerField()
    physical_state = serializers.ChoiceField(choices=PhysicalState.choices)
    booking_state = serializers.ChoiceField(choices=BookingState.choices)
    final_state = serializers.ChoiceField(choices=SeatState.choices)
    fare = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)
