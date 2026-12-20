"""Optional Chrome checks for authoritative live-seat rendering and selection loss."""
import os
from pathlib import Path
import sys
import threading
import time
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
from chrome_pipe import ChromePipe

trip = Trip(pk=1, vehicle=Vehicle(vehicle_code='BUS-06'),
            route=Route(origin='Campus', destination='City'), departure_time=timezone.now())
request = RequestFactory().get('/app/trip/1/seats/')
request.user = User(pk=1, name='Passenger', email='browser@example.com')
rows = build_seat_layout([dict(seat_id=i, seat_code=f'A{i}', row=1, column=i,
    final_state='AVAILABLE', fare=Decimal('65.50')) for i in range(1, 5)])
html = render_to_string('passenger/trip_seats.html', {'trip': trip, 'seat_rows': rows, 'selection_enabled': True}, request=request)
mock = r'''
<script>
window.testSockets = [];
window.WebSocket = class extends EventTarget {
  static CONNECTING = 0; static OPEN = 1; static CLOSING = 2; static CLOSED = 3;
  constructor(url) {
    super(); this.url = String(url); this.readyState = 0; window.testSockets.push(this);
    queueMicrotask(() => { this.readyState = 1; this.dispatchEvent(new Event('open')); });
  }
  emit(value) { this.dispatchEvent(new MessageEvent('message', {data: typeof value === 'string' ? value : JSON.stringify(value)})); }
  send(value) { if (JSON.parse(value).type === 'ping') this.emit({type: 'pong'}); }
  close(code = 1000) { this.readyState = 3; this.dispatchEvent(new CloseEvent('close', {code})); }
};
</script>
'''
script = r'''
<script>
window.addEventListener('load', async () => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const root = document.querySelector('[data-seat-picker]');
  const button = root.querySelector('button[data-seat-code="A1"]');
  const summary = root.querySelector('[data-selected-seat]');
  const notice = root.querySelector('[data-selection-notice]');
  const proceed = root.querySelector('[data-continue-booking]');
  let revision = 1;
  const event = (final_state, extra = {}) => ({type: 'seat.state', vehicle_id: 'BUS-06', trip_id: '1',
      seat_id: 'A1', physical_state: 'UNKNOWN', booking_state: 'FREE', final_state,
      confidence: null, revision: revision++, ...extra});
  const emit = (value) => window.testSockets.at(-1).emit(value);
  try {
    assert(window.testSockets.length === 1, 'Expected exactly one socket');
    assert(window.testSockets[0].url.includes('/ws/occupancy/?trip_id=1'), 'Wrong stream URL');
    for (const state of ['RESERVED', 'OCCUPIED', 'BLOCKED']) {
      emit(event('AVAILABLE'));
      button.click();
      assert(summary.textContent === 'A1', 'Could not select available seat');
      emit(event(state));
      assert(summary.textContent === 'None selected', 'Unavailable seat was not deselected');
      assert(root.querySelector('[data-selected-fare]').textContent === '—' && proceed.disabled, 'Summary not cleared');
      assert(button.disabled && button.dataset.seatState === state, 'Server state not applied');
      assert(button.getAttribute('aria-pressed') === 'false', 'Accessible selection not cleared');
      assert(notice.textContent === 'This seat is no longer available. Please choose another seat.', 'Required conflict message missing');
    }
    // Rendering must trust final_state, not duplicate physical/booking reconciliation.
    emit(event('AVAILABLE', {physical_state: 'OCCUPIED', booking_state: 'RESERVED', confidence: .99}));
    assert(!button.disabled, 'Browser independently reconciled physical/booking inputs');
    button.click();
    emit(event('BLOCKED', {trip_id: '99'}));
    emit(event('BLOCKED', {vehicle_id: 'OTHER'}));
    emit(event('BLOCKED', {seat_id: '<img src=x>'}));
    emit('{bad');
    assert(summary.textContent === 'A1', 'Unrelated/malformed event changed selection');
    emit(event('OCCUPIED'));
    emit(event('AVAILABLE', {revision: 1}));
    assert(button.disabled && button.dataset.seatState === 'OCCUPIED', 'Old revision overwrote newer state');
    emit(event('AVAILABLE'));
    button.click();
    emit({type: 'seat.snapshot', trip_id: '1', vehicle_id: 'BUS-06', selection_enabled: true,
          seats: [{...event('AVAILABLE'), fare: '80.00'}]});
    assert(root.querySelector('[data-selected-fare]').textContent === '৳ 80.00', 'Snapshot did not update fare');
    const previous = window.testSockets.at(-1);
    previous.close(1006);
    await new Promise(resolve => setTimeout(resolve, 1150));
    assert(window.testSockets.length === 2, 'Disconnected stream did not reconnect');
    emit({type: 'seat.snapshot', trip_id: '1', vehicle_id: 'BUS-06', selection_enabled: true,
          seats: [event('RESERVED')]});
    assert(summary.textContent === 'None selected' && button.disabled, 'Reconnect snapshot did not recover missed change');
    emit(event('AVAILABLE'));
    button.click();
    emit({type: 'seat.snapshot', trip_id: '1', vehicle_id: 'BUS-06', selection_enabled: false,
          seats: [event('AVAILABLE')]});
    assert(proceed.disabled && button.disabled && summary.textContent === 'None selected', 'Closed trip remained selectable');
    window.dispatchEvent(new Event('pagehide'));
    assert(window.testSockets.at(-1).readyState === WebSocket.CLOSED, 'Page cleanup did not close socket');
    assert(document.documentElement.scrollWidth <= innerWidth, 'Horizontal overflow');
    document.body.dataset.testResult = 'PASS';
  } catch (error) { document.body.dataset.testResult = 'FAIL: ' + error.message; }
});
</script>
'''
html = html.replace('</head>', mock + '</head>').replace('</body>', script + '</body>').encode()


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


server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    for width, height in [(390, 844), (1440, 1000)]:
        with ChromePipe() as browser:
            target = browser.command('Target.createTarget', {'url': 'about:blank'})['targetId']
            session = browser.command('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
            browser.command('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height,
                'deviceScaleFactor': 1, 'mobile': width < 500}, session)
            browser.command('Page.navigate', {'url': f'http://127.0.0.1:{server.server_port}/app/trip/1/seats/'}, session)
            deadline = time.monotonic() + 15
            status = None
            while time.monotonic() < deadline:
                result = browser.command('Runtime.evaluate', {'expression': 'document.body?.dataset.testResult'}, session)
                status = result.get('result', {}).get('value')
                if status:
                    break
                time.sleep(.1)
            assert status == 'PASS', status
        print(f'Live seat browser checks passed at {width}x{height}: all unavailable states, authority, ordering, reconnect and cleanup.')
finally:
    server.shutdown()
    server.server_close()
