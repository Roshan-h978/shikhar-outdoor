from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0013_chatsession_chatmessage"),
    ]

    operations = [
        migrations.AlterModelOptions(name="product", options={"ordering": ["-id"]}),
        migrations.AddField(model_name="product", name="altitude_rating", field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name="product", name="sizes", field=models.CharField(blank=True, default="", help_text="Comma separated, e.g. S,M,L,XL", max_length=120)),
        migrations.AddField(model_name="product", name="colors", field=models.CharField(blank=True, default="", help_text="Comma separated colour names", max_length=200)),
        migrations.AddField(model_name="product", name="features", field=models.TextField(blank=True, default="", help_text="One detail per line")),
        migrations.AddField(model_name="product", name="created_at", field=models.DateTimeField(auto_now_add=True, null=True)),
        migrations.AlterModelOptions(name="order", options={"ordering": ["-created_at"]}),
        migrations.AddField(model_name="order", name="shipping_fee", field=models.DecimalField(decimal_places=2, default=0, max_digits=10)),
        migrations.AddField(model_name="order", name="total", field=models.DecimalField(decimal_places=2, default=0, max_digits=12)),
        migrations.AddField(model_name="order", name="full_name", field=models.CharField(blank=True, default="", max_length=120)),
        migrations.AddField(model_name="order", name="phone", field=models.CharField(blank=True, default="", max_length=30)),
        migrations.AddField(model_name="order", name="address", field=models.CharField(blank=True, default="", max_length=255)),
        migrations.AddField(model_name="order", name="city", field=models.CharField(blank=True, default="", max_length=100)),
        migrations.AddField(model_name="order", name="note", field=models.CharField(blank=True, default="", max_length=300)),
        migrations.AddField(model_name="order", name="payment_method", field=models.CharField(default="Cash on delivery", max_length=40)),
        migrations.CreateModel(
            name="Look",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=120)),
                ("intro", models.CharField(blank=True, default="", max_length=255)),
                ("photo", models.ImageField(blank=True, null=True, upload_to="looks/")),
                ("pieces", models.JSONField(blank=True, default=list)),
                ("order", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["order", "-created_at"]},
        ),
    ]
