"""Chrome template smoke test for seat -> contact -> payment -> ticket.

Uses fixture HTTP responses; test_booking_pages covers the real database flow.
Requires only the project's Python and Google Chrome, with no Node.js.
"""
import os
from pathlib import Path
import sys
import threading
from decimal import Decimal
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

project = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project))
os.chdir(project)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django
django.setup()
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.utils import timezone
from apps.accounts.models import User
from apps.bookings.forms import PassengerInformationForm, PrototypePaymentForm
from apps.bookings.models import Booking
from apps.occupancy.presentation import build_seat_layout
from apps.routes.models import Route
from apps.tickets.services import ticket_qr_svg
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle

trip = Trip(pk=1, vehicle=Vehicle(vehicle_code='BUS-06'),
            route=Route(origin='JKKNIU', destination='Mymensingh'), departure_time=timezone.now())
seat = Seat(pk=1, vehicle=trip.vehicle, seat_code='A1', row=1, column=1)
booking = Booking(reference='STB-2026-ABCDE', passenger_name='Ayesha', trip=trip, seat=seat,
                  fare=Decimal('65.50'), payment_method='NAGAD', status='PENDING')
request = RequestFactory().get('/app/trip/1/seats/')
request.user = User(pk=1, name='Passenger', email='browser@example.com')
flow = {'stage': 'passenger', 'data': {}, 'fare': '65.50'}
failures = []

script = r'''
<script>
window.addEventListener('load', () => {
  const assert = (value, message) => { if (!value) throw new Error(message); };
  try {
    assert(document.documentElement.scrollWidth <= innerWidth, 'Horizontal page overflow');
    const stage = document.body.dataset.smokeStage;
    if (stage === 'seats') {
      document.querySelector('button[data-seat-code="A1"]').click();
      assert(document.querySelector('[data-selected-fare]').textContent === '৳ 65.50', 'Fare missing');
      document.querySelector('[data-continue-booking]').click();
    } else if (stage === 'passenger') {
      document.querySelector('#id_passenger_name').value = 'Ayesha';
      document.querySelector('#id_phone').value = '01712345678';
      document.querySelector('#id_email').value = 'ayesha@example.com';
      document.querySelector('form[action="/app/booking/"]').requestSubmit();
    } else if (stage === 'payment') {
      assert(document.querySelector('.prototype-banner').textContent.includes('no real gateway'), 'Prototype marking missing');
      assert(document.querySelectorAll('input[name="payment_method"]').length === 4, 'Payment choices missing');
      document.querySelector('input[value="NAGAD"]').click();
      document.querySelector('form[action="/app/booking/"]').requestSubmit();
    } else if (stage === 'review') {
      assert(document.body.textContent.includes('Ayesha') && document.body.textContent.includes('65.50'), 'Review summary incomplete');
      document.querySelector('form[action="/app/booking/"]').requestSubmit();
    } else if (stage === 'complete') {
      assert(document.body.textContent.includes('Pending'), 'Incorrect confirmation status');
      document.querySelector('a[href="/app/tickets/STB-2026-ABCDE/"]').click();
    } else if (stage === 'ticket') {
      const image = document.querySelector('.ticket-qr img');
      assert(image.complete && image.naturalWidth > 0, 'Server QR did not load');
      for (const label of ['SmartTransit BD', 'Booking Reference', 'Bus', 'Route', 'Passenger', 'Seat', 'Departure', 'Fare', 'Booking Status', 'QR Code']) {
        assert(document.querySelector('.digital-ticket').textContent.includes(label), 'Ticket missing ' + label);
      }
      document.body.dataset.testResult = 'PASS';
    }
  } catch (error) { document.body.dataset.testResult = 'FAIL: ' + error.message; }
});
</script>
'''


def render(template, context, stage):
    html = render_to_string(template, context, request=request)
    html = html.replace('<body ', f'<body data-smoke-stage="{stage}" ', 1)
    return html.replace('</body>', script + '</body>').encode()


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_html(self, body):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/app/trip/1/seats/':
            rows = build_seat_layout([dict(seat_id=1, seat_code='A1', row=1, column=1, final_state='AVAILABLE', fare=Decimal('65.50'))])
            return self.send_html(render('passenger/trip_seats.html', {'trip': trip, 'seat_rows': rows, 'selection_enabled': True}, 'seats'))
        if path == '/app/booking/':
            stage = flow['stage']
            if stage == 'complete':
                return self.send_html(render('passenger/booking_confirmation.html', {'booking': booking}, stage))
            form = PassengerInformationForm() if stage == 'passenger' else PrototypePaymentForm() if stage == 'payment' else None
            return self.send_html(render('passenger/booking.html', {'trip': trip, 'seat': seat, 'draft': flow,
                'flow_id': 'fixture-flow', 'stage': stage, 'form': form, 'fare': flow['fare']}, stage))
        if path == '/app/tickets/STB-2026-ABCDE/':
            return self.send_html(render('passenger/ticket.html', {'booking': booking}, 'ticket'))
        if path == '/app/tickets/STB-2026-ABCDE/qr/':
            self.send_response(200)
            self.send_header('Content-Type', 'image/svg+xml')
            self.end_headers()
            self.wfile.write(ticket_qr_svg(booking.reference))
            return
        super().do_GET()

    def do_POST(self):
        data = {key: value[0] for key, value in parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode()).items()}
        stage = flow['stage']
        if data.get('stage') != stage:
            failures.append('Wrong checkout stage posted')
        if stage in ['passenger', 'payment']:
            form = PassengerInformationForm(data) if stage == 'passenger' else PrototypePaymentForm(data)
            if not form.is_valid():
                failures.append(str(form.errors))
            else:
                flow['data'].update(form.cleaned_data)
        flow['stage'] = {'passenger': 'payment', 'payment': 'review', 'review': 'complete'}[stage]
        self.send_response(303)
        self.send_header('Location', '/app/booking/?flow=fixture-flow')
        self.end_headers()


from chrome_pipe import ChromePipe
import time
import base64

server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    for width, height in [(390, 844), (1440, 1000)]:
        flow.update(stage='passenger', data={})
        with ChromePipe() as browser:
            target = browser.command('Target.createTarget', {'url': 'about:blank'})['targetId']
            session = browser.command('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
            browser.command('Emulation.setDeviceMetricsOverride', {
                'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 500,
            }, session)
            browser.command('Page.enable', session=session)
            browser.command('Page.navigate', {'url': f'http://127.0.0.1:{server.server_port}/app/trip/1/seats/'}, session)
            deadline = time.monotonic() + 20
            status = None
            while time.monotonic() < deadline:
                try:
                    result = browser.command('Runtime.evaluate', {
                        'expression': 'document.body?.dataset.testResult', 'returnByValue': True,
                    }, session)
                    status = result.get('result', {}).get('value')
                    if status:
                        break
                except RuntimeError:
                    pass  # A form navigation may destroy the previous JavaScript context.
                time.sleep(.1)
            if status != 'PASS' or failures:
                page = browser.command('Runtime.evaluate', {'expression': 'location.href'}, session)
                raise AssertionError(f'{status}, {failures}, {page}')
            screenshot = browser.command('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True}, session)
            Path(f'/tmp/smarttransit-ticket-{width}.png').write_bytes(base64.b64decode(screenshot['data']))
        print(f'Checkout browser flow passed at {width}x{height}: selection, contact, payment, confirmation, ticket and QR.')
finally:
    server.shutdown()
    server.server_close()
