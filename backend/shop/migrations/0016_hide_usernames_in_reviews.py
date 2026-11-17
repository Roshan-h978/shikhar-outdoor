from django.db import migrations


def hide_usernames(apps, schema_editor):
    """Reviews used to fall back to the username, which is often the email's local part."""
    Review = apps.get_model("shop", "Review")
    for review in Review.objects.select_related("user"):
        if review.author.lower() == review.user.username.lower():
            review.author = review.user.first_name.strip()[:100] or "Verified customer"
            review.save(update_fields=["author"])


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0015_security_hardening"),
    ]

    operations = [
        migrations.RunPython(hide_usernames, migrations.RunPython.noop),
    ]
