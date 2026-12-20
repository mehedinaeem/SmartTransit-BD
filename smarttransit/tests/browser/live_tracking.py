"""Optional Chrome smoke test with fixture telemetry; run directly, not via Django discovery."""
import os, sys, json, threading, base64
from pathlib import Path
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from unittest.mock import patch

project=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(project)); os.chdir(project)
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings.development')
import django
django.setup()
from django.test import RequestFactory
from apps.accounts.models import User
from apps.dashboard.views import passenger_live
from playwright.sync_api import sync_playwright

def stamp(seconds=0):
    return (datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat()
def position(code, lat, lon, seconds=-3):
    return dict(type='vehicle.location', vehicle_id=code, latitude=lat, longitude=lon, speed=32.5, heading=148.2, satellites=11, hdop=.9, gps_fix=True, timestamp=stamp(seconds), received_at=stamp())
route={'name':'Campus service','origin':'JKKNIU','destination':'Mymensingh','stops':[
    {'name':'JKKNIU','latitude':24.581,'longitude':90.372,'sequence':1},
    {'name':'Trishal','latitude':24.58,'longitude':90.395,'sequence':2},
    {'name':'Mymensingh','latitude':24.7441,'longitude':90.4093,'sequence':3}]}
data={'buses':[{'vehicle_id':'BUS-06','route':route,'available_seats':None,'next_stop':None,'position':position('BUS-06',24.65,90.4)},
               {'vehicle_id':'BUS-12','route':None,'available_seats':None,'next_stop':None,'position':position('BUS-12',24.62,90.41,-180)}],
      'stale_after_seconds':120,'server_time':stamp(),'tile_url':'https://tile.openstreetmap.org/{z}/{x}/{y}.png','tile_attribution':'© OpenStreetMap contributors'}
request=RequestFactory().get('/app/live/'); request.user=User(pk=1,email='browser@example.com',name='Ayesha')
with patch('apps.dashboard.tracking.get_tracking_snapshot',return_value=data):
    html=passenger_live(request).content
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path.startswith('/app/live/snapshot/'):
            body=json.dumps(data).encode(); content='application/json'
        elif self.path.startswith('/app/live/'):
            body=html; content='text/html'
        else: return super().do_GET()
        self.send_response(200);self.send_header('Content-Type',content);self.end_headers();self.wfile.write(body)
server=ThreadingHTTPServer(('127.0.0.1',0), Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox'])
    context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=1,geolocation={'latitude':24.64,'longitude':90.4},permissions=['geolocation'])
    page=context.new_page(); errors=[]; page.on('pageerror',lambda error: errors.append(str(error)))
    png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jG3sAAAAASUVORK5CYII=')
    page.route('https://tile.openstreetmap.org/**',lambda route:route.fulfill(body=png,content_type='image/png'))
    sockets=[]
    def ws_handler(ws):
        sockets.append(ws)
        ws.on_message(lambda msg: ws.send(json.dumps({'type':'pong'})) if json.loads(msg).get('type')=='ping' else None)
    page.route_web_socket('**/ws/vehicles/', ws_handler)
    page.goto(f'http://127.0.0.1:{server.server_port}/app/live/')
    page.wait_for_function('document.querySelector("#connection-status").textContent === "Connected"')
    assert page.locator('.bus-map-icon').count()==2
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'mobile overflow'
    page.select_option('#bus-select','BUS-06'); page.wait_for_timeout(1100)
    assert page.locator('#bus-route').inner_text()=='JKKNIU → Mymensingh'
    assert page.locator('#gps-status').inner_text()=='Live'
    assert page.locator('#route-stops li').count()==3
    assert page.locator('#bus-seats').inner_text()=='Unavailable'
    page.locator('#follow-bus').click(); assert page.locator('#follow-bus').get_attribute('aria-pressed')=='true'
    page.locator('#follow-bus').click()
    before=page.locator('.bus-map-icon.is-selected').get_attribute('style')
    packet=position('BUS-06',24.6505,90.4005,1);packet['heading']=190
    sockets[-1].send(json.dumps(packet));page.wait_for_timeout(350)
    midpoint=page.locator('.bus-map-icon.is-selected').get_attribute('style')
    page.wait_for_timeout(1000)
    after=page.locator('.bus-map-icon.is-selected').get_attribute('style')
    assert before != midpoint and midpoint != after, "marker did not interpolate"
    assert '190deg' in page.locator('.bus-map-icon.is-selected .bus-bearing').get_attribute('style')
    sockets[-1].send(json.dumps(position('BUS-06',23,89,-30)));page.wait_for_timeout(100)
    assert '190deg' in page.locator('.bus-map-icon.is-selected .bus-bearing').get_attribute('style'), 'old packet replaced newer one'
    sockets[-1].send('{bad json');page.wait_for_timeout(50)
    page.select_option('#bus-select','BUS-12')
    assert page.locator('#gps-status').inner_text()=='GPS stale'
    assert page.locator('#follow-bus').is_disabled()
    page.locator('#recenter-map').click(); page.wait_for_function('document.querySelector("#location-status").textContent.includes("accuracy about")')
    sockets[-1].close(code=1013,reason='test outage')
    page.wait_for_function('document.querySelector("#connection-status").textContent === "Connected"',timeout=10000)
    assert len(sockets)>=2, 'did not reconnect'
    page.select_option('#bus-select','BUS-06');page.wait_for_timeout(1100)
    page.screenshot(path='/tmp/smarttransit-live-mobile.png',full_page=True)
    page.set_viewport_size({'width':1440,'height':1000});page.wait_for_timeout(300)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'desktop overflow'
    page.screenshot(path='/tmp/smarttransit-live-desktop.png',full_page=True)
    assert errors==[],errors
    print('Browser checks passed: mobile/desktop layout, markers, route stops, smooth heading update, old-packet rejection, malformed frames, stale GPS, follow, geolocation, reconnect.')
    browser.close()
server.shutdown()
