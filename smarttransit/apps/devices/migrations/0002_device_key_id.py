"""Backfill a different public credential selector for each existing device."""
import uuid

from django.db import migrations, models


def populate_key_ids(apps, schema_editor):
    Device = apps.get_model("devices", "Device")
    database = schema_editor.connection.alias
    for pk in Device.objects.using(database).filter(key_id__isnull=True).values_list("pk", flat=True).iterator():
        Device.objects.using(database).filter(pk=pk, key_id__isnull=True).update(key_id=uuid.uuid4())


class Migration(migrations.Migration):
    dependencies = [("devices", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="device", name="key_id",
            field=models.UUIDField(null=True, unique=True, editable=False),
        ),
        migrations.RunPython(populate_key_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="device", name="key_id",
            field=models.UUIDField(default=uuid.uuid4, unique=True, editable=False),
        ),
    ]
