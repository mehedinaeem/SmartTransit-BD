# SmartTransit BD

A new Django-only IoT and computer vision public transport project for Bangladesh.

The application and its setup instructions are in [`smarttransit/`](smarttransit/README.md). There is no separate frontend or backend project and no JavaScript build toolchain.

```bash
cd smarttransit
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Set DJANGO_SECRET_KEY and POSTGRES_PASSWORD in .env to separate generated values.
python -c 'import secrets; print(secrets.token_urlsafe(64))'
python manage.py check
```

Install the native GeoDjango prerequisites listed in the [project README](smarttransit/README.md) first. Start PostgreSQL/PostGIS and Redis with the development Compose setup described in [DATABASE.md](smarttransit/docs/DATABASE.md). Django runs on the host. The project includes custom email-based accounts, session authentication, a profile page, role permissions, and infrastructure endpoints. Vehicle, seat, device, route, stop, and trip models and initial migrations are also included. See [model documentation](smarttransit/docs/MODELS.md). See [account setup](smarttransit/docs/ACCOUNTS.md) for migrations and the first administrator.

## Deploying to Render

This repository includes a Docker-based Render Blueprint ([`render.yaml`](render.yaml)) configured with `rootDir: smarttransit` so GeoDjango/PostGIS system libraries (`GDAL`, `GEOS`, `PROJ`) and Daphne ASGI WebSockets work out of the box on Render's free tier:

1. Push this repository (`main` branch) to GitHub/GitLab.
2. In the Render Dashboard, select **New → Blueprint** and connect the repository.
3. Render automatically provisions (all on the free plan):
   - `smarttransit-bd`: Docker web service (`smarttransit/Dockerfile`) running Daphne + WhiteNoise (`healthCheckPath: /api/health/`).
   - `smarttransit-db`: Managed PostgreSQL database (PostGIS extension enabled automatically on boot via [`smarttransit/scripts/render_entrypoint.sh`](smarttransit/scripts/render_entrypoint.sh)).
   - `smarttransit-redis`: Managed Key Value (Redis-compatible) instance for Django Channels WebSockets.
4. `SMARTTRANSIT_DEMO_MODE=true` is enabled in `render.yaml` so passenger and operator pages can be reviewed immediately after first deploy; set it to `false` in Render Environment settings once real accounts and fleet records are seeded.
