"""Foundation checks that do not require PostgreSQL or Redis connections."""
from django.apps import apps
from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.urls import Resolver404, resolve, reverse


class FoundationTests(SimpleTestCase):
    def test_domain_apps_are_registered_with_expected_models(self):
        names = (
            "accounts", "vehicles", "routes", "trips", "bookings", "tickets",
            "occupancy", "devices", "alerts", "community", "dashboard",
        )
        for name in names:
            with self.subTest(app=name):
                config = apps.get_app_config(name)
                self.assertEqual(config.name, f"apps.{name}")
                expected = {
                    "accounts": ["User"], "vehicles": ["Vehicle", "Seat", "VehicleLocation"],
                    "devices": ["Device"], "routes": ["Route", "Stop"], "trips": ["Trip"],
                    "bookings": ["Booking"], "occupancy": ["OccupancyEvent", "TripSeatState"],
                }.get(name, [])
                self.assertEqual([model.__name__ for model in config.get_models()], expected)

    def test_postgis_is_the_database_backend(self):
        self.assertEqual(
            settings.DATABASES["default"]["ENGINE"],
            "django.contrib.gis.db.backends.postgis",
        )

    def test_template_placeholders_render_and_static_assets_exist(self):
        for template in ("base/base.html", "base/passenger_base.html", "base/operator_base.html", "passenger/base.html", "operator/base.html"):
            with self.subTest(template=template):
                html = render_to_string(template)
                self.assertIn("SmartTransit BD", html)
                self.assertIn('id="main-content"', html)
        for asset in ("css/app.css", "js/app.js"):
            self.assertIsNotNone(finders.find(asset))

    def test_implemented_entry_points_are_mounted(self):
        self.assertEqual(reverse("admin:index"), "/admin/")
        self.assertEqual(reverse("dashboard:passenger-home"), "/app/")
        self.assertEqual(reverse("vehicles:location-ingest"), "/api/v1/vehicles/location/")
        self.assertEqual(reverse('dashboard:operator-overview'), '/operator/')
        self.assertEqual(resolve('/operator/').url_name, 'operator-overview')
        self.assertEqual(resolve('/').url_name, 'root-redirect')
        self.assertEqual(self.client.get('/').url, reverse('dashboard:passenger-home'))

    def test_asgi_and_celery_entry_points_import(self):
        from config.asgi import application
        from config.celery import app

        self.assertEqual(set(application.application_mapping), {"http", "websocket"})
        self.assertEqual(app.main, "smarttransit")
        self.assertEqual(app.conf.task_serializer, "json")
