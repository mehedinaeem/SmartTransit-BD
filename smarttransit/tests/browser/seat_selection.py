"""Optional Chrome smoke checks; no database or browser Python package needed.

Run with the project's Python. Requires google-chrome on PATH.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from decimal import Decimal
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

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
from apps.occupancy.presentation import build_seat_layout
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle

trip = Trip(pk=1, vehicle=Vehicle(vehicle_code='BUS-06'),
            route=Route(origin='JKKNIU', destination='Mymensingh'), departure_time=timezone.now())
seats = [dict(seat_id=i, seat_code=f'{chr(65 + (i-1)//4)}{(i-1)%4+1}',
              row=(i-1)//4+1, column=(i-1)%4+1, final_state=state, fare=fare)
         for i, (state, fare) in enumerate([
             ('AVAILABLE', Decimal('65.50')), ('RESERVED', Decimal('65.50')),
             ('OCCUPIED', Decimal('65.50')), ('BLOCKED', Decimal('65.50')),
             ('AVAILABLE', None), ('AVAILABLE', Decimal('0.00')),
             *[('AVAILABLE', Decimal('65.50'))] * 6,
         ], 1)]
request = RequestFactory().get('/app/trip/1/seats/')
request.user = User(pk=1, name='Passenger', email='browser@example.com')
html = render_to_string('passenger/trip_seats.html', {
    'trip': trip, 'seat_rows': build_seat_layout(seats), 'selection_enabled': True,
}, request=request)
readonly = render_to_string('components/seat_map.html', {'seat_rows': build_seat_layout(seats)})
script = r'''
<script>
window.addEventListener('load', () => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  try {
    const root = document.querySelector('[data-seat-picker]');
    const seat = (code) => root.querySelector(`[data-seat-code="${code}"]`);
    const summary = root.querySelector('[data-selected-seat]');
    const fare = root.querySelector('[data-selected-fare]');
    const proceed = root.querySelector('[data-continue-booking]');
    assert(proceed.disabled, 'Continue must start disabled');
    assert(!document.querySelector('#operator-preview button'), 'Monitoring must be read-only');
    document.dispatchEvent(new Event('htmx:afterSwap'));
    seat('A1').click();
    assert(seat('A1').dataset.seatState === 'SELECTED', 'Available seat not selected');
    assert(seat('A1').getAttribute('aria-pressed') === 'true', 'Missing accessible selection');
    assert(summary.textContent === 'A1' && fare.textContent === '৳ 65.50', 'Incorrect summary');
    assert(!proceed.disabled, 'Priced selection must enable continue');
    for (const code of ['A2', 'A3', 'A4']) {
      assert(seat(code).disabled, 'Unavailable seat must be disabled');
      seat(code).click();
      assert(summary.textContent === 'A1', 'Disabled seat changed selection');
    }
    seat('B1').click();
    assert(seat('A1').dataset.seatState === 'AVAILABLE', 'Previous seat not cleared');
    assert(summary.textContent === 'B1' && fare.textContent === 'Not configured' && proceed.disabled, 'Unknown fare accepted');
    seat('B2').click();
    assert(fare.textContent === '৳ 0.00' && !proceed.disabled, 'Free fare must be valid');
    seat('B2').click();
    assert(summary.textContent === 'None selected' && fare.textContent === '—' && proceed.disabled, 'Deselect failed');
    seat('A1').focus();
    assert(document.activeElement === seat('A1'), 'Available seat cannot receive focus');
    seat('A1').click();
    assert(root.dataset.bookingUrl === '/app/booking/', 'Checkout destination missing');
    assert(!proceed.hasAttribute('data-feature-notice'), 'Continue still opens a placeholder');
    const buttons = [...root.querySelectorAll('button[data-seat-id]')];
    for (const button of buttons) {
      const box = button.getBoundingClientRect();
      assert(box.width >= 44 && box.height >= 44, 'Seat touch target too small');
    }
    const a1 = seat('A1').getBoundingClientRect(), a2 = seat('A2').getBoundingClientRect();
    const a3 = seat('A3').getBoundingClientRect();
    assert(a3.left - a2.right > a2.left - a1.right, 'Aisle missing');
    assert(seat('B1').getBoundingClientRect().top > a1.top, 'Row ordering wrong');
    assert(document.documentElement.scrollWidth <= innerWidth, 'Page overflows horizontally');
    document.body.dataset.testResult = 'PASS';
  } catch (error) { document.body.dataset.testResult = 'FAIL: ' + error.message; }
});
</script>
'''
html = html.replace('</body>', f'<div id="operator-preview">{readonly}</div>{script}</body>').encode()


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/app/trip/1/seats/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(html)
        else:
            super().do_GET()


chrome = shutil.which('google-chrome')
if not chrome:
    raise SystemExit('google-chrome is required for the optional browser smoke test.')
server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    for width, height in [(390, 844), (1440, 1000)]:
        with tempfile.TemporaryDirectory(prefix='smarttransit-seat-browser-') as profile:
            result = subprocess.run([
                chrome, '--headless', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
                '--no-first-run', '--no-default-browser-check', f'--user-data-dir={profile}',
                f'--window-size={width},{height}', '--virtual-time-budget=2500', '--dump-dom',
                f'http://127.0.0.1:{server.server_port}/app/trip/1/seats/',
            ], capture_output=True, text=True, timeout=30)
            if result.returncode or 'data-test-result="PASS"' not in result.stdout:
                import re
                status = re.search(r'data-test-result="([^"]+)"', result.stdout)
                raise AssertionError(status.group(1) if status else result.stderr[-2000:])
        print(f'Seat browser checks passed at {width}x{height}.')
finally:
    server.shutdown()
    server.server_close()
