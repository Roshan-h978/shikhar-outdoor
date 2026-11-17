"""Start the admin-managed lists with what the shop used to hard-code.

Only names that don't exist yet are added (case-insensitive), so running this on
a database that already has them changes nothing. Admins can rename or delete
any of these afterwards from Admin > Categories.
"""
from django.db import migrations

CATEGORIES = ["Men", "Women", "Unisex"]
SECTIONS = ["Jackets", "Fleece", "Base layers", "Pants", "Accessories"]


def add_defaults(apps, schema_editor):
    for model_name, names in (("Category", CATEGORIES), ("Section", SECTIONS)):
        model = apps.get_model("shop", model_name)
        for name in names:
            if not model.objects.filter(name__iexact=name).exists():
                model.objects.create(name=name)


class Migration(migrations.Migration):
    dependencies = [("shop", "0024_stored_files")]
    operations = [migrations.RunPython(add_defaults, migrations.RunPython.noop)]
