"""Price history survives offer changes: PriceSnapshot gets its own product FK
(backfilled from the offer) and the offer FK becomes nullable SET_NULL, so a
pruned / replaced Torob listing no longer deletes the history of its product."""
import django.db.models.deletion
from django.db import migrations, models


def backfill_product(apps, schema_editor):
    PriceSnapshot = apps.get_model("core", "PriceSnapshot")
    Offer = apps.get_model("core", "Offer")
    product_of = dict(Offer.objects.exclude(product_id=None).values_list("id", "product_id"))
    batch = []
    for snap in PriceSnapshot.objects.filter(product_id=None).exclude(offer_id=None).only("id", "offer_id").iterator():
        pid = product_of.get(snap.offer_id)
        if pid is not None:
            snap.product_id = pid
            batch.append(snap)
        if len(batch) >= 1000:
            PriceSnapshot.objects.bulk_update(batch, ["product"])
            batch = []
    if batch:
        PriceSnapshot.objects.bulk_update(batch, ["product"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_cpu_igpu"),
    ]

    operations = [
        migrations.AddField(
            model_name="pricesnapshot",
            name="product",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name="snapshots", to="core.product",
            ),
        ),
        migrations.AlterField(
            model_name="pricesnapshot",
            name="offer",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="snapshots", to="core.offer",
            ),
        ),
        migrations.AddIndex(
            model_name="pricesnapshot",
            index=models.Index(fields=["product", "taken_at"], name="core_snap_product_taken_idx"),
        ),
        migrations.RunPython(backfill_product, migrations.RunPython.noop),
    ]
