"""Passenger-home demo service, view, fragments, and state handling; no database."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.dashboard.context_processors import navigation
from apps.dashboard.services import (
    NearbyBus, NearbyBusesResult, NearbyBusesUnavailable, get_nearby_buses,
)
from apps.dashboard.views import passenger_home


class PassengerDemoServiceTests(SimpleTestCase):
    def test_requested_records_and_order_are_supplied_by_service(self):
        result = get_nearby_buses()
        self.assertTrue(result.is_demo)
        actual = [(bus.vehicle_code, bus.origin, bus.destination, bus.distance_km,
                   bus.eta_minutes, bus.available_seats) for bus in result.buses]
        self.assertEqual(actual, [
            ("BUS-06", "JKKNIU", "Mymensingh", Decimal("1.2"), 6, 8),
            ("BUS-12", "Trishal", "Mymensingh", Decimal("2.8"), 12, 15),
            ("BUS-19", "JKKNIU", "Netrokona", Decimal("4.1"), 18, 5),
        ])
        self.assertEqual(result.buses[0].status, "Approaching")

    def test_search_is_case_insensitive_and_does_not_mutate_demo_data(self):
        self.assertEqual([bus.vehicle_code for bus in get_nearby_buses(query="  JKKNIU netROKona  ").buses], ["BUS-19"])
        self.assertEqual([bus.vehicle_code for bus in get_nearby_buses(query="bus-12").buses], ["BUS-12"])
        self.assertEqual(len(get_nearby_buses().buses), 3)

    def test_no_matches_return_an_explicit_empty_result(self):
        self.assertEqual(get_nearby_buses(query="unlisted destination").buses, ())


class PassengerHomeTests(SimpleTestCase):
    def request(self, query=None, **headers):
        request = RequestFactory().get("/app/", query or {}, **headers)
        request.user = User(pk=1, email="ayesha@example.com", name="Ayesha Rahman")
        return request

    def html(self, query=None, **headers):
        return passenger_home(self.request(query, **headers)).content.decode()

    def test_home_is_session_protected(self):
        request = self.request()
        request.user = AnonymousUser()
        response = passenger_home(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:login") + "?next=/app/")

    def test_all_active_roles_can_browse_transport_information(self):
        for role in User.Role:
            with self.subTest(role=role):
                request = self.request()
                request.user.role = role
                self.assertEqual(passenger_home(request).status_code, 200)
        request.user.is_active = False
        with self.assertRaises(PermissionDenied):
            passenger_home(request)

    def test_home_renders_current_user_and_demo_records(self):
        response = passenger_home(self.request())
        html = response.content.decode()
        for value in ("Good morning,", "Ayesha Rahman", "BUS-06", "BUS-12", "BUS-19", "Approaching", "Demo preview", "sample data"):
            self.assertIn(value, html)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn('id="nearby-bus-loading"', html)
        self.assertIn('hx-indicator="#nearby-bus-loading"', html)

    def test_demo_values_are_read_from_provider_not_baked_into_template(self):
        result = NearbyBusesResult((NearbyBus("BUS-NEW", "New Origin", "New Destination", Decimal("0.4"), 2, 3),))
        with patch("apps.dashboard.views.get_nearby_buses", return_value=result):
            html = self.html()
        self.assertIn("BUS-NEW", html)
        self.assertIn("New Destination", html)
        self.assertNotIn("BUS-06", html)

    def test_search_filters_results_and_preserves_input(self):
        html = self.html({"q": "Netrokona"})
        self.assertIn("BUS-19", html)
        self.assertNotIn("BUS-06", html)
        self.assertNotIn("BUS-12", html)
        self.assertIn('value="Netrokona"', html)

    def test_no_search_matches_have_a_clear_recovery_action(self):
        html = self.html({"q": "Unknown destination"})
        self.assertIn("No buses match your search", html)
        self.assertIn("Show all buses", html)

    def test_empty_provider_result_has_generic_empty_state(self):
        with patch("apps.dashboard.views.get_nearby_buses", return_value=NearbyBusesResult(())):
            html = self.html()
        self.assertIn("No data available", html)
        self.assertNotIn('class="nearby-bus"', html)

    def test_provider_error_is_clean_and_retryable(self):
        with patch("apps.dashboard.views.get_nearby_buses", side_effect=NearbyBusesUnavailable("private provider detail")):
            html = self.html({"q": "Mymensingh"})
        self.assertIn("Nearby buses couldn’t be loaded", html)
        self.assertIn("Try again", html)
        self.assertIn("q=Mymensingh", html)
        self.assertNotIn("private provider detail", html)

    def test_excessively_long_queries_are_rejected_before_calling_service(self):
        with patch("apps.dashboard.views.get_nearby_buses") as provider:
            html = self.html({"q": "x" * 101})
        provider.assert_not_called()
        self.assertIn("Check your search", html)

    def test_htmx_returns_only_the_target_fragment(self):
        html = self.html({"q": "Trishal"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="nearby-bus-results")
        self.assertIn("BUS-12", html)
        self.assertNotIn("<!doctype", html)
        self.assertNotIn('id="main-content"', html)
        self.assertNotIn("BUS-19", html)

    def test_history_or_other_targets_receive_a_complete_document(self):
        html = self.html(HTTP_HX_REQUEST="true", HTTP_HX_TARGET="body")
        self.assertIn("<!doctype html>", html)

    def test_user_and_search_content_are_escaped(self):
        request = self.request({"q": '<script>alert("query")</script>'})
        request.user.name = '<img src=x onerror="alert(1)">'
        html = passenger_home(request).content.decode()
        self.assertNotIn("<img src=x", html)
        self.assertNotIn('<script>alert("query")', html)
        self.assertIn("&lt;img", html)

    def test_mobile_navigation_and_quick_actions_have_honest_targets(self):
        request = self.request()
        items = navigation(request)["passenger_navigation"]
        self.assertEqual([item["label"] for item in items], ["Home", "Routes", "Live", "Tickets", "Profile"])
        self.assertTrue(items[0]["active"])
        self.assertFalse(items[-1]["active"])
        self.assertEqual(items[2]["url"], reverse("dashboard:passenger-live"))
        for item in (items[1], items[3]):
            self.assertFalse(item.get("url"))
            self.assertTrue(item["notice_message"])
        for label in ("Live Tracking", "Book Ticket", "My Tickets", "Routes"):
            self.assertIn(label, self.html())

    def test_unsafe_requests_are_not_accepted(self):
        request = RequestFactory().post("/app/")
        request.user = self.request().user
        self.assertEqual(passenger_home(request).status_code, 405)
