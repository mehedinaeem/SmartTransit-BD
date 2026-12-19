# SmartTransit BD

A new Django-only IoT and computer vision public transport project for Bangladesh.

The application and its setup instructions are in [`smarttransit/`](smarttransit/README.md). There is no separate frontend or backend project and no JavaScript build toolchain.

```bash
cd smarttransit
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py check
```

Install the native GeoDjango prerequisites listed in the [project README](smarttransit/README.md) first. PostgreSQL/PostGIS and Redis are configured but not provisioned by this scaffold. Only the project foundation and empty apps are included.
