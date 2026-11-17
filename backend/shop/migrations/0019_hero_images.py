from django.db import migrations, models


def move_hero_image(apps, schema_editor):
    SiteSettings = apps.get_model("shop", "SiteSettings")
    HeroImage = apps.get_model("shop", "HeroImage")
    for site in SiteSettings.objects.exclude(hero_image=""):
        if site.hero_image:
            HeroImage.objects.create(image=site.hero_image.name)


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0018_site_settings"),
    ]

    operations = [
        migrations.CreateModel(
            name="HeroImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("image", models.ImageField(upload_to="site/")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["created_at", "id"]},
        ),
        migrations.RunPython(move_hero_image, migrations.RunPython.noop),
        migrations.DeleteModel(name="SiteSettings"),
    ]
