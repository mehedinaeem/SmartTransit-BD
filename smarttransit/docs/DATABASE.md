# PostgreSQL, PostGIS, and Redis development setup

## Scope

Django runs on the host in a Python virtual environment. `docker-compose.yml` starts only PostgreSQL/PostGIS and Redis. It does not containerize Django, create transport models, or run application migrations.

The project enables `django.contrib.gis` and uses `django.contrib.gis.db.backends.postgis` in every environment. The Python database driver is psycopg. Native GEOS/GDAL libraries must also be installed on the host as described in the project README.

## Services and persistence

| Service | Image | Host address | Persistent volume |
| --- | --- | --- | --- |
| PostgreSQL/PostGIS | `postgis/postgis:17-3.7` | `127.0.0.1:5432` | `postgres_data` mounted at `/var/lib/postgresql/data` |
| Redis | `redis:7.4-alpine` | `127.0.0.1:6379` | `redis_data` mounted at `/data`, append-only persistence enabled |

Images use explicit release-series tags rather than `latest`; these tags can receive upstream updates. Review updates before pulling. This PostGIS image currently targets amd64; check upstream image architecture support before using an ARM development machine. The PostgreSQL 17 volume path must change if upgrading to PostgreSQL 18 or newer. See the [PostGIS image documentation](https://github.com/postgis/docker-postgis).

Both published ports bind to loopback for local development. Redis is intentionally unauthenticated in this local setup. It must not be exposed on a public interface. This is not a production infrastructure configuration; the PostgreSQL image bootstrap user is an administrative development role. Production needs separately managed roles, secrets, access controls, backups, and TLS.

## 1. Prepare environment variables

Install Docker Engine or Docker Desktop and the Compose v2 plugin. Confirm the daemon is running and `docker compose version` succeeds. Run the following commands **from the `smarttransit/` directory**:

```bash
source .venv/bin/activate
# Only if .env does not exist yet; do not overwrite an existing local .env.
cp -n .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(64))'
```

Put a newly generated value in `DJANGO_SECRET_KEY`, and generate a separate value for `POSTGRES_PASSWORD`. Keep both out of version control. The example deliberately leaves them blank. Django and Compose reject a missing database password; there is no built-in password fallback.

```dotenv
DJANGO_SECRET_KEY=
DJANGO_DEBUG=True
POSTGRES_DB=smarttransit
POSTGRES_USER=smarttransit
POSTGRES_PASSWORD=
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_SSLMODE=prefer
REDIS_URL=redis://localhost:6379/0
```

Fill the secret fields before continuing. The same `.env` is read by Django and Compose; process environment variables take precedence. Database name, username, and password must agree between the application and the initialized database. Django uses `localhost`, not the Compose-only hostname `postgres`, because Django runs outside Docker.

`REDIS_URL` configures Channels and Celery by default. Optional `CHANNEL_REDIS_URL` and `CELERY_BROKER_URL` values can separate logical databases or instances. Redis logical databases do not provide independent memory, persistence, or security boundaries.

## 2. Start the services

```bash
# Validate without printing resolved secrets.
docker compose config --quiet
docker compose up -d --wait --wait-timeout 120
docker compose ps
```

On first startup, the PostGIS image initializes the database named by `POSTGRES_DB` and enables the PostGIS extension. The PostgreSQL health check waits for TCP readiness and a successful authenticated `PostGIS_Version()` query. Redis health checks use `PING`.

Initial database environment variables apply only when the PostgreSQL data directory is empty. Changing `.env` later does not rename databases, create roles, or reset stored passwords. Update credentials through PostgreSQL administration and then update `.env` to match; do not delete a volume to fix authentication problems.

## 3. Verify Django and PostGIS

```bash
python manage.py check
python manage.py check_postgis
```

`check` validates Django configuration. `check_postgis` opens Django's actual configured database connection, checks the installed PostGIS extension, calls `PostGIS_Full_Version()`, and verifies WGS84 geography, `ST_Distance`, and `ST_DWithin` with synthetic points. Distances are calculated by PostgreSQL in meters. The command is read-only, creates no tables, and exits with an error if connection or query verification fails. It requires no application migrations.

Successful output includes:

```text
Django successfully connected to PostgreSQL/PostGIS.
...
WGS84 geography, distance in meters, and radius queries verified.
```

Check Redis separately:

```bash
docker compose exec redis redis-cli ping
```

Expect `PONG`. `/api/health/` remains a Django liveness check and does not claim PostgreSQL or Redis readiness.

An optional extension check through the database container is:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT PostGIS_Full_Version();"'
```

If connecting to an existing database without PostGIS, have its administrator run `CREATE EXTENSION IF NOT EXISTS postgis;` in the target database, then rerun `check_postgis`. Do not grant an application production role superuser privileges simply to enable extensions.

## Spatial data conventions for later model stages

- Vehicle GPS samples, passenger coordinates when persistence is justified, and route stops should use WGS84 point fields: `PointField(srid=4326, geography=True, spatial_index=True)`.
- Coordinate order in `Point(longitude, latitude, srid=4326)` is longitude first. Validate latitude/longitude ranges at ingestion.
- Geography uses earth-aware distances in meters; geometry in EPSG:4326 uses angular coordinates and needs appropriate functions or transformations for distance operations.
- Keep spatial indexes and use GeoDjango `dwithin` filters to narrow candidates in PostGIS; annotate with `Distance` to return or sort distances. Do not fetch every vehicle and calculate geographic distances in Python.
- Route lines may use a separate `LineStringField`; choose its geography/geometry type according to the query requirements.
- Prefer transient passenger search coordinates unless an approved feature requires retention. Location collection needs explicit access and retention rules.

Illustrative future query only; the `Vehicle` model and `location` field are not implemented in this stage:

```python
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D

origin = Point(longitude, latitude, srid=4326)
nearby = (
    Vehicle.objects.filter(location__dwithin=(origin, D(km=radius_km)))
    .annotate(distance=Distance("location", origin))
    .order_by("distance")
)
```

These filters and annotations execute in the database. See the [GeoDjango field documentation](https://docs.djangoproject.com/en/5.2/ref/contrib/gis/model-api/) and [spatial database API](https://docs.djangoproject.com/en/5.2/ref/contrib/gis/db-api/).

## Stop, restart, and troubleshoot

```bash
docker compose logs --tail=100 postgres redis
docker compose stop
docker compose start
# Remove containers and their network, keeping named data volumes:
docker compose down
# Recreate containers using the retained data:
docker compose up -d --wait
```

Do not add `--volumes` to `down` unless intentionally deleting local data. Named volumes survive normal container replacement and shutdown, but do not replace backups. Never change PostgreSQL major versions against an existing data directory without a planned migration or restore.

- **Docker command missing / daemon unavailable:** install or start Docker with Compose v2; this repository does not install system software.
- **Port already allocated:** inspect existing listeners on 5432/6379 and resolve the conflict without terminating unrelated services.
- **Connection refused:** check service health, published ports, and `POSTGRES_HOST`; rerun `docker compose up -d --wait`.
- **Authentication failed:** compare `.env` with the credentials originally used to initialize the volume.
- **Extension/function missing:** confirm the target database has PostGIS, not merely that its server has PostGIS packages installed.
- **GEOS/GDAL import error:** install the host native GeoDjango prerequisites; libraries inside the database container do not supply Django's host libraries.

The custom user model and `accounts/0001_initial.py` are now defined. After verifying PostGIS, run `python manage.py migrate` to apply the initial account and built-in Django migrations, then `python manage.py createsuperuser`. See [ACCOUNTS.md](ACCOUNTS.md).
