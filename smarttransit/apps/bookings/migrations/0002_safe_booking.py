import django.core.validators
from django.db import migrations, models

import apps.bookings.models


def upgrade_bookings(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    alias = schema_editor.connection.alias
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    for booking in Booking.objects.using(alias).select_related('passenger', 'trip').iterator():
        value, suffix = booking.pk, ''
        while value:
            value, remainder = divmod(value, 36)
            suffix = alphabet[remainder] + suffix
        if len(suffix) > 5:
            raise RuntimeError('Legacy booking ID exceeds the five-character reference namespace.')
        booking.reference = f'STB-{booking.created_at.year}-{suffix.zfill(5)}'
        booking.passenger_name = booking.passenger.name
        booking.phone = booking.passenger.phone
        booking.fare = booking.trip.fare
        if booking.status == 'ACTIVE':
            booking.status = 'CONFIRMED'
        booking.save(using=alias, update_fields=['reference', 'passenger_name', 'phone', 'fare', 'status'])


def downgrade_bookings(apps, schema_editor):
    apps.get_model('bookings', 'Booking').objects.using(schema_editor.connection.alias).filter(
        status__in=['PENDING', 'CONFIRMED'],
    ).update(status='ACTIVE')


class Migration(migrations.Migration):
    dependencies = [
        ('bookings', '0001_initial'),
        ('trips', '0003_trip_fare_trip_trip_fare_nonnegative'),
    ]
    operations = [
        migrations.RemoveConstraint(model_name='booking', name='booking_active_trip_seat_unique'),
        migrations.RemoveConstraint(model_name='booking', name='booking_status_valid'),
        migrations.AddField(model_name='booking', name='reference',
                            field=models.CharField(max_length=14, null=True, unique=True, editable=False)),
        migrations.AddField(model_name='booking', name='passenger_name', field=models.CharField(max_length=150, default='')),
        migrations.AddField(model_name='booking', name='phone', field=models.CharField(max_length=32, default='')),
        migrations.AddField(model_name='booking', name='payment_method',
                            field=models.CharField(max_length=8, null=True, blank=True,
                                choices=[('BKASH', 'bKash'), ('NAGAD', 'Nagad'), ('CARD', 'Card'), ('CASH', 'Cash')])),
        migrations.AddField(model_name='booking', name='fare', field=models.DecimalField(
            max_digits=8, decimal_places=2, null=True, blank=True, validators=[django.core.validators.MinValueValidator(0)])),
        migrations.RunPython(upgrade_bookings, downgrade_bookings),
        migrations.AlterField(model_name='booking', name='reference', field=models.CharField(
            max_length=14, unique=True, editable=False, default=apps.bookings.models.generate_booking_reference)),
        migrations.AlterField(model_name='booking', name='status', field=models.CharField(max_length=16, default='PENDING',
            choices=[('PENDING', 'Pending'), ('CONFIRMED', 'Confirmed'), ('CANCELLED', 'Cancelled'), ('COMPLETED', 'Completed')])),
        migrations.AddConstraint(model_name='booking', constraint=models.UniqueConstraint(
            fields=['trip', 'seat'], condition=models.Q(status__in=['PENDING', 'CONFIRMED']), name='booking_active_trip_seat_unique')),
        migrations.AddConstraint(model_name='booking', constraint=models.CheckConstraint(
            condition=models.Q(status__in=['PENDING', 'CONFIRMED', 'CANCELLED', 'COMPLETED']), name='booking_status_valid')),
        migrations.AddConstraint(model_name='booking', constraint=models.CheckConstraint(
            condition=models.Q(payment_method__isnull=True) | models.Q(payment_method__in=['BKASH', 'NAGAD', 'CARD', 'CASH']),
            name='booking_payment_method_valid')),
        migrations.AddConstraint(model_name='booking', constraint=models.CheckConstraint(
            condition=models.Q(fare__isnull=True) | models.Q(fare__gte=0), name='booking_fare_nonnegative')),
    ]
