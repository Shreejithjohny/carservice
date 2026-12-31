"""
What a service package costs for a particular car. A Swift and a C-Class need different oil, parts and time.

Prices are kept per car model (Django admin > Service prices). `service_prices.csv` holds the starting
prices; docs/PRICES.md says where they come from. The price is fixed on the booking when it is made.
"""
import csv
from decimal import Decimal
from pathlib import Path

from django.db.models import Avg

from .models import CarModel, ServicePrice, ServiceType, Vehicle

PRICE_FILE = Path(__file__).with_name("service_prices.csv")
NOT_PRICES = ("brand", "model", "fuel", "source")


def load_starting_prices(service_types=ServiceType, car_models=CarModel, prices=ServicePrice) -> int:
    """Adds the prices from the file that are missing. A price somebody changed is never overwritten."""
    services = {s.name: s.pk for s in service_types.objects.all()}
    models = {(m.brand.name, m.name): m.pk for m in car_models.objects.select_related("brand")}
    known = set(prices.objects.values_list("service_type_id", "car_model_id", "fuel_type"))
    new = []
    with PRICE_FILE.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            model = models.get((row["brand"], row["model"]))
            for name, price in row.items():
                if model is None or name in NOT_PRICES or not price or name not in services:
                    continue
                if (services[name], model, row["fuel"]) not in known:
                    new.append(prices(service_type_id=services[name], car_model_id=model, fuel_type=row["fuel"], price=Decimal(price)))
    prices.objects.bulk_create(new)
    return len(new)


def _car_model_id(vehicle):
    """The catalogue entry of the car; older cars were typed in by hand."""
    if vehicle.car_model_id:
        return vehicle.car_model_id
    return CarModel.objects.filter(brand__name__iexact=vehicle.brand, name__iexact=vehicle.model).values_list("pk", flat=True).first()


def package_prices(vehicle, service_types) -> dict:
    """{service type id: price} for this car. Packages an electric car can't have are left out."""
    electric = vehicle.fuel_type == Vehicle.FuelType.ELECTRIC
    model_id = _car_model_id(vehicle)
    own = {
        (p.service_type_id, p.fuel_type): p.price
        for p in ServicePrice.objects.filter(car_model_id=model_id, fuel_type__in=("", vehicle.fuel_type))
    }
    # A model nobody has priced yet costs about as much as the brand's other cars
    brand = {"brand_id": vehicle.car_brand_id} if vehicle.car_brand_id else {"brand__name__iexact": vehicle.brand}
    of_brand = {
        p["service_type_id"]: p["average"].quantize(Decimal("1"))
        for p in ServicePrice.objects.filter(fuel_type="", car_model__in=CarModel.objects.filter(**brand))
        .values("service_type_id").annotate(average=Avg("price")).order_by()
    }
    return {
        s.pk: own.get((s.pk, vehicle.fuel_type)) or own.get((s.pk, "")) or of_brand.get(s.pk) or s.base_price
        for s in service_types
        if s.for_electric or not electric
    }


def package_price(vehicle, service_type):
    """The price of one package for this car, or None when the car can't have it."""
    return package_prices(vehicle, [service_type]).get(service_type.pk)
