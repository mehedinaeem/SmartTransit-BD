from rest_framework import serializers

from .models import Booking


class BookingRequestSerializer(serializers.Serializer):
    trip_id = serializers.IntegerField(min_value=1)
    seat_id = serializers.IntegerField(min_value=1)
    passenger_name = serializers.CharField(max_length=150)
    phone = serializers.RegexField(r'^\+?[0-9][0-9 ()-]{5,30}[0-9]$', max_length=32)
    payment_method = serializers.ChoiceField(choices=Booking.PaymentMethod.choices)
    email = serializers.EmailField(required=False, allow_blank=True, default='')


class BookingResponseSerializer(serializers.ModelSerializer):
    trip_id = serializers.IntegerField()
    seat_id = serializers.IntegerField()

    class Meta:
        model = Booking
        fields = ['id', 'reference', 'trip_id', 'seat_id', 'passenger_name', 'phone', 'email',
                  'payment_method', 'status', 'fare', 'created_at']
        read_only_fields = fields


class BookingConflictSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
