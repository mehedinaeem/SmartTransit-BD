"""Optional Chrome smoke test: permission gates and real nearby API rendering contract."""
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

project = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project)); os.chdir(project)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django
django.setup()
from django.test import RequestFactory
from apps.accounts.models import User
from apps.dashboard.views import passenger_home
from playwright.sync_api import sync_playwright

request = RequestFactory().get('/app/')
request.user = User(pk=1, email='browser@example.com', name='Ayesha')
html = passenger_home(request).content
class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        if self.path == '/app/':
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(html)
        else: super().do_GET()
server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{server.server_port}/app/'
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True, args=['--no-sandbox'])
    denied = browser.new_context(viewport={'width':390,'height':844})
    page = denied.new_page(); requests=[]; errors=[]
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route('**/api/v1/vehicles/nearby/**', lambda route: (requests.append(route.request.url), route.fulfill(json={'results':[]})))
    page.goto(url); page.wait_for_timeout(300)
    assert not requests, 'API queried before permission'
    page.locator('#nearby-location-button').click()
    page.wait_for_function('document.querySelector("#nearby-state-description").textContent.includes("permission was denied")')
    assert not requests, 'API queried despite denied permission'
    assert page.locator('#nearby-state-title').inner_text() == 'Location required'
    denied.close()
    allowed = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True,
                                  geolocation={'latitude':24.75,'longitude':90.40}, permissions=['geolocation'])
    page = allowed.new_page(); page.clock.install(); page.on('pageerror', lambda error: errors.append(str(error)))
    mode = ['success']
    def handle(route):
        requests.append(route.request.url)
        if mode[0]=='error': route.fulfill(status=503, json={'detail':'unavailable'}); return
        if mode[0]=='auth': route.fulfill(status=403, json={'detail':'login required'}); return
        now = datetime.now(timezone.utc).isoformat()
        buses = [] if mode[0]=='empty' else [{'vehicle_id':'BUS-REAL', 'route':{'id':1,'name':'Campus','origin':'JKKNIU','destination':'Mymensingh <img src=x onerror=alert(1)>'},
                  'latitude':24.751,'longitude':90.40,'distance_km':.111,'speed':32.5,'heading':148.2,
                  'available_seats':None,'last_update':now,'status':'live'}]
        route.fulfill(json={'results':buses,'count':len(buses),'limit':100,'truncated':False,
                            'server_time':now,'stale_after_seconds':120})
    page.route('**/api/v1/vehicles/nearby/**', handle)
    page.goto(url); assert not requests
    page.locator('#nearby-location-button').click()
    page.wait_for_selector('#nearby-bus-list .nearby-bus')
    assert 'latitude=24.75' in requests[-1] and 'longitude=90.4' in requests[-1]
    assert 'BUS-REAL' in page.locator('#nearby-bus-list').inner_text()
    assert page.locator('#nearby-bus-list img').count()==0, 'unsafe route HTML executed'
    assert 'Seat availability unavailable' in page.locator('#nearby-bus-list').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('#destination-search').fill('Mymensingh')
    page.wait_for_timeout(500)
    assert 'q=Mymensingh' in requests[-1]
    page.screenshot(path='/tmp/smarttransit-nearby-mobile.png',full_page=True)
    page.clock.fast_forward(61000)
    assert page.locator('#nearby-state-title').inner_text() == 'Location required'
    assert page.locator('#nearby-bus-list').is_hidden()
    count_after_expiry = len(requests)
    page.locator('#nearby-search').evaluate('(form) => form.requestSubmit()')
    assert len(requests) == count_after_expiry, 'expired coordinates reused'
    page.locator('#nearby-location-button').click()
    page.wait_for_selector('#nearby-bus-list .nearby-bus')
    mode[0]='empty'; page.locator('#nearby-search').evaluate('(form) => form.requestSubmit()')
    page.wait_for_function('document.querySelector("#nearby-state-title").textContent === "No buses match your search"')
    assert page.locator('#nearby-bus-list').is_hidden()
    mode[0]='error'; page.locator('#nearby-search').evaluate('(form) => form.requestSubmit()')
    page.wait_for_function('document.querySelector("#nearby-state-title").textContent.includes("couldn’t be loaded")')
    mode[0]='success'; page.locator('#nearby-location-button').click()
    page.wait_for_selector('#nearby-bus-list .nearby-bus')
    page.set_viewport_size({'width':1440,'height':1000})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    mode[0]='auth'; page.locator('#nearby-search').evaluate('(form) => form.requestSubmit()')
    page.wait_for_function('document.querySelector("#nearby-state-title").textContent === "Sign in again"')
    assert errors == [], errors
    print('Nearby browser checks passed: consent, denied permission with zero requests, real coordinates, search, safe cards, empty/error/retry/auth states, mobile/desktop overflow.')
    browser.close()
server.shutdown(); server.server_close()
