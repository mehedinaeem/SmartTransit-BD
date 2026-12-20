# Accounts and authorization

## Custom user

`AUTH_USER_MODEL = "accounts.User"` is configured before the first application migration. Use `get_user_model()` at runtime and `settings.AUTH_USER_MODEL` in future model relationships. Do not import Django's concrete default User model.

The custom model has `id`, `email`, `name`, `phone`, `role`, `is_active`, and `created_at`. Django authentication adds the password hash, last login, staff/superuser flags, groups, and permission relationships. Email is the login identifier; there is no username field. Phone is optional and does not establish a verified identity.

Emails are stripped and lowercased as an application policy. Login lookup is case-insensitive, and a database constraint rejects case-insensitive duplicates even when model saving is bypassed. `name` is required. Account creation must use `create_user()`/`create_superuser()` or the Admin forms so passwords are hashed. No public signup endpoint exists.

## Sessions and pages

| URL | Behavior |
| --- | --- |
| `/accounts/login/` | Django LoginView with email/password and CSRF protection |
| `/accounts/logout/` | Django LogoutView; POST with CSRF token |
| `/app/profile/` | Read-only session-protected profile of the current user |
| `/admin/` | Django Admin, restricted to active ADMIN users |

Successful login defaults to `/app/`; a safe explicit `next` destination remains supported. All active roles may view their own profile. The page never accepts a target user ID, does not expose password hashes, and is marked non-cacheable. No profile-editing or role-update endpoint is exposed to passengers. Anonymous requests redirect to login; forbidden authenticated requests receive 403. Login redirects use Django's allowed-host checks. Normal browser pages do not use JWT.

## Role policy

| Capability | PASSENGER | OPERATOR | ADMIN |
| --- | --- | --- | --- |
| View transport information and own profile | Yes | Yes | Yes |
| Book seats, submit transport reports | Yes | No | Yes |
| View tickets | Own only | No | All |
| View fleet and GPS | No | Yes | Yes |
| Manage routes and trips | No | Explicitly permitted resources only | All |
| View bookings and monitor occupancy | No | Yes | Yes |
| Manage alerts and moderate reports | No | Yes | Yes |
| Django Admin and user management | No | No | Yes |

This is authorization groundwork, not implementation of transport screens or actions. Public anonymous transport information can later use explicitly public views; the role helpers themselves require an active authenticated account. Unknown capabilities are denied. Disabled accounts have no role access, including disabled administrators.

ADMIN is the trusted full-access role and maps to both `is_staff=True` and `is_superuser=True`. Passenger/operator accounts have both flags false. Model saves synchronize flags with role changes, and a database constraint rejects inconsistent role/flag combinations. Do not use `QuerySet.update()` or bulk operations to change roles without maintaining these invariants. Only trusted administrative code may grant ADMIN.

## Reusable helpers

`apps.accounts.permissions` provides:

- `has_role(user, *roles)` for exact active-role checks.
- `has_capability(user, Capability.…)` for entry/action authorization.
- `capability_required(Capability.…)` for Django function views.
- `can_access_object(…)` for ownership and explicit route/trip scope.
- `IsOperatorOrAdmin`, `IsAdmin`, and `HasCapability` for DRF views that need them later.

An action-level permission alone does not prove ticket ownership or route/trip scope. For example:

```python
can_access_object(user, Capability.VIEW_OWN_TICKETS, owner_id=ticket.passenger_id)
can_access_object(
    user,
    Capability.MANAGE_TRIPS,
    permitted_operator_ids=trusted_operator_ids,
)
```

The ticket example and operator assignment data are future model contracts, not existing transport models. Obtain all ownership/scope information from authoritative server-side records; never trust request-supplied IDs as grants. Missing scope denies operator route/trip management. ADMIN bypasses object scope for known capabilities.

For a future DRF object view, set `permission_classes = [HasCapability]`, set `required_capability`, and implement `get_permission_context(obj)` returning trusted `owner_id` or `permitted_operator_ids`. Without that context, ownership/scoped actions fail closed. Filter list querysets by the same ownership/scope, because DRF does not automatically check each listed object's permissions. Creation and mutation services must also check the target resource scope explicitly. Django groups/model permissions do not replace this application role policy.

## Migrate and create the first administrator

From `smarttransit/`, with `.env` configured and Docker available:

```bash
source .venv/bin/activate
docker compose up -d --wait
python manage.py check_postgis
python manage.py makemigrations --check
python manage.py migrate
python manage.py check
python manage.py createsuperuser
```

The committed `accounts/0001_initial.py` creates the custom user in the initial accounts migration. `createsuperuser` prompts for email, name, and password and creates an ADMIN account. No default administrator or password is seeded.

An existing database migrated with Django's default user requires a separately planned conversion; do not fake migrations or delete unrelated data to switch user models. This fresh project expects its first migration to use `accounts.User`.

## Tests

```bash
python manage.py test tests
```

The account tests require a reachable PostgreSQL/PostGIS server and permission to create a temporary Django test database. They cover email uniqueness/login, password hashing, role/flag constraints, inactive users, the capability matrix, object scopes, CSRF, redirect safety, profile isolation, and Admin forms/pages. Foundation/configuration tests can run without a database via `python manage.py test tests.test_foundation tests.test_configuration`.
