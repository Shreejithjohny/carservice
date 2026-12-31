from django.db import migrations

from api.pricing import load_starting_prices


# What the prices cover, said clearly. Only the sample texts nobody has edited are replaced
DESCRIPTIONS = {
    "Comprehensive multi-point vehicle inspection, fluid top-ups, air filter cleaning, and safety checks.":
        "Engine oil and oil filter change (not for electric cars), air filter cleaning, fluid top-ups, and a multi-point safety inspection.",
    "Battery health testing, terminal cleaning, voltage test, and doorstep replacement.":
        "A new 12V battery fitted at your doorstep, with terminal cleaning and a charging test.",
}


def add_prices(apps, schema_editor):
    """Prices for the cars already in the catalogue. A new, empty site gets them from seed_service_data."""
    ServiceType = apps.get_model("api", "ServiceType")
    ServiceType.objects.filter(name__in=("Oil Change", "Engine Service")).update(for_electric=False)
    for old, new in DESCRIPTIONS.items():
        ServiceType.objects.filter(description=old).update(description=new)
    load_starting_prices(ServiceType, apps.get_model("api", "CarModel"), apps.get_model("api", "ServicePrice"))


class Migration(migrations.Migration):

    dependencies = [("api", "0033_price_per_car")]

    operations = [migrations.RunPython(add_prices, migrations.RunPython.noop)]
