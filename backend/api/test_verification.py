"""
Release verification: one test class per promise. 401 without a sign-in, 403 for the wrong role, 400 for
bad input, roles can't be chosen, records of others stay closed, and request limits answer 429.
(test_security.py goes deeper into single attacks; this file is the list to check before a release.)
"""
from unittest import mock

from django.core.cache import caches
from django.test import Client, override_settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from api.models import BookingStatus, Invoice, Notification, RepairRequest, User, UserRole, Vehicle
from api.test_security import PASSWORD, SecurityTestCase

ADMIN_READS = [
    "/api/service-center/bookings/", "/api/service-center/analytics/", "/api/service-center/employees/", "/api/staff/",
    "/api/admin/dashboard-stats/", "/api/admin/cost-model/",
]


class SignInNeeded401Tests(SecurityTestCase):
    def test_private_addresses_answer_401(self):
        urls = [
            *ADMIN_READS, "/api/auth/me/", "/api/auth/my-data/", "/api/vehicles/", "/api/bookings/", "/api/invoices/",
            "/api/notifications/", "/api/reminders/", "/api/driver/pickups/", "/api/mechanic/jobs/",
            f"/api/bookings/{self.booking.pk}/", f"/api/vehicles/{self.vehicle.pk}/",
        ]
        for url in urls:
            self.assertEqual(APIClient().get(url).status_code, 401, url)
        self.assertEqual(APIClient().post("/api/auth/delete-account/", {"password": PASSWORD}).status_code, 401)

    def test_made_up_and_tampered_tokens_answer_401(self):
        token = self.sign_in()[1].data["access"]
        head, body, signature = token.split(".")
        for bad in ("abc", f"{head}.{body}.", f"{head}.{body}.{signature[::-1]}", f"{head}.{body[:-4]}AAAA.{signature}"):
            self.assertEqual(self.me(bad), 401)
        self.assertEqual(self.me(token), 200)


class WrongRole403Tests(SecurityTestCase):
    def test_everyone_but_admins_gets_403_on_admin_addresses(self):
        writes = [
            ("post", "/api/staff/"), ("patch", f"/api/staff/{self.driver.pk}/"), ("post", "/api/admin/cost-model/train/"),
            ("patch", f"/api/service-center/bookings/{self.booking.pk}/"), ("post", "/api/payments/1/refund/"),
            ("post", "/api/car-brands/"),
        ]
        for person in (self.owner, self.driver, self.mechanic):
            for method, url in [*(("get", u) for u in ADMIN_READS), *writes]:
                res = getattr(self.as_user(person), method)(url, {}, format="json")
                self.assertEqual(res.status_code, 403, f"{person.username}: {method} {url}")
        self.assertEqual(self.as_user(self.admin).get(ADMIN_READS[0]).status_code, 200)

    def test_customers_cannot_use_staff_addresses(self):
        for method, url in (
            ("get", "/api/driver/pickups/"), ("get", "/api/mechanic/jobs/"), ("post", "/api/repair-requests/"), ("post", "/api/inspections/"),
        ):
            res = getattr(self.as_user(self.owner), method)(url, {"booking": self.booking.pk}, format="json")
            self.assertEqual(res.status_code, 403, url)

    def test_the_django_admin_site_refuses_customers(self):
        site = Client()
        site.force_login(self.owner, backend="django.contrib.auth.backends.ModelBackend")
        res = site.get("/django-admin/api/user/", secure=True)
        self.assertEqual(res.status_code, 302)
        self.assertIn("/django-admin/login/", res["Location"])


class BadInput400Tests(SecurityTestCase):
    def test_invalid_and_negative_values_answer_400(self):
        owner, mechanic = self.as_user(self.owner), self.as_user(self.mechanic)
        car = {"brand": "Tata", "model": "Punch", "registration_number": "KA01ZZ9999", "year": 2022}
        repair = {"booking": self.booking.pk, "issue_title": "Pads", "description": "Worn", "additional_cost": 500}
        estimate = {"vehicle": self.vehicle.pk, "issue_description": "Brakes squeal"}
        cases = [
            (owner, "/api/vehicles/", {**car, "year": -5}),
            (owner, "/api/vehicles/", {**car, "odometer_km": -1}),
            (owner, "/api/vehicles/", {**car, "registration_number": "  "}),
            (owner, "/api/bookings/", {}),
            (owner, "/api/bookings/", {"vehicle": self.vehicle.pk, "service_type": -1}),
            (owner, "/api/repair-cost/estimate/", {**estimate, "estimated_labor_hours": -2}),
            (owner, "/api/repair-cost/estimate/", {**estimate, "severity": "HUGE"}),
            (mechanic, "/api/repair-requests/", {**repair, "additional_cost": -500}),
            (mechanic, "/api/repair-requests/", {**repair, "estimated_extra_hours": -1}),
            (APIClient(), "/api/auth/register/", {"name": "A", "email": "not-an-email", "password": "x"}),
        ]
        for client, url, body in cases:
            self.assertEqual(client.post(url, body, format="json").status_code, 400, f"{url} {body}")
        broken = owner.generic("POST", "/api/vehicles/", "{not json", content_type="application/json")
        self.assertEqual(broken.status_code, 400)
        self.assertEqual(Vehicle.objects.count(), 1)
        self.assertEqual(RepairRequest.objects.count(), 0)


class RoleSpoofingTests(SecurityTestCase):
    def test_nobody_can_give_themselves_a_role(self):
        extra = {"role": "ADMIN", "is_staff": True, "is_superuser": True, "is_verified": False, "email": "new@example.com"}
        client = self.as_user(self.owner)
        res = client.patch("/api/auth/me/", {**extra, "service_reminders": False}, format="json")
        self.assertEqual(res.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(
            (self.owner.role, self.owner.is_staff, self.owner.is_superuser, self.owner.is_verified, self.owner.email, self.owner.service_reminders),
            (UserRole.CUSTOMER, False, False, True, "owner@example.com", False),
        )

    def test_the_role_sent_when_signing_in_gives_no_rights(self):
        res = APIClient().post("/api/auth/login/", {"identifier": "owner@example.com", "password": PASSWORD, "role": "ADMIN"}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertNotIn("access", res.data)

    def test_a_record_cannot_be_created_for_someone_else(self):
        body = {"customer": self.owner.pk, "brand": "Tata", "model": "Punch", "registration_number": "KA01ZZ9999", "year": 2022}
        res = self.as_user(self.stranger).post("/api/vehicles/", body, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Vehicle.objects.get(pk=res.data["id"]).customer, self.stranger)


class OtherPeoplesRecordsTests(SecurityTestCase):
    @override_settings(PAYMENT_GATEWAY="mock")  # with payments off, paying answers 503 before it looks at the invoice
    def test_reading_changing_and_deleting_by_id_fails(self):
        invoice = Invoice.objects.create(booking=self.booking, customer=self.owner, vehicle=self.vehicle, grand_total=1)
        alert = Notification.objects.create(user=self.owner, title="Private")
        b, v = self.booking.pk, self.vehicle.pk
        calls = [
            ("get", f"/api/bookings/{b}/", {}), ("patch", f"/api/bookings/{b}/", {"status": "Cancelled"}), ("delete", f"/api/bookings/{b}/", {}),
            ("get", f"/api/bookings/{self.booking.booking_reference}/", {}), ("get", f"/api/bookings/{b}/tracking/", {}),
            ("get", f"/api/vehicles/{v}/", {}), ("patch", f"/api/vehicles/{v}/", {"nickname": "Mine"}), ("delete", f"/api/vehicles/{v}/", {}),
            ("get", f"/api/invoices/{invoice.pk}/", {}), ("post", f"/api/invoices/{invoice.pk}/pay/", {"method": "UPI", "upi_id": "a@okbank"}),
            ("patch", f"/api/notifications/{alert.pk}/read/", {}),
            ("post", "/api/bookings/", {"vehicle": v, "service_type": self.package.pk, "service_center": self.center.pk,
                                        "pickup_address": "x", "contact_phone": "9845000009"}),
            ("post", "/api/repair-cost/estimate/", {"vehicle": v, "issue_description": "Brakes squeal"}),
        ]
        for method, url, body in calls:
            res = getattr(self.as_user(self.stranger), method)(url, body, format="json")
            self.assertIn(res.status_code, (400, 403, 404), f"{method} {url}")
            self.assertNotIn("KA01AA0001", res.content.decode())
        self.booking.refresh_from_db()
        self.vehicle.refresh_from_db()
        self.assertEqual((self.booking.status, self.booking.deleted_at), (BookingStatus.IN_SERVICE, None))
        self.assertNotEqual(self.vehicle.nickname, "Mine")
        self.assertIsNone(self.vehicle.deleted_at)
        self.assertFalse(Notification.objects.get(pk=alert.pk).is_read)
        for url in ("/api/bookings/", "/api/vehicles/", "/api/invoices/", "/api/notifications/"):
            self.assertEqual(self.as_user(self.stranger).get(url).data, [], url)


class RequestLimit429Tests(SecurityTestCase):
    def setUp(self):
        super().setUp()
        caches["default"].clear()  # requests counted by other tests
        caches["local"].clear()

    def limits(self, **rates):
        everything = dict.fromkeys(("anon", "user", "sign_in", "register", "handover_code", "location", "heavy", "train"))
        return mock.patch.object(SimpleRateThrottle, "THROTTLE_RATES", {**everything, **rates})

    def codes(self, client, method, url, tries, body=None):
        return [getattr(client, method)(url, body or {}, format="json").status_code for _ in range(tries)]

    def test_each_limited_action_answers_429(self):
        owner = self.as_user(self.owner)
        with self.limits(register="2/min", heavy="2/min", location="2/min", sign_in="2/min"):
            self.assertEqual(self.codes(APIClient(), "post", "/api/auth/register/", 3), [400, 400, 429])
            self.assertEqual(self.codes(owner, "get", "/api/auth/my-data/", 3), [200, 200, 429])
            self.assertEqual(self.codes(owner, "get", "/api/location/search/?q=a", 3)[-1], 429)
            self.assertEqual(self.codes(owner, "post", "/api/auth/delete-account/", 3, {"password": "wrong"}), [400, 400, 429])
            self.assertTrue(User.objects.filter(pk=self.owner.pk, is_active=True).exists())

    def test_the_general_limits_answer_429_and_say_when_to_retry(self):
        with self.limits(user="3/min", anon="3/min"):
            self.assertEqual(self.codes(self.as_user(self.stranger), "get", "/api/vehicles/", 4), [200, 200, 200, 429])
            client = APIClient()
            self.codes(client, "get", "/api/service-types/", 3)
            res = client.get("/api/service-types/")
        self.assertEqual(res.status_code, 429)
        self.assertGreater(int(res["Retry-After"]), 0)
        self.assertIn("error", res.json())


class HonestPriceTests(SecurityTestCase):
    def test_the_booking_shows_its_total_with_discount_and_gst(self):
        self.booking.estimated_cost, self.booking.coupon_discount = 1999, 199
        self.booking.save()
        shown = self.as_user(self.owner).get(f"/api/bookings/{self.booking.pk}/").data
        self.assertEqual(float((shown.get("booking") or shown)["estimated_total"]), 2124.0)  # (1999 - 199) + 18%
