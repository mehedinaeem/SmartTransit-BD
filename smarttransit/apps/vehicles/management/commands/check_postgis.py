"""Read-only verification using Django's configured GeoDjango connection."""
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections


class Command(BaseCommand):
    help = "Verify PostgreSQL, the PostGIS extension, and server-side geographic queries."

    def add_arguments(self, parser):
        parser.add_argument("--database", default="default", choices=list(connections))

    def handle(self, *args, **options):
        connection = connections[options["database"]]
        if connection.settings_dict["ENGINE"] != "django.contrib.gis.db.backends.postgis":
            raise CommandError("The selected database must use the GeoDjango PostGIS backend.")

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
                extension = cursor.fetchone()
                if extension is None:
                    raise CommandError(
                        "PostgreSQL is reachable but PostGIS is not enabled in this database. "
                        "See docs/DATABASE.md."
                    )
                cursor.execute("SELECT PostGIS_Full_Version()")
                version = cursor.fetchone()[0]
                # Synthetic WGS84 points only; no domain tables or data are created.
                # Geography casts make the radius and distance units meters.
                cursor.execute(
                    """
                    WITH points AS (
                        SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography AS a,
                               ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography AS b
                    )
                    SELECT ST_Distance(a, b), ST_DWithin(a, b, %s),
                           ST_DWithin(a, b, %s), ST_SRID(a::geometry)
                    FROM points
                    """,
                    [90.4093, 24.7441, 90.4103, 24.7441, 1000, 1],
                )
                distance, within_km, within_meter, srid = cursor.fetchone()
                if not (0 < distance < 1000 and within_km and not within_meter and srid == 4326):
                    raise CommandError("PostGIS geographic distance/radius verification failed.")
        except DatabaseError:
            # Avoid printing connection strings or credentials in shared logs.
            raise CommandError(
                "PostGIS verification failed: connection or spatial query unsuccessful. "
                "Check service health, credentials, database name, and extension setup "
                "in docs/DATABASE.md."
            ) from None
        finally:
            connection.close()

        self.stdout.write(self.style.SUCCESS("Django successfully connected to PostgreSQL/PostGIS."))
        self.stdout.write(version)
        self.stdout.write(
            self.style.SUCCESS("WGS84 geography, distance in meters, and radius queries verified.")
        )
