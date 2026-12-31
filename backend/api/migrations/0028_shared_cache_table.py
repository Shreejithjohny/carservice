from django.core.management import call_command
from django.db import migrations


def create_table(apps, schema_editor):
    # Does nothing if the table is already there. The name must match CACHES in config/settings.py
    call_command("createcachetable", "doorstep_cache", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    dependencies = [("api", "0027_price_limits")]

    operations = [migrations.RunPython(create_table, migrations.RunPython.noop)]
