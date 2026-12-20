"""Owner-scoped digital tickets and server-generated QR images."""
from io import BytesIO

import qrcode
from qrcode.image.svg import SvgPathImage

from apps.bookings.models import Booking


def passenger_tickets(user):
    return Booking.objects.filter(passenger=user).select_related(
        'trip__vehicle', 'trip__route', 'seat',
    ).order_by('-created_at', '-pk')


def ticket_qr_svg(reference):
    # References identify records; they are not bearer credentials or proof of payment.
    image = qrcode.make(f'SmartTransit BD\nBooking: {reference}', image_factory=SvgPathImage, box_size=6, border=4)
    output = BytesIO()
    image.save(output)
    return output.getvalue()
