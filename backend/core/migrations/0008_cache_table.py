"""Create the shared cache table (settings.CACHES["default"] = DatabaseCache).

`createcachetable` is idempotent, so running it here AND in compose's start
command is harmless; having it in a migration means every database that is
migrated (the dev DB, the pytest test DB, production) gets the table."""
from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


def drop_cache_table(apps, schema_editor):
    from django.conf import settings

    qn = schema_editor.connection.ops.quote_name
    for conf in settings.CACHES.values():
        if conf.get("BACKEND", "").endswith("DatabaseCache"):
            schema_editor.execute(f"DROP TABLE IF EXISTS {qn(conf['LOCATION'])}")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_pricesnapshot_product"),
    ]

    operations = [
        migrations.RunPython(create_cache_table, drop_cache_table),
    ]
