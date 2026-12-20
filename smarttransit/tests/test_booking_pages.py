"""Server-rendered checkout, owner-only digital tickets and server-side QR."""
from decimal import Decimal
from xml.etree import ElementTree

from django.test import Client, RequestFactory, TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.tickets.views import ticket_detail, tickets_page
from tests.test_bookings import BookingFixtures


class BookingPageTests(BookingFixtures, TestCase):
    def setUp(self):
        self.make_fixtures()
        self.client.force_login(self.passenger)
        self.checkout_url = reverse('dashboard:passenger-booking')

    def start(self):
        response = self.client.get(self.checkout_url, {'trip_id': self.trip.pk, 'seat_id': self.seat.pk})
        self.assertEqual(response.status_code, 302)
        self.flow_url = response.url
        self.flow = response.url.split('flow=')[1]
        return self.client.get(self.flow_url)

    def step(self, stage, **fields):
        return self.client.post(self.checkout_url, {'flow': self.flow, 'stage': stage, **fields})

    def review(self, email='ayesha@example.com'):
        self.start()
        self.assertEqual(self.step('passenger', passenger_name='Ayesha', phone='01712345678', email=email).status_code, 302)
        self.assertEqual(self.step('payment', payment_method='BKASH').status_code, 302)
        return self.client.get(self.flow_url)

    def test_complete_flow_and_digital_ticket_with_optional_email(self):
        response = self.review()
        self.assertContains(response, 'Confirm your booking')
        self.assertContains(response, 'Prototype payment')
        self.assertFalse(Booking.objects.exists())
        response = self.step('review', trip_id=99999, seat_id=99999, fare='0.01', status='CONFIRMED')
        self.assertEqual(response.status_code, 302)
        booking = Booking.objects.get()
        self.assertEqual(booking.seat, self.seat)
        self.assertEqual(booking.passenger, self.passenger)
        self.assertEqual(booking.fare, Decimal('65.50'))
        self.assertEqual(booking.email, 'ayesha@example.com')
        self.assertEqual(booking.status, 'PENDING')
        confirmation = self.client.get(response.url)
        self.assertContains(confirmation, 'Booking received')
        self.assertContains(confirmation, booking.reference)
        self.assertContains(confirmation, 'Pending')
        ticket_url = reverse('dashboard:passenger-ticket', args=[booking.reference])
        ticket = self.client.get(ticket_url)
        for value in ['SmartTransit BD', 'Booking Reference', 'Bus', 'Route', 'Passenger', 'Seat',
                      'Departure', 'Fare', 'Booking Status', 'QR Code', booking.reference, 'Ayesha',
                      'A1', '65.50', 'Prototype', '/qr/']:
            self.assertContains(ticket, value)
        self.assertIn('no-store', ticket['Cache-Control'])
        self.assertContains(self.client.get(reverse('dashboard:passenger-tickets')), booking.reference)
        # Ordinary browser refresh/back resubmission reuses the completed draft.
        self.assertEqual(self.step('review').status_code, 200)
        self.assertEqual(Booking.objects.count(), 1)

    def test_required_information_optional_email_and_payment_validation(self):
        self.start()
        self.assertEqual(self.step('passenger', passenger_name='', phone='bad', email='bad').status_code, 400)
        self.assertEqual(self.step('passenger', passenger_name='Ayesha', phone='01712345678').status_code, 302)
        self.assertEqual(self.step('payment', payment_method='PAYPAL').status_code, 400)
        self.assertEqual(self.step('payment', payment_method='CASH').status_code, 302)
        self.assertEqual(self.step('review').status_code, 302)
        self.assertEqual(Booking.objects.get().email, '')

    def test_stages_cannot_be_skipped_or_changed_by_post(self):
        self.start()
        self.assertEqual(self.step('review').status_code, 400)
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(self.client.post(self.checkout_url, {'flow': 'missing', 'stage': 'review'}).status_code, 400)
        self.assertEqual(self.client.post(self.checkout_url).status_code, 400)

    def test_back_navigation_preserves_contact_and_payment_choice(self):
        self.review()
        self.assertEqual(self.step('review', action='back').status_code, 302)
        response = self.client.get(self.flow_url)
        self.assertContains(response, 'Payment Method')
        self.assertEqual(self.step('payment', action='back').status_code, 302)
        self.assertContains(self.client.get(self.flow_url), 'ayesha@example.com')

    def test_seat_conflict_at_final_submission_is_not_silent(self):
        self.review()
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger)
        response = self.step('review')
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, 'This seat is no longer available.', status_code=409)
        self.assertEqual(Booking.objects.count(), 1)

    def test_fare_change_requires_new_review(self):
        self.review()
        self.trip.fare = Decimal('80.00')
        self.trip.save()
        response = self.step('review')
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, 'The fare has changed', status_code=409)
        self.assertContains(response, '80.00', status_code=409)
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(self.step('review').status_code, 302)
        self.assertEqual(Booking.objects.get().fare, Decimal('80.00'))

    def test_empty_start_and_unavailable_selection(self):
        self.assertContains(self.client.get(self.checkout_url), 'Browse routes')
        self.assertEqual(self.client.get(self.checkout_url, {'trip_id': 'bad', 'seat_id': 1}).status_code, 400)
        self.seat.blocked = True
        self.seat.save()
        response = self.client.get(self.checkout_url, {'trip_id': self.trip.pk, 'seat_id': self.seat.pk})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Booking.objects.exists())

    def test_login_csrf_owner_scope_and_escaping(self):
        self.start()
        self.client.logout()
        self.assertEqual(self.client.get(self.checkout_url).status_code, 302)
        self.client.force_login(self.passenger)
        self.assertEqual(self.client.get(self.flow_url).status_code, 400)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.passenger)
        self.assertEqual(protected.post(self.checkout_url, {'stage': 'review'}).status_code, 403)
        self.review(email='')
        self.step('review', action='back')
        self.step('payment', action='back')
        self.step('passenger', passenger_name='<img src=x onerror=alert(1)>', phone='01712345678')
        self.step('payment', payment_method='CARD')
        response = self.client.get(self.flow_url)
        self.assertNotContains(response, '<img')
        self.assertContains(response, '&lt;img')


class DigitalTicketTests(BookingFixtures, TestCase):
    def setUp(self):
        self.make_fixtures()
        self.booking = Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger,
            passenger_name='Ayesha', phone='01712345678', fare='65.50', payment_method='CASH')
        self.detail_url = reverse('dashboard:passenger-ticket', args=[self.booking.reference])
        self.qr_url = reverse('dashboard:passenger-ticket-qr', args=[self.booking.reference])
        self.list_url = reverse('dashboard:passenger-tickets')
        self.client.force_login(self.passenger)

    def test_qr_is_server_generated_svg_and_private(self):
        response = self.client.get(self.qr_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/svg+xml')
        root = ElementTree.fromstring(response.content)
        self.assertTrue(root.tag.endswith('svg'))
        self.assertTrue(any(node.tag.endswith('path') for node in root.iter()))
        self.assertNotIn(b'<script', response.content)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.client.post(self.qr_url).status_code, 405)

    def test_ticket_and_qr_are_owner_only_even_for_admin(self):
        for role in [User.Role.PASSENGER, User.Role.ADMIN]:
            other = User.objects.create_user(email=f'{role}@ticket.test', name='Other', password='testpass', role=role)
            self.client.force_login(other)
            for url in [self.detail_url, self.qr_url]:
                self.assertEqual(self.client.get(url).status_code, 404)
            self.assertNotContains(self.client.get(self.list_url), self.booking.reference)
        self.client.logout()
        for url in [self.detail_url, self.qr_url, self.list_url]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_related_objects_do_not_cause_n_plus_one(self):
        for _ in range(22):
            Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status='CANCELLED')
        request = RequestFactory().get(self.list_url)
        request.user = self.passenger
        with self.assertNumQueries(2):
            response = tickets_page(request)
        self.assertIn(b'Page 1 of 2', response.content)
        request = RequestFactory().get(self.detail_url)
        request.user = self.passenger
        with self.assertNumQueries(1):
            response = ticket_detail(request, self.booking.reference)
        self.assertEqual(response.status_code, 200)

    def test_cancelled_and_completed_statuses_not_presented_as_active(self):
        for status in ['CANCELLED', 'COMPLETED', 'CONFIRMED']:
            self.booking.status = status
            self.booking.save()
            self.assertContains(self.client.get(self.detail_url), status.title())
        self.assertEqual(self.client.get(reverse('dashboard:passenger-ticket', args=['STB-2026-NOREF'])).status_code, 404)

    def test_ticket_navigation_links_and_active_state(self):
        response = self.client.get(self.list_url)
        tickets = next(item for item in response.context['passenger_navigation'] if item['label'] == 'Tickets')
        self.assertEqual(tickets['url'], self.list_url)
        self.assertTrue(tickets['active'])
