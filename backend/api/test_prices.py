"""A package costs what it costs for that car, and stays at that price once booked."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.utils import timezone

from api.invoice_service import generate_invoice_for_booking
from api.models import BookingStatus, CarBrand, CarModel, Coupon, ServiceBooking, ServicePrice, ServiceType, Vehicle
from api.pricing import load_starting_prices, package_price
from api.test_security import SecurityTestCase


class PricePerCarTests(SecurityTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        call_command("seed_vehicle_catalog", stdout=StringIO())
        call_command("seed_service_data", stdout=StringIO())

    def car(self, brand, model, fuel="Petrol", owner=None, **extra):
        found = CarModel.objects.filter(brand__name=brand, name=model).first()
        number = f"KA05PR{Vehicle.all_objects.count():04d}"
        return Vehicle.objects.create(
            customer=owner or self.owner, brand=brand, model=model, car_model=found, car_brand=found and found.brand,
            fuel_type=fuel, registration_number=number, **extra,
        )

    def price(self, car, name):
        return package_price(car, ServiceType.objects.get(name=name))

    def book(self, car, name="General Service", **extra):
        body = {
            "vehicle": car.pk, "service_type": ServiceType.objects.get(name=name).pk, "service_center": self.center.pk,
            "pickup_address": "12 Test Road", "contact_phone": "9845000009",
            "preferred_date": (timezone.localdate() + timedelta(days=3)).isoformat(), "preferred_time": "09:00:00", **extra,
        }
        return self.as_user(self.owner).post("/api/bookings/", body, format="json")

    def test_every_model_in_the_catalogue_has_its_own_prices(self):
        for model in CarModel.objects.select_related("brand"):
            self.assertTrue(ServicePrice.objects.filter(car_model=model, service_type__name="General Service").exists(), str(model))

    def test_a_mercedes_costs_more_than_a_maruti(self):
        swift, benz = self.car("Maruti Suzuki", "Swift"), self.car("Mercedes-Benz", "C-Class")
        self.assertEqual((self.price(swift, "General Service"), self.price(benz, "General Service")), (Decimal("3319"), Decimal("17291")))
        for service in ServiceType.objects.filter(name__in=[
            "Oil Change", "General Service", "Engine Service", "AC Service", "Brake Service", "Battery Service", "Tyre Service", "Full Inspection",
        ]):
            self.assertLess(package_price(swift, service), package_price(benz, service), service.name)

    def test_electric_cars_have_no_oil_change(self):
        nexon_ev, nexon = self.car("Tata", "Nexon", "Electric"), self.car("Tata", "Nexon")
        self.assertIsNone(self.price(nexon_ev, "Oil Change"))
        self.assertLess(self.price(nexon_ev, "General Service"), self.price(nexon, "General Service"))
        names = [s["name"] for s in self.as_user(self.owner).get(f"/api/service-types/?vehicle={nexon_ev.pk}").data]
        self.assertNotIn("Oil Change", names)
        self.assertNotIn("Engine Service", names)
        self.assertIn("AC Service", names)
        self.assertEqual(self.book(nexon_ev, "Oil Change").status_code, 400)

    def test_cars_without_a_price_of_their_own(self):
        typed = self.car("maruti suzuki", "swift")  # typed by hand, no catalogue entry
        self.assertEqual(self.price(typed, "General Service"), Decimal("3319"))
        new = CarModel.objects.create(brand=CarBrand.objects.get(name="Mercedes-Benz"), name="S-Class")
        self.assertGreater(self.price(self.car("Mercedes-Benz", new.name), "General Service"), 17000)  # like the brand's others
        self.assertEqual(self.price(self.car("Lada", "Niva"), "General Service"), Decimal("2999"))  # the package's general price

    def test_only_your_own_car_can_be_priced(self):
        car = self.car("Audi", "A4")
        url = f"/api/service-types/?vehicle={car.pk}"
        self.assertEqual(self.as_user(self.owner).get(url).status_code, 200)
        self.assertEqual(self.as_user(self.stranger).get(url).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.as_user(self.owner).get("/api/service-types/?vehicle=x").status_code, 404)

    def test_the_booked_price_is_the_invoiced_price(self):
        car = self.car("Mercedes-Benz", "C-Class")
        res = self.book(car, estimated_cost=1, package_price=1)  # a price sent along is ignored
        self.assertEqual(res.status_code, 201, res.data)
        booking = ServiceBooking.objects.get(vehicle=car)
        self.assertEqual((booking.package_price, booking.estimated_cost), (Decimal("17291"), Decimal("17291")))
        ServicePrice.objects.update(price=99999)
        ServiceType.objects.update(base_price=99999)
        booking.status = BookingStatus.COMPLETED
        booking.save()
        invoice = generate_invoice_for_booking(booking)
        self.assertEqual((invoice.subtotal, invoice.grand_total), (Decimal("17291"), Decimal("20403.38")))

    def test_a_coupon_is_worked_out_on_the_cars_price(self):
        Coupon.objects.create(code="TEN", discount_type=Coupon.DiscountType.PERCENT, value=10)
        car = self.car("Maruti Suzuki", "Swift")
        body = {"code": "TEN", "service_type": ServiceType.objects.get(name="General Service").pk}
        self.assertEqual(self.as_user(self.owner).post("/api/coupons/check/", {**body, "vehicle": car.pk}, format="json").data["discount"], Decimal("331.90"))
        self.assertEqual(self.as_user(self.stranger).post("/api/coupons/check/", {**body, "vehicle": car.pk}, format="json").status_code, 400)

    def test_loading_again_keeps_changed_prices(self):
        price = ServicePrice.objects.first()
        ServicePrice.objects.filter(pk=price.pk).update(price=1234)
        self.assertEqual(load_starting_prices(), 0)
        price.refresh_from_db()
        self.assertEqual(price.price, 1234)
