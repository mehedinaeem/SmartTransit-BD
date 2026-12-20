"""Chrome smoke checks for operator layout, honest empty states and regional previews."""
import os
from pathlib import Path
import sys
import threading
import time
import json
import base64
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
from apps.dashboard.demo_data import get_demo_fleet, get_demo_routes, get_demo_tickets, get_demo_tracking_snapshot
from chrome_pipe import ChromePipe

request = RequestFactory().get('/operator/')
request.user = User(pk=1, name='Operations User', email='operator@example.com', role='OPERATOR')
metrics = [{'label': label, 'value': None, 'detail': detail} for label, detail in [
    ('Total Vehicles', 'All registered vehicles'), ('Active Vehicles', 'Enabled · available or in service'),
    ('Bookings Today', 'Created today · all statuses'), ('Passengers Today', 'Boarding counts are not recorded'),
    ('Average Occupancy', 'Complete fresh seat coverage required'),
]]
html = render_to_string('operator/overview.html', {'metrics': metrics, 'as_of': timezone.now(),
    'fleet': {'total': 0}, 'fleet_status': [], 'fleet_rows': [], 'activity': [],
    'tracking_data': {'buses': []}, 'is_demo_data': False}, request=request).encode()


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/operator/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(html)
        else:
            super().do_GET()


fleet = {bus['vehicle_code']: bus for bus in get_demo_fleet()}
for ticket in get_demo_tickets():
    bus = fleet[ticket['vehicle_code']]
    assert (ticket['origin'], ticket['destination']) == (bus['origin'], bus['destination'])
for bus in get_demo_tracking_snapshot()['buses']:
    assert bus['route']['origin'] == fleet[bus['vehicle_id']]['origin']
    assert bus['route']['destination'] == fleet[bus['vehicle_id']]['destination']
assert not any('JKKNIU' in str(item) for item in [*fleet.values(), *get_demo_routes(), *get_demo_tickets()])
assert any(b['origin'] == 'Mymensingh' and b['destination'] == 'Netrokona' for b in fleet.values())
assert any(b['origin'] == 'Uttara' and b['destination'] == 'Mirpur 10' for b in fleet.values())

server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    for width, height in [(1440, 1000), (390, 844)]:
        with ChromePipe() as browser:
            target = browser.command('Target.createTarget', {'url': 'about:blank'})['targetId']
            session = browser.command('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
            browser.command('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height,
                'deviceScaleFactor': 1, 'mobile': width < 500}, session)
            browser.command('Page.navigate', {'url': f'http://127.0.0.1:{server.server_port}/operator/'}, session)
            for _ in range(40):
                loaded = browser.command('Runtime.evaluate', {'expression': 'document.readyState'}, session)
                if loaded.get('result', {}).get('value') == 'complete':
                    break
                time.sleep(.1)
            result = browser.command('Runtime.evaluate', {'expression': '''JSON.stringify({
                overflow: document.documentElement.scrollWidth > innerWidth,
                labels: [...document.querySelectorAll('.sidebar-nav .app-nav-link')].map(x => x.textContent.trim()),
                unavailable: [...document.querySelectorAll('.ops-kpi-value')].every(x => x.textContent.trim() === 'No data available'),
                headings: [...document.querySelectorAll('h2')].map(x => x.textContent.trim()),
                main: document.querySelectorAll('main').length
            })'''}, session)
            facts = json.loads(result['result']['value'])
            assert not facts['overflow'] and facts['unavailable'] and facts['main'] == 1, facts
            assert facts['labels'] == ['Overview', 'Live Fleet', 'Vehicles', 'Routes', 'Trips', 'Bookings',
                'Seat Monitoring', 'Analytics', 'Alerts', 'Community', 'Devices', 'Settings'], facts
            assert all(label in facts['headings'] for label in ['Live Fleet preview', 'Fleet Status', 'Recent Activity'])
            if width < 500:
                browser.command('Runtime.evaluate', {'expression': "document.querySelector('button[data-bs-toggle=offcanvas]').click()"}, session)
                time.sleep(.4)
                shown = browser.command('Runtime.evaluate', {'expression': 'document.querySelector("#operator-sidebar").classList.contains("show")'}, session)
                assert shown['result']['value'], 'Mobile navigation did not open'
                browser.command('Runtime.evaluate', {'expression': 'document.querySelector("#operator-sidebar [data-bs-dismiss=offcanvas]").click()'}, session)
                time.sleep(.4)
            shot = browser.command('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True}, session)
            Path(f'/tmp/smarttransit-operator-{width}.png').write_bytes(base64.b64decode(shot['data']))
        print(f'Operator browser checks passed at {width}x{height}.')
    print('Dhaka-area, Mymensingh and Netrokona examples match across bus, map and ticket previews.')
finally:
    server.shutdown()
    server.server_close()
