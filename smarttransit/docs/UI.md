# Django Template UI foundation

## Scope

This stage supplies shared layouts, reusable partials, design tokens, and browser interactions. The foundation itself adds no dashboard pages or JavaScript build system. The [passenger home](PASSENGER_HOME.md) now uses it at `/app/` with permission-based [nearby search](NEARBY_VEHICLES.md). The live map uses real GPS; booking and ticket pages remain future work. Existing login/profile content uses the shared assets; the profile no longer duplicates its old header inside the passenger shell.

All browser libraries are versioned, prebuilt files served through Django static files. No Node.js or npm installation/build is required. Bootstrap owns dropdowns, the responsive offcanvas sidebar, modals, and toasts. Alpine owns small local navigation-group/message state. HTMX supports future HTML fragment requests. Vanilla JavaScript supplies lifecycle, notification, and CSRF wiring.

## Layouts and blocks

| Template | Purpose |
| --- | --- |
| `base/base.html` | Document, local CSS/scripts, CSRF metadata, skip link, shared modal/toasts, request indicator |
| `base/passenger_base.html` | Mobile-first content shell, navbar, mobile bottom navigation |
| `base/operator_base.html` | Desktop-first operations shell with persistent navigation; offcanvas below 992px |

Use `title`, `page_header`, `content`, `extra_css`, and `extra_js` blocks in page templates. The document also exposes `body_class` and `layout` for genuinely different shells. Layouts provide exactly one `main#main-content`; child content must not create another main landmark or repeat shared component IDs.

```django
{% extends "base/passenger_base.html" %}
{% block title %}Page title | SmartTransit BD{% endblock %}
{% block page_header %}<h1 class="h4">Page title</h1>{% endblock %}
{% block content %}
  {% include "partials/empty_state.html" %}
{% endblock %}
```

`passenger/base.html` and `operator/base.html` remain compatibility aliases. The standalone base continues to support the existing login screen. It does not introduce a public landing page.

## Navigation

`apps.dashboard.context_processors.navigation` supplies `brand_url`, `passenger_navigation`, `operator_navigation`, and `operator_management_navigation`. Items have `label`, `icon`, optional `url`, and optional `active` fields. Items without a URL carry `notice_title` and `notice_message` for an availability button. URLs must come from trusted server-side route resolution, not untrusted user-supplied links. Views can supply their own lists when pages are introduced.

Passenger navigation has Home, Routes, Live, Tickets, and Profile. Home, Live, and Profile link to implemented pages; the remaining destinations open availability notices rather than broken links. The [live page](LIVE_TRACKING.md) uses real database snapshots and WebSocket telemetry. Operator navigation retains Profile and, for ADMIN, Django Admin. Labels are escaped and active links use `aria-current="page"`. The account menu uses session-aware profile/sign-in links and a POST/CSRF sign-out form.

The passenger bottom navigation appears below 768px and reserves safe-area/content space. Operator navigation uses a 240px desktop rail at 992px and above; smaller screens use Bootstrap offcanvas with keyboard dismissal and focus trapping. Navigation visibility does not enforce authorization: each future operator view must use the role/capability helpers documented in [ACCOUNTS.md](ACCOUNTS.md).

## Partials

| Partial | Inputs / behavior |
| --- | --- |
| `partials/navbar.html` | `shell="passenger"` or `shell="operator"`; shared branding and account menu |
| `partials/sidebar.html` | Operator and management navigation lists; an Alpine-expandable administration group |
| `partials/mobile_navigation.html` | Passenger navigation list for smaller screens |
| `partials/navigation_links.html` | `nav_items` list; active-state and icon rendering |
| `partials/icon.html` | `name`, optional `icon_class`; local authored SVG symbols |
| `partials/alerts.html` | Django messages, escaped text, severity mapping, dismiss action |
| `partials/toast.html` | Shared notification container/template; include once through the base |
| `partials/modal.html` | `modal_id`, `modal_title`, optional `modal_description` or trusted `modal_body_template` |
| `partials/empty_state.html` | Optional `title`, `description`, `icon`, `action_url` and `action_label` |
| `partials/loading_state.html` | Optional `label`; announced status and CSS spinner |

An empty state defaults to “No data available.” It renders an action only when both URL and label exist. Modal body template paths must be trusted server-side choices. Additional modal instances need distinct `modal_id` values; the base already includes `app-modal` with `app-modal-body` as a future fragment target.

## Browser API and HTMX

`static/js/app.js` exposes:

```javascript
SmartTransit.toast("Your changes were saved.", { level: "success" });
SmartTransit.openModal({ title: "Details", message: "Plain text content." });
```

Toast levels are `info`, `success`, `warning`, and `danger`. Text is inserted using `textContent`; do not pass HTML expecting it to execute. At most three toasts are retained. Danger messages remain until dismissed; other levels close after six seconds. Toast cleanup waits for Bootstrap transition callbacks before disposing instances.

`app:toast` and `app:modal` bubbling DOM events expose the same interfaces, including for Alpine `$dispatch` and future HTMX `HX-Trigger` responses. Bootstrap handles modal focus trapping/Escape; programmatic dialogs restore trigger focus when closed. CSS controls transitions, with no animation framework.

HTMX requests are opt-in; ordinary links and forms retain standard Django behavior. The document config disables evaluated HTMX expressions and response script execution, restricts requests to the same origin, and disables history caching of private page content. Use `app.js` event handlers rather than `hx-on` evaluated expressions.

For unsafe same-origin requests, `htmx:configRequest` reads the masked token from `meta[name="csrf-token"]` and sets `X-CSRFToken`. This works with the project's HttpOnly CSRF cookie. Cross-origin requests never receive that header from this handler. Keep Django CSRF middleware and form `{% csrf_token %}` tags enabled.

The shared loading indicator and target `aria-busy` state follow real request lifecycle events, including concurrent requests; they do not simulate activity. HTMX network/response errors produce plain-text notifications. Views should return HTML fragments for partial requests and retain server-side permission checks. Never include untrusted scripts in a fragment or enable blanket HTML trust to make an interaction work.

## Visual and accessibility rules

`static/css/app.css` defines the requested navy, blue, surface/background, text, and semantic colors as `--st-*` tokens. Bootstrap button and base variables are aligned with those tokens. The design uses system fonts, compact spacing, small radii, thin borders, and restrained shadows. There are no gradients, glass panels, decorative blobs, emoji, or invented operational values.

Layouts include a skip link, main landmark, visible keyboard focus, explicit button names, current-page markers, live feedback regions, and safe mobile bottom spacing. Colors are paired with text/structure rather than being the only status signal. Interactive controls generally reserve at least 44px; dialogs use Bootstrap's focus management. `prefers-reduced-motion` removes animation/transitions. Loading remains understandable from its text even without spinner motion.

`static/css/nojs.css`, loaded only by `noscript`, keeps operator navigation and account actions visible and leaves notifications readable when enhancements are unavailable. Do not hide primary content behind `x-cloak`.

## Assets and validation

Vendored versions and licenses are recorded in `static/vendor/manifest.json` and [the vendor notes](../static/vendor/README.md). Django's `collectstatic` handles these assets in production; a static-file server must serve `STATIC_ROOT`. No runtime CDN or external font request is required.

Run database-free checks:

```bash
python manage.py check
python manage.py test tests.test_ui_foundation tests.test_foundation tests.test_configuration tests.test_model_validation tests.test_gps_validation
```

Template tests cover local asset integrity/discovery, dependency order, unique IDs/landmarks, extension blocks, route-aware navigation, CSRF sign-out, message escaping, and reusable states. Browser validation should cover passenger widths 320/390/768px, operator widths 390/1440px, keyboard/focus behavior, rapid toast creation, reduced motion, same-origin CSRF headers, concurrent loading states, and the no-JavaScript navigation fallback. This stage was checked against temporary local component fixtures; no preview or full-page routes were added to the Django URL configuration.
