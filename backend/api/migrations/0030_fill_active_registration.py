from django.db import migrations
from django.db.models import F


def fill(apps, schema_editor):
    vehicles = apps.get_model("api", "Vehicle").objects.using(schema_editor.connection.alias)
    vehicles.filter(active_registration=None, deleted_at=None).update(active_registration=F("registration_number"))


class Migration(migrations.Migration):
    dependencies = [("api", "0029_reliability")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
