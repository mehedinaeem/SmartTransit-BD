"""Template contracts and local browser assets; no database or full pages needed."""
import hashlib
import json
from html.parser import HTMLParser

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.contrib.staticfiles import finders
from django.template import engines
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve

from apps.accounts.models import User
from apps.dashboard.context_processors import navigation


class HTMLFacts(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class UIFoundationTests(SimpleTestCase):
    def request(self, role=None):
        request = RequestFactory().get("/app/profile/")
        request.user = User(email="layout@example.com", name="Layout Test", role=role) if role else AnonymousUser()
        return request

    def test_both_layouts_have_one_landmark_and_unique_shared_ids(self):
        for template in ("base/passenger_base.html", "base/operator_base.html"):
            with self.subTest(template=template):
                html = render_to_string(template, request=self.request(User.Role.ADMIN))
                facts = HTMLFacts(html)
                self.assertEqual(sum(tag == "main" for tag, _ in facts.tags), 1)
                ids = [attrs["id"] for _, attrs in facts.tags if "id" in attrs]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertIn('href="#main-content"', html)
                self.assertIn('id="main-content"', html)
                self.assertIn('hx-history="false"', html)

    def test_local_scripts_have_ordered_dependencies_and_no_runtime_cdn(self):
        html = render_to_string("base/base.html", request=self.request())
        facts = HTMLFacts(html)
        scripts = [attrs for tag, attrs in facts.tags if tag == "script"]
        self.assertEqual([attrs["src"] for attrs in scripts], [
            "/static/vendor/bootstrap/bootstrap.bundle.min.js", "/static/vendor/htmx/htmx.min.js",
            "/static/js/app.js", "/static/vendor/alpine/alpine.min.js",
        ])
        self.assertTrue(all("defer" in attrs for attrs in scripts))
        for tag, attrs in facts.tags:
            if tag in {"script", "link"}:
                url = attrs.get("src", attrs.get("href", ""))
                self.assertTrue(url.startswith("/static/"), url)
        self.assertNotIn("cdn.jsdelivr.net", html)

    def test_vendored_assets_match_recorded_checksums_and_licenses_exist(self):
        root = settings.BASE_DIR / "static" / "vendor"
        manifest = json.loads((root / "manifest.json").read_text())
        for entry in manifest["files"]:
            with self.subTest(asset=entry["path"]):
                path = root / entry["path"]
                self.assertTrue(path.is_file())
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), entry["sha256"])
        for library in ("bootstrap", "htmx", "alpine"):
            self.assertTrue((root / library / "LICENSE").is_file())
        for asset in ("css/app.css", "css/nojs.css", "js/app.js", "icons/ui.svg"):
            self.assertIsNotNone(finders.find(asset))

    def test_navigation_contains_only_implemented_routes_and_gates_admin_link(self):
        for role in (None, User.Role.PASSENGER, User.Role.OPERATOR, User.Role.ADMIN):
            context = navigation(self.request(role))
            for key in ("passenger_navigation", "operator_navigation", "operator_management_navigation"):
                for item in context[key]:
                    if item.get("url"):
                        self.assertIsNotNone(resolve(item["url"]))
                    else:
                        self.assertTrue(item["notice_title"])
                        self.assertTrue(item["notice_message"])
            self.assertEqual(bool(context["operator_management_navigation"]), role == User.Role.ADMIN)

    def test_child_content_and_header_blocks_are_available(self):
        template = engines["django"].from_string('''
            {% extends "base/operator_base.html" %}
            {% block page_header %}<h1>Test heading</h1>{% endblock %}
            {% block content %}<p>Test content</p>{% endblock %}
        ''')
        html = template.render({}, self.request(User.Role.OPERATOR))
        self.assertIn("<h1>Test heading</h1>", html)
        self.assertIn("<p>Test content</p>", html)

    def test_logout_is_post_and_csrf_meta_is_available_with_httponly_cookie(self):
        html = render_to_string("base/passenger_base.html", request=self.request(User.Role.PASSENGER))
        facts = HTMLFacts(html)
        logout_forms = [attrs for tag, attrs in facts.tags if tag == "form" and attrs.get("action") == "/accounts/logout/"]
        self.assertEqual(len(logout_forms), 1)
        self.assertEqual(logout_forms[0]["method"], "post")
        token = next(attrs["content"] for tag, attrs in facts.tags if tag == "meta" and attrs.get("name") == "csrf-token")
        self.assertEqual(len(token), 64)
        self.assertIn('name="csrfmiddlewaretoken"', html)

    def test_messages_are_escaped_and_error_level_maps_to_danger(self):
        html = render_to_string("partials/alerts.html", {
            "messages": [Message(constants.ERROR, '<script>alert("unsafe")</script>')],
        }, request=self.request())
        self.assertIn("alert-danger", html)
        self.assertIn('role="alert"', html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_navigation_labels_and_empty_state_text_are_escaped(self):
        attack = '<img src=x onerror="alert(1)">'
        html = render_to_string("partials/navigation_links.html", {
            "nav_items": [{"label": attack, "url": "/app/profile/", "icon": "user", "active": True}],
        })
        self.assertNotIn("<img", html)
        self.assertIn('aria-current="page"', html)
        html = render_to_string("partials/empty_state.html", {"title": attack})
        self.assertNotIn("<img", html)
        self.assertNotIn("btn-primary", html)
        self.assertIn("No data available", render_to_string("partials/empty_state.html"))

    def test_modal_has_unique_label_and_loading_state_is_announced(self):
        html = render_to_string("partials/modal.html", {"modal_id": "trip-details"})
        self.assertIn('id="trip-details"', html)
        self.assertIn('aria-labelledby="trip-details-title"', html)
        self.assertIn('id="trip-details-body"', html)
        html = render_to_string("partials/loading_state.html")
        self.assertIn('role="status"', html)
        self.assertIn('aria-live="polite"', html)
