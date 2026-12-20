"""Public infrastructure endpoints and environment configuration contracts."""
import json
import os
import secrets
import subprocess
import sys
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from config.settings.environment import env_bool, env_redis_url, env_required


class InfrastructureTests(SimpleTestCase):
    def test_health_is_public_json_without_database_access(self):
        # SimpleTestCase fails if a view unexpectedly queries the database.
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"django": "ok"})
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("no-store", response["Cache-Control"])

    def test_health_rejects_mutations(self):
        self.assertEqual(self.client.post("/api/health/", {}).status_code, 405)

    def test_schema_documents_health_response(self):
        response = self.client.get("/api/schema/?format=json")
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        operation = schema["paths"]["/api/health/"]["get"]
        self.assertEqual(operation["operationId"], "health_read")
        self.assertIn("200", operation["responses"])
        self.assertIn("/api/v1/vehicles/location/", schema["paths"])

    def test_swagger_uses_local_assets_and_schema_url(self):
        response = self.client.get("/api/docs/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/api/schema/")
        self.assertContains(response, "/static/drf_spectacular_sidecar/")
        self.assertNotContains(response, "cdn.jsdelivr.net")

    @override_settings(CORS_ALLOWED_ORIGINS=["https://passenger.example"])
    def test_cors_only_allows_configured_origins(self):
        allowed = self.client.get("/api/health/", HTTP_ORIGIN="https://passenger.example")
        denied = self.client.get("/api/health/", HTTP_ORIGIN="https://untrusted.example")
        self.assertEqual(allowed["Access-Control-Allow-Origin"], "https://passenger.example")
        self.assertNotIn("Access-Control-Allow-Origin", denied)


class EnvironmentTests(SimpleTestCase):
    def test_boolean_parsing_does_not_treat_false_as_truthy(self):
        for value, expected in (("True", True), ("False", False), ("1", True), ("0", False)):
            with self.subTest(value=value), patch.dict(os.environ, {"TEST_FLAG": value}):
                self.assertIs(env_bool("TEST_FLAG"), expected)
        with patch.dict(os.environ, {"TEST_FLAG": "invalid"}):
            with self.assertRaises(ImproperlyConfigured):
                env_bool("TEST_FLAG")

    def test_missing_or_blank_secrets_are_rejected(self):
        for value in (None, "", "   "):
            with self.subTest(value=value), patch.dict(os.environ, {}, clear=True):
                if value is not None:
                    os.environ["TEST_SECRET"] = value
                with self.assertRaisesMessage(ImproperlyConfigured, "TEST_SECRET"):
                    env_required("TEST_SECRET")

    def test_redis_urls_must_be_configured_and_valid(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ImproperlyConfigured):
                env_redis_url("REDIS_URL")
        for value in ("", "https://localhost", "redis://", "redis://localhost:bad"):
            with self.subTest(value=value), patch.dict(os.environ, {"REDIS_URL": value}):
                with self.assertRaises(ImproperlyConfigured):
                    env_redis_url("REDIS_URL")
        with patch.dict(os.environ, {"REDIS_URL": "rediss://localhost:6379/0"}):
            self.assertEqual(env_redis_url("REDIS_URL"), "rediss://localhost:6379/0")

    def test_production_overrides_debug_and_requires_a_secret(self):
        environment = {
            **os.environ,
            "PYTHON_DOTENV_DISABLED": "1",
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DJANGO_DEBUG": "True",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
            "DJANGO_ALLOWED_HOSTS": "transit.example",
            "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
            "REDIS_URL": "redis://localhost:6379/0",
            "POSTGRES_SSLMODE": "verify-full",
        }
        script = (
            "import django, json; django.setup(); from django.conf import settings; "
            "print(json.dumps({'debug': settings.DEBUG, "
            "'secure_cookie': settings.SESSION_COOKIE_SECURE, "
            "'sslmode': settings.DATABASES['default']['OPTIONS']['sslmode']}))"
        )
        result = subprocess.run(
            [sys.executable, "-c", script], cwd=settings.BASE_DIR,
            env=environment, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "debug": False, "secure_cookie": True, "sslmode": "verify-full",
        })
        environment["DJANGO_SECRET_KEY"] = ""
        result = subprocess.run(
            [sys.executable, "-c", "import django; django.setup()"], cwd=settings.BASE_DIR,
            env=environment, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_validate_render_env_reports_missing_names_without_leaking_values(self):
        script = settings.BASE_DIR / "scripts" / "validate_render_env.py"
        # Missing DJANGO_SECRET_KEY when SECRET_KEY was mistakenly used instead
        leaked_secret = "DO_NOT_EVER_PRINT_THIS_SECRET_VALUE_987654321"
        bad_env = {
            "PATH": os.environ.get("PATH", ""),
            "RENDER": "true",
            "SECRET_KEY": leaked_secret,
        }
        failed = subprocess.run(
            [sys.executable, str(script)], cwd=settings.BASE_DIR,
            env=bad_env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(failed.returncode, 1)
        combined = failed.stdout + failed.stderr
        self.assertIn("DJANGO_SECRET_KEY", combined)
        self.assertIn("DATABASE_URL", combined)
        self.assertIn("DJANGO_ALLOWED_HOSTS", combined)
        self.assertNotIn(leaked_secret, combined)

        # Valid Render environment with temporary test secret key
        good_secret = secrets.token_urlsafe(48)
        good_env = {
            "PATH": os.environ.get("PATH", ""),
            "RENDER": "true",
            "RENDER_EXTERNAL_HOSTNAME": "smarttransit-bd.onrender.com",
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DJANGO_SECRET_KEY": good_secret,
            "DATABASE_URL": "postgres://smarttransit:testpass@dpg-demo.singapore-postgres.render.com:5432/smarttransit",
        }
        passed = subprocess.run(
            [sys.executable, str(script)], cwd=settings.BASE_DIR,
            env=good_env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertNotIn(good_secret, passed.stdout + passed.stderr)
        self.assertNotIn("testpass", passed.stdout + passed.stderr)
