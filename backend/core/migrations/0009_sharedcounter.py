"""Shared counter table (core.counters): rate-limit windows, the Steam
live-lookup cap and the catalog version, each updated with one
INSERT ... ON CONFLICT DO UPDATE ... RETURNING statement. Additive only."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0008_cache_table"),
    ]

    operations = [
        migrations.CreateModel(
            name="SharedCounter",
            fields=[
                ("key", models.CharField(max_length=200, primary_key=True, serialize=False)),
                ("n", models.BigIntegerField(default=0)),
                ("expires", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "indexes": [models.Index(fields=["expires"], name="core_counter_expires_idx")],
            },
        ),
    ]
