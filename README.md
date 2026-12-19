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
