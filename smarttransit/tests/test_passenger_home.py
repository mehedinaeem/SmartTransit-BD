"""Home requires actual browser coordinates and contains no fabricated bus list."""
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.dashboard.context_processors import navigation
from apps.dashboard.views import passenger_home


class PassengerHomeTests(SimpleTestCase):
    def request(self, query=None):
        request = RequestFactory().get('/app/', query or {})
        request.user = User(pk=1, email='passenger@example.com', name='Ayesha Rahman')
        return request

    def test_home_is_session_protected(self):
        request = self.request(); request.user = AnonymousUser()
        response = passenger_home(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('accounts:login')+'?next=/app/')

    def test_all_active_roles_can_browse(self):
        for role in User.Role:
            request = self.request(); request.user.role = role
            self.assertEqual(passenger_home(request).status_code, 200)
        request.user.is_active = False
        with self.assertRaises(PermissionDenied): passenger_home(request)

    def test_home_starts_with_location_required_without_demo_values_or_queries(self):
        response = passenger_home(self.request())
        html = response.content.decode()
        for value in ('Good morning,', 'Ayesha Rahman', 'Location required', 'Use my location', '/static/js/nearby.js', '/api/v1/vehicles/nearby/'):
            self.assertIn(value, html)
        for value in ('BUS-06', 'BUS-12', 'BUS-19', 'Demo preview', 'ETA 6', 'hx-get='):
            self.assertNotIn(value, html)
        self.assertIn('no-store', response['Cache-Control'])

    def test_search_and_user_values_are_escaped_and_never_supply_coordinates(self):
        request = self.request({'q': '<script>alert(1)</script>', 'latitude': '24.75', 'longitude': '90.40'})
        request.user.name = '<img src=x onerror=alert(1)>'
        html = passenger_home(request).content.decode()
        self.assertNotIn('<img src=x', html)
        self.assertNotIn('<script>alert(1)', html)
        self.assertNotIn('24.75', html)

    def test_live_navigation_and_quick_action_have_real_destinations(self):
        request = self.request()
        items = navigation(request)['passenger_navigation']
        self.assertEqual([item['label'] for item in items], ['Home','Routes','Live','Tickets','Profile'])
        self.assertEqual(items[2]['url'], reverse('dashboard:passenger-live'))
        html = passenger_home(request).content.decode()
        self.assertIn('class="quick-action" href="/app/live/"', html)
        self.assertTrue(items[0]['active'])

    def test_post_is_not_accepted(self):
        request = RequestFactory().post('/app/'); request.user = self.request().user
        self.assertEqual(passenger_home(request).status_code, 405)
