from django.db import migrations
from django.db.models import Avg


def only_real_ratings(apps, schema_editor):
    """Service centers started with an invented score (4.8). Keep only averages of real reviews."""
    ServiceCenter = apps.get_model("api", "ServiceCenter")
    ServiceReview = apps.get_model("api", "ServiceReview")
    averages = dict(
        ServiceReview.objects.exclude(service_center=None).order_by().values_list("service_center").annotate(avg=Avg("center_rating"))
    )
    for center in ServiceCenter.objects.all():
        average = averages.get(center.pk)
        ServiceCenter.objects.filter(pk=center.pk).update(rating=None if average is None else round(average, 1))


class Migration(migrations.Migration):

    dependencies = [("api", "0031_consent_reminders_less_data")]

    operations = [migrations.RunPython(only_real_ratings, migrations.RunPython.noop)]
