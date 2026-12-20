"""Account, session, role, ownership, and administration regression tests."""
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.accounts.forms import AccountCreationForm
from apps.accounts.permissions import (
    Capability, HasCapability, IsAdmin, IsOperatorOrAdmin, can_access_object,
    capability_required, has_capability,
)

User = get_user_model()
PASSWORD = "Test-Account-Only-7Gh!password"


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.passenger = User.objects.create_user(
            email="passenger@example.com", password=PASSWORD, name="Passenger One",
            phone="+8801700000000",
        )
        cls.other = User.objects.create_user(
            email="other@example.com", password=PASSWORD, name="Other Passenger",
        )
        cls.operator = User.objects.create_user(
            email="operator@example.com", password=PASSWORD, name="Operator One",
            role=User.Role.OPERATOR,
        )
        cls.admin = User.objects.create_superuser(
            email="admin@example.com", password=PASSWORD, name="Admin One",
        )

    def test_email_login_is_case_insensitive_and_password_is_hashed(self):
        user = authenticate(email="PASSENGER@EXAMPLE.COM", password=PASSWORD)
        self.assertEqual(user, self.passenger)
        self.assertNotEqual(self.passenger.password, PASSWORD)
        self.assertTrue(self.passenger.check_password(PASSWORD))

    def test_email_normalization_and_unique_constraint(self):
        user = User.objects.create_user("  Mixed@Example.COM  ", PASSWORD, name=" Mixed Name ")
        self.assertEqual(user.email, "mixed@example.com")
        self.assertEqual(user.name, "Mixed Name")
        with self.assertRaises(IntegrityError), transaction.atomic():
            # Bulk insertion bypasses save(); the database still rejects case variants.
            User.objects.bulk_create([User(email="PASSENGER@example.com", name="Duplicate")])

    def test_invalid_or_incomplete_accounts_are_rejected(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", PASSWORD, name="Missing Email")
        for fields in ({"name": ""}, {"name": "A", "role": "INVALID"}):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                User.objects.create_user("invalid@example.com", PASSWORD, **fields)

    def test_role_and_django_admin_flags_are_consistent(self):
        for user in (self.passenger, self.operator):
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.assertTrue(self.admin.is_staff)
        self.assertTrue(self.admin.is_superuser)
        self.assertTrue(self.admin.has_perm("accounts.change_user"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=self.passenger.pk).update(is_superuser=True)

    def test_role_changes_update_admin_flags_even_with_update_fields(self):
        self.operator.role = User.Role.ADMIN
        self.operator.save(update_fields=["role"])
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.is_staff)
        self.assertTrue(self.operator.is_superuser)
        self.operator.role = User.Role.OPERATOR
        self.operator.save(update_fields=["role"])
        self.operator.refresh_from_db()
        self.assertFalse(self.operator.is_staff)
        self.assertFalse(self.operator.is_superuser)

    def test_createsuperuser_rejects_conflicting_flags_or_role(self):
        for fields in ({"role": User.Role.OPERATOR}, {"is_staff": False}, {"is_superuser": False}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                User.objects.create_superuser("invalid-admin@example.com", PASSWORD, name="Admin", **fields)

    def test_inactive_user_cannot_authenticate_or_use_capabilities(self):
        self.passenger.is_active = False
        self.passenger.save(update_fields=["is_active"])
        self.assertIsNone(authenticate(email=self.passenger.email, password=PASSWORD))
        for capability in Capability:
            self.assertFalse(has_capability(self.passenger, capability))
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        self.assertFalse(self.admin.has_perm("accounts.change_user"))

    def test_capability_matrix(self):
        passenger = {
            Capability.VIEW_PUBLIC_TRANSPORT, Capability.VIEW_OWN_PROFILE,
            Capability.BOOK_SEATS, Capability.VIEW_OWN_TICKETS, Capability.SUBMIT_REPORTS,
        }
        operator = {
            Capability.VIEW_PUBLIC_TRANSPORT, Capability.VIEW_OWN_PROFILE,
            Capability.VIEW_FLEET, Capability.VIEW_GPS, Capability.MANAGE_ROUTES,
            Capability.MANAGE_TRIPS, Capability.VIEW_BOOKINGS, Capability.MONITOR_OCCUPANCY,
            Capability.MANAGE_ALERTS, Capability.MODERATE_REPORTS,
        }
        for user, allowed in ((self.passenger, passenger), (self.operator, operator), (self.admin, set(Capability))):
            for capability in Capability:
                with self.subTest(role=user.role, capability=capability):
                    self.assertEqual(has_capability(user, capability), capability in allowed)
        self.assertFalse(has_capability(AnonymousUser(), Capability.BOOK_SEATS))
        self.assertFalse(has_capability(self.admin, "unknown_capability"))

    def test_ticket_ownership_and_operator_scope_fail_closed(self):
        action = Capability.VIEW_OWN_TICKETS
        self.assertTrue(can_access_object(self.passenger, action, owner_id=self.passenger.pk))
        self.assertFalse(can_access_object(self.passenger, action, owner_id=self.other.pk))
        self.assertFalse(can_access_object(self.passenger, action))
        for action in (Capability.MANAGE_ROUTES, Capability.MANAGE_TRIPS):
            self.assertFalse(can_access_object(self.operator, action))
            self.assertFalse(can_access_object(self.operator, action, permitted_operator_ids=[self.other.pk]))
            self.assertTrue(can_access_object(self.operator, action, permitted_operator_ids=[self.operator.pk]))
            self.assertTrue(can_access_object(self.admin, action))

    def test_operator_and_admin_api_gates(self):
        request = RequestFactory().get("/")
        for user, operator_allowed, admin_allowed in (
            (AnonymousUser(), False, False), (self.passenger, False, False),
            (self.operator, True, False), (self.admin, True, True),
        ):
            request.user = user
            self.assertEqual(IsOperatorOrAdmin().has_permission(request, None), operator_allowed)
            self.assertEqual(IsAdmin().has_permission(request, None), admin_allowed)

    def test_api_object_permission_requires_explicit_scope(self):
        from types import SimpleNamespace

        permission = HasCapability()
        request = RequestFactory().get("/")
        request.user = self.operator
        view = SimpleNamespace(required_capability=Capability.MANAGE_TRIPS)
        self.assertTrue(permission.has_permission(request, view))
        self.assertFalse(permission.has_object_permission(request, view, object()))
        view.get_permission_context = lambda obj: {"permitted_operator_ids": [self.operator.pk]}
        self.assertTrue(permission.has_object_permission(request, view, object()))
        self.assertFalse(permission.has_permission(request, SimpleNamespace()))

    def test_web_gate_redirects_anonymous_and_forbids_passenger(self):
        from django.core.exceptions import PermissionDenied
        from django.http import HttpResponse

        @capability_required(Capability.VIEW_FLEET)
        def fleet(request):
            return HttpResponse("ok")

        request = RequestFactory().get("/operator/fleet/")
        request.user = AnonymousUser()
        self.assertEqual(fleet(request).status_code, 302)
        request.user = self.passenger
        with self.assertRaises(PermissionDenied):
            fleet(request)
        request.user = self.operator
        self.assertEqual(fleet(request).status_code, 200)

    def test_profile_requires_session_and_only_displays_current_user(self):
        url = reverse("accounts:profile")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")
        self.client.force_login(self.passenger)
        response = self.client.get(url, {"user_id": self.other.pk})
        self.assertContains(response, self.passenger.email)
        self.assertNotContains(response, self.other.email)
        self.assertContains(response, self.passenger.phone)
        self.assertNotContains(response, self.passenger.password)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.post(url, {"role": User.Role.ADMIN}).status_code, 405)
        self.passenger.refresh_from_db()
        self.assertEqual(self.passenger.role, User.Role.PASSENGER)

    def test_session_login_logout_and_redirect_safety(self):
        response = self.client.post(reverse("accounts:login"), {
            "username": "PASSENGER@EXAMPLE.COM", "password": PASSWORD,
            "next": "https://untrusted.example/",
        })
        self.assertRedirects(response, reverse("dashboard:passenger-home"))
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_requires_csrf_token(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("accounts:login"), {
            "username": self.passenger.email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 403)

    def test_only_admin_can_use_django_admin(self):
        for user in (self.passenger, self.operator):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_add")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_change", args=[self.passenger.pk])).status_code, 200)

    def test_admin_creation_form_creates_hashed_password(self):
        form = AccountCreationForm(data={
            "email": "new@example.com", "name": "New Passenger", "phone": "",
            "role": User.Role.PASSENGER, "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.is_superuser)
