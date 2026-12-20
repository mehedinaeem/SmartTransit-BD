"""Shared Django configuration. Secrets and infrastructure come from the environment."""
import os
from pathlib import Path

from dotenv import load_dotenv

from .environment import env_bool, env_database_config, env_int, env_list, env_redis_url, env_required

BASE_DIR = Path(__file__).resolve().parent.parent.parent
# On Render, configuration comes strictly from system environment variables.
if not os.getenv("RENDER") and not env_bool("PYTHON_DOTENV_DISABLED", default=False):
    load_dotenv(BASE_DIR / ".env", override=False)

SECRET_KEY = env_required("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG", default=False)
DEMO_MODE = env_bool("SMARTTRANSIT_DEMO_MODE", default=False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "channels",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.accounts.apps.AccountsConfig",
    "apps.vehicles.apps.VehiclesConfig",
    "apps.routes.apps.RoutesConfig",
    "apps.trips.apps.TripsConfig",
    "apps.bookings.apps.BookingsConfig",
    "apps.tickets.apps.TicketsConfig",
    "apps.occupancy.apps.OccupancyConfig",
    "apps.devices.apps.DevicesConfig",
    "apps.alerts.apps.AlertsConfig",
    "apps.community.apps.CommunityConfig",
    "apps.dashboard.apps.DashboardConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.dashboard.context_processors.navigation",
            ],
        },
    },
]
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env_database_config(),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:passenger-home"
LOGOUT_REDIRECT_URL = "accounts:login"
LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

GPS_STALE_AFTER_SECONDS = env_int("GPS_STALE_AFTER_SECONDS", 120, minimum=1)
OCCUPANCY_STALE_AFTER_SECONDS = env_int("OCCUPANCY_STALE_AFTER_SECONDS", 60, minimum=1)
OCCUPANCY_MAX_PACKET_AGE_SECONDS = env_int("OCCUPANCY_MAX_PACKET_AGE_SECONDS", 300, minimum=1)
OCCUPANCY_FUTURE_TOLERANCE_SECONDS = env_int("OCCUPANCY_FUTURE_TOLERANCE_SECONDS", 30)
OCCUPANCY_MIN_CONFIDENCE = 0.70
OCCUPANCY_WS_REFRESH_SECONDS = env_int('OCCUPANCY_WS_REFRESH_SECONDS', 15, minimum=1)
GPS_FUTURE_TOLERANCE_SECONDS = env_int("GPS_FUTURE_TOLERANCE_SECONDS", 30)
GPS_MAX_PACKET_AGE_SECONDS = env_int("GPS_MAX_PACKET_AGE_SECONDS", 300, minimum=1)
VEHICLE_WS_REDIS_TIMEOUT_SECONDS = env_int("VEHICLE_WS_REDIS_TIMEOUT_SECONDS", 2, minimum=1)
VEHICLE_WS_MAX_MESSAGE_BYTES = env_int("VEHICLE_WS_MAX_MESSAGE_BYTES", 4096, minimum=1)

CORS_ALLOW_ALL_ORIGINS = False
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOWED_ORIGINS = env_list("DJANGO_CORS_ALLOWED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "SmartTransit BD API",
    "DESCRIPTION": "SmartTransit BD service health and authenticated hardware GPS ingestion.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
}

CHANNEL_LAYER_BACKEND = os.getenv("CHANNEL_LAYER_BACKEND", "redis").strip().lower()
_use_memory_channels = CHANNEL_LAYER_BACKEND == "memory" or (
    bool(os.getenv("RENDER")) and not os.getenv("REDIS_URL", "").strip()
)
if _use_memory_channels:
    REDIS_URL = os.getenv("REDIS_URL", "")
    CHANNEL_REDIS_URL = REDIS_URL
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"},
    }
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL or "memory://")
else:
    REDIS_URL = env_redis_url("REDIS_URL")
    # Both default to REDIS_URL; deployments may override these independently.
    CHANNEL_REDIS_URL = env_redis_url("CHANNEL_REDIS_URL", default=REDIS_URL)
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [CHANNEL_REDIS_URL]},
        },
    }
    CELERY_BROKER_URL = env_redis_url("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_TASK_IGNORE_RESULT = True
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("DJANGO_LOG_LEVEL", "INFO")},
}

# Browser tile requests use Esri World Street Map (no API key required, works on localhost & Render).
MAP_TILE_URL = os.getenv(
    "MAP_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
)
MAP_TILE_ATTRIBUTION = os.getenv(
    "MAP_TILE_ATTRIBUTION",
    'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; OpenStreetMap contributors',
)
