"""Every price snapshot carries its product (0007 added the column). Rows
written before that may still have product NULL while their offer exists:
copy the offer's product into them, so the part-page history can read
`product_id = <id>` alone (an index range scan) without the old
`product IS NULL AND offer.product = <id>` fallback. Data only; the reverse
is a no-op (the copied values are correct either way)."""
from django.db import migrations
from django.db.models import OuterRef, Subquery


def backfill(apps, schema_editor):
    PriceSnapshot = apps.get_model("core", "PriceSnapshot")
    Offer = apps.get_model("core", "Offer")
    (
        PriceSnapshot.objects
        .filter(product__isnull=True, offer__isnull=False, offer__product__isnull=False)
        .update(product_id=Subquery(Offer.objects.filter(pk=OuterRef("offer_id")).values("product_id")[:1]))
    )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0009_sharedcounter"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
