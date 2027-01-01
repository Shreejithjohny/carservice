"""Tests for heavy traffic and failures: query counts, paging, retries, "do this once", errors, logs, deletes."""
import json
import logging
import urllib.error
from datetime import timedelta
from io import StringIO
from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError, OperationalError, connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from api import background, external, razorpay_service
from api.models import (
    AuditEvent, BookingStatus, CarBrand, CarModel, CarVariant, DriverLocation, IdempotencyKey, Invoice, Notification,
    Payment, RepairRequest, RevokedSession, ServiceBooking, ServiceReview, Vehicle,
)
from api.payment_service import PaymentError
from api.test_security import PASSWORD, SecurityTestCase
from config.logs import JsonFormatter, redact, scrub_error_report

User = get_user_model()


class ReliabilityTestCase(SecurityTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for circuit in external._breakers.values():
            circuit.reset()

    def make_booking(self, n, status=BookingStatus.COMPLETED):
        brand = CarBrand.objects.create(name=f"Brand {n}")
        model = CarModel.objects.create(brand=brand, name=f"Model {n}")
        variant = CarVariant.objects.create(model=model, name="VX", fuel_type="Petrol")
        owner = User.objects.create_user(username=f"c{n}", email=f"c{n}@example.com")
        car = Vehicle.objects.create(customer=owner, car_brand=brand, car_model=model, car_variant=variant, registration_number=f"KA02B{n:04d}")
        booking = ServiceBooking.objects.create(
            customer=owner, vehicle=car, service_type=self.package, service_center=self.center, pickup_address="x",
            assigned_driver=self.driver, assigned_mechanic=self.mechanic, status=status,
        )
        Invoice.objects.create(booking=booking, grand_total=100)
        ServiceReview.objects.create(booking=booking, customer=owner, service_center=self.center, center_rating=4)
        Notification.objects.create(user=self.admin, booking=booking, title="t", message="m")
        return booking


class QueryCountTests(ReliabilityTestCase):
    def test_lists_need_the_same_number_of_queries_however_long_they_are(self):
        lists = [
            (self.admin, "/api/bookings/"), (self.admin, "/api/service-center/bookings/"), (self.admin, "/api/invoices/"),
            (self.admin, "/api/vehicles/"), (self.admin, "/api/notifications/"), (self.driver, "/api/driver/pickups/"),
            (self.mechanic, "/api/mechanic/jobs/"), (self.owner, "/api/car-brands/"), (self.owner, "/api/car-models/"),
            (self.owner, "/api/car-variants/"), (self.owner, "/api/service-centers/"),
            (self.admin, f"/api/service-center/bookings/{self.booking.pk}/staff-suggestions/"),
        ]

        def count():
            result = {}
            for user, path in lists:
                with CaptureQueriesContext(connection) as queries:
                    self.assertEqual(self.as_user(user).get(path).status_code, 200, path)
                result[path] = len(queries)
            return result

        self.make_booking(1)
        few = count()
        for n in range(2, 9):
            self.make_booking(n)
            User.objects.create_user(username=f"d{n}", email=f"d{n}@example.com", role="DRIVER")
        self.assertEqual(count(), few)
        self.assertLess(max(few.values()), 25, few)

    def test_tracking_does_not_query_per_gps_point(self):
        for _ in range(20):
            DriverLocation.objects.create(driver=self.driver, booking=self.booking, latitude=12.9, longitude=77.6)
        with CaptureQueriesContext(connection) as queries:
            res = self.as_user(self.owner).get(f"/api/bookings/{self.booking.pk}/tracking/")
        self.assertEqual(len(res.data["driver_route"]), 20)
        self.assertEqual(res.data["latest_driver_location"], res.data["driver_route"][-1])
        self.assertLess(len(queries), 25)

    @override_settings(LIST_PAGE_SIZE=2)
    def test_long_lists_come_in_pages_but_open_jobs_are_always_shown(self):
        for n in range(1, 6):
            self.make_booking(n)
        old = timezone.now() - timedelta(days=400)
        ServiceBooking.objects.filter(pk=self.booking.pk).update(created_at=old)  # open, and the oldest of all
        seen, page, admin = [], "1", self.as_user(self.admin)
        while page:
            res = admin.get(f"/api/bookings/?page={page}")
            self.assertEqual(res["X-Total-Count"], "6")
            if page == "1":
                self.assertIn(self.booking.pk, [b["id"] for b in res.data])
            seen += [b["id"] for b in res.data]
            page = res.get("X-Next-Page")
        self.assertCountEqual(seen, ServiceBooking.objects.values_list("pk", flat=True))
        for bad in ("0", "-1", "x", "9" * 30):
            self.assertEqual(admin.get(f"/api/invoices/?page={bad}").status_code, 200)
        self.assertEqual(admin.get("/api/invoices/?page=3").data[-1]["booking"], ServiceBooking.objects.order_by("pk")[1].pk)

    @override_settings(PUBLIC_LIST_CACHE_SECONDS=60)
    def test_public_lists_are_cached_until_something_changes(self):
        client = self.as_user(self.owner)

        def names():
            return [b["name"] for b in client.get("/api/service-types/").data]

        with self.captureOnCommitCallbacks(execute=True):
            self.package.save()
        self.assertEqual(names(), ["General"])
        with CaptureQueriesContext(connection) as queries:
            names()
        self.assertFalse([q for q in queries if "api_servicetype" in q["sql"]])
        with self.captureOnCommitCallbacks(execute=True):
            self.package.name = "Full service"
            self.package.save()
        self.assertEqual(names(), ["Full service"])


class ExternalServiceTests(ReliabilityTestCase):
    def setUp(self):
        super().setUp()
        self.pauses = mock.patch("api.external.time.sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_retries_with_growing_pauses_then_succeeds(self):
        func = mock.Mock(side_effect=[external.TransientError("a"), external.TransientError("b"), "ok"])
        self.assertEqual(external.call("t1", func, attempts=3, first_pause=1), "ok")
        first, second = (c.args[0] for c in self.pauses.call_args_list)
        self.assertTrue(0.5 <= first <= 1.5 and 1 <= second <= 3)

    def test_circuit_opens_after_five_failures_and_closes_after_one_success(self):
        func = mock.Mock(side_effect=external.TransientError("down"))
        for _ in range(8):
            with self.assertRaises(external.ExternalServiceError):
                external.call("t2", func)
        self.assertEqual(func.call_count, 5)
        external.breaker("t2")._open_until = 0  # the 30 seconds are over
        self.assertEqual(external.call("t2", lambda: "ok"), "ok")
        self.assertEqual(external.call("t2", lambda: "ok"), "ok")

    def test_waiting_lookups_cannot_use_up_all_server_threads(self):
        held = [external._lookups.acquire(blocking=False) for _ in range(external.MAX_WAITING_LOOKUPS)]
        self.addCleanup(lambda: [external._lookups.release() for _ in held])
        with mock.patch("urllib.request.urlopen") as urlopen:
            res = self.as_user(self.owner).get("/api/location/search/?q=koramangala")
        self.assertEqual(res.status_code, 502)
        urlopen.assert_not_called()

    def test_client_errors_are_not_retried(self):
        error = urllib.error.HTTPError("u", 404, "no", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=error) as urlopen:
            with self.assertRaises(external.ExternalServiceError):
                external.fetch_json("t3", "https://x.example", {})
        self.assertEqual(urlopen.call_count, 1)

    def test_background_job_failure_is_logged_and_the_queue_is_limited(self):
        with mock.patch.object(background, "_room") as room, self.assertLogs("api.background", "ERROR"):
            room.acquire.return_value = False
            self.assertFalse(background.run_in_background(print))


@override_settings(PAYMENT_GATEWAY="razorpay", RAZORPAY_KEY_ID="k", RAZORPAY_KEY_SECRET="s")
class RazorpayReliabilityTests(ReliabilityTestCase):
    def setUp(self):
        super().setUp()
        self.invoice = Invoice.objects.create(booking=self.booking, grand_total=100, razorpay_order_id="order_1")
        mock.patch("api.external.time.sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_a_lost_answer_is_retried_for_reading_but_never_for_moving_money(self):
        with mock.patch("api.razorpay_service.requests.request", side_effect=requests.ReadTimeout("x")) as request:
            for method, calls in (("GET", 3), ("POST", 1)):
                request.reset_mock()
                with self.assertRaises(PaymentError):
                    razorpay_service._api(method, "/x")
                self.assertEqual(request.call_count, calls)

    def test_opening_checkout_twice_uses_the_same_order(self):
        order = {"id": "order_1", "amount": 10000, "currency": "INR", "status": "attempted"}
        with mock.patch("api.razorpay_service._api", return_value=order) as api:
            res = self.as_user(self.owner).post(f"/api/invoices/{self.invoice.pk}/razorpay/order/")
        self.assertEqual((res.status_code, res.data["order_id"]), (200, "order_1"))
        api.assert_called_once_with("GET", "/orders/order_1")

    def test_a_refund_whose_answer_was_lost_is_recorded_on_the_next_try(self):
        payment = Payment.objects.create(
            invoice=self.invoice, customer=self.owner, amount=100, method="UPI", status="SUCCESS", provider="RAZORPAY", transaction_id="pay_1",
        )

        def api(method, path, body=None):
            if method == "POST":
                raise PaymentError("The payment has been fully refunded already", 502)
            return {"status": "refunded"} if path.endswith("pay_1") else {"items": [{"id": "rfnd_9"}]}

        with mock.patch("api.razorpay_service._api", side_effect=api):
            res = self.as_user(self.admin).post(f"/api/payments/{payment.pk}/refund/", {"reason": "cancelled"}, format="json")
        self.assertEqual((res.status_code, res.data["payment"]["refund_id"]), (200, "rfnd_9"))


class IdempotencyTests(ReliabilityTestCase):
    def book(self, key, **changes):
        body = {
            "vehicle": self.vehicle.pk, "service_type": self.package.pk, "service_center": self.center.pk,
            "preferred_date": (timezone.localdate() + timedelta(days=2)).isoformat(), "preferred_time": "09:00:00",
            "pickup_address": "x", **changes,
        }
        return self.as_user(self.owner).post("/api/bookings/", body, format="json", headers={"Idempotency-Key": key})

    def test_the_same_request_sent_twice_books_once(self):
        first, second = self.book("k1"), self.book("k1")
        self.assertEqual((first.status_code, second.status_code), (201, 201))
        self.assertEqual(first.json(), second.json())
        self.assertEqual(second["Idempotent-Replay"], "true")
        self.assertEqual(ServiceBooking.objects.count(), 2)  # the one from setUp and this one
        self.assertEqual(self.book("k1", pickup_address="other").status_code, 422)
        self.assertEqual(self.book("k2").status_code, 201)
        self.assertEqual(self.book("k" * 65).status_code, 400)

    def test_a_running_request_blocks_its_twin_and_a_refused_one_can_be_corrected(self):
        self.assertEqual(self.book("k1", preferred_time="03:00:00").status_code, 400)
        self.assertEqual(self.book("k1").status_code, 201)
        IdempotencyKey.objects.update(status_code=None)
        self.assertEqual(self.book("k1").status_code, 409)
        IdempotencyKey.objects.update(created_at=timezone.now() - timedelta(minutes=5))  # its server died
        self.assertEqual(self.book("k1").status_code, 201)

    def test_a_crash_leaves_nothing_behind(self):
        with mock.patch("api.views.send_notification", side_effect=RuntimeError("boom")), self.assertLogs("api.errors", "ERROR"):
            self.assertEqual(self.book("k1").status_code, 500)
        self.assertEqual((ServiceBooking.objects.count(), IdempotencyKey.objects.count()), (1, 0))


class ErrorTests(ReliabilityTestCase):
    def test_errors_are_clean_json_with_the_right_status(self):
        client = self.as_user(self.owner)
        secret = 'duplicate key: Key (email)=(asha@example.com) in "/home/app/api/views.py" SELECT * FROM api_user'
        for error, status in ((RuntimeError(secret), 500), (OperationalError(secret), 503), (IntegrityError(secret), 409)):
            with mock.patch("api.views.UserSerializer", side_effect=error), self.assertLogs("api.errors") as logs:
                res = client.get("/api/auth/me/")
            self.assertEqual(res.status_code, status)
            self.assertEqual(res.json()["request_id"], res["X-Request-ID"])
            for leak in ("api_user", "views.py", "asha", "Traceback"):
                self.assertNotIn(leak, res.content.decode())
            self.assertNotIn("asha@", JsonFormatter().format(logs.records[0]))
            self.assertIn("Traceback", JsonFormatter().format(logs.records[0]))

    def test_every_kind_of_refusal_has_its_status_and_an_error_text(self):
        from rest_framework.test import APIClient

        owner = self.as_user(self.owner)
        cases = [
            (owner.post("/api/bookings/", "{not json", content_type="application/json"), 400),
            (APIClient().get("/api/bookings/"), 401),
            (APIClient().post("/api/auth/login/", {"identifier": "owner@example.com", "password": "x"}), 401),
            (owner.get("/api/admin/dashboard-stats/"), 403),
            (owner.get("/api/no-such-page/"), 404),
            (owner.delete("/api/invoices/"), 405),
        ]
        for res, status in cases:
            self.assertEqual(res.status_code, status)
            self.assertTrue(res.json()["error"])

    def test_health_shows_a_database_problem(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok", "database": "ok"})
        with mock.patch("config.urls.connection.cursor", side_effect=OperationalError("host 10.0.0.1")), self.assertLogs("config.urls"):
            res = self.client.get("/health")
        self.assertEqual((res.status_code, res.json()), (503, {"status": "error", "database": "unavailable"}))
        self.assertEqual(self.client.get("/api/health-check/").status_code, 200)


class LogTests(ReliabilityTestCase):
    def test_personal_details_and_secrets_are_removed(self):
        for text, hidden in (
            ('{"password": "Garage#Blue77"}', "Garage"), ("password=Garage#Blue77 x", "Garage"), ("otp_code: 482913", "482913"),
            ("Authorization: Bearer abcdef123456", "abcdef"), ("eyJhbGciOi.eyJzdWIiOi.c2ln", "eyJ"),
            ("asha.rao+1@example.co.in called", "asha"), ("+91 98450 12345", "98450"), ("call 9845012345", "9845012345"),
            ("postgres://me:pw123@db.example.com/x", "pw123"), ("card 4111 1111 1111 1111", "4111"),
        ):
            self.assertNotIn(hidden, redact(text), text)
        self.assertEqual(redact("Booking SDV-2026-000123 took 1520 ms"), "Booking SDV-2026-000123 took 1520 ms")

    def test_requests_are_logged_without_search_text_or_tokens(self):
        self.client.force_login(self.owner)
        with self.assertLogs("access", "INFO") as logs:
            self.client.get("/api/invoices/verify/secret-token/?q=12+Secret+Street")
        line = json.loads(JsonFormatter().format(logs.records[0]))
        self.assertEqual((line["route"], line["status"], line["method"]), ("api/invoices/verify/<str:token>/", 404, "GET"))
        self.assertNotIn("ecret", json.dumps(line))
        self.assertTrue(line["time"].endswith("+00:00"))

    def test_error_reports_leave_out_the_visitor(self):
        event = scrub_error_report({
            "request": {"cookies": "x"}, "user": {"id": 1}, "exception": {"values": [{"type": "E", "value": "for asha@example.com"}]},
        }, {})
        self.assertNotIn("asha", json.dumps(event))
        self.assertFalse({"request", "user"} & set(event))
        self.assertIsNone(scrub_error_report({"logger": "access"}, {}))

    def test_sensitive_actions_are_recorded(self):
        def sign_in(password):
            return self.client.post("/api/auth/login/", {"identifier": "owner@example.com", "password": password})

        for _ in range(5):
            sign_in("wrong")
        User.objects.update(password_locked_until=None)
        sign_in(PASSWORD)
        self.as_user(self.admin).delete(f"/api/bookings/{self.booking.pk}/")
        events = list(AuditEvent.objects.order_by("pk").values_list("event", flat=True))
        self.assertEqual(events, ["signin.failed"] * 4 + ["signin.locked", "signin.failed", "signin.password", "booking.deleted"])
        last = AuditEvent.objects.get(event="booking.deleted")
        self.assertEqual((last.actor, last.target, last.ip_address), (self.admin, f"booking:{self.booking.booking_reference}", "127.0.0.1"))
        self.assertNotIn("wrong", str(list(AuditEvent.objects.values())))


class DataSafetyTests(ReliabilityTestCase):
    def test_a_deleted_booking_keeps_its_invoice_and_can_be_restored(self):
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.COMPLETED)
        invoice = Invoice.objects.create(booking=self.booking, grand_total=100)
        Payment.objects.create(invoice=invoice, customer=self.owner, amount=100, method="UPI", status="SUCCESS", transaction_id="t1")
        admin = self.as_user(self.admin)
        self.assertEqual(admin.delete(f"/api/bookings/{self.booking.pk}/").status_code, 200)
        self.assertEqual(admin.get(f"/api/bookings/{self.booking.pk}/").status_code, 404)
        self.assertEqual(admin.get("/api/bookings/").data, [])
        self.assertEqual(admin.get(f"/api/invoices/{invoice.pk}/").data["booking_reference"], self.booking.booking_reference)
        self.client.force_login(self.admin)
        page = "/django-admin/api/servicebooking/"
        self.assertNotContains(self.client.get(page), self.booking.booking_reference)
        self.assertContains(self.client.get(page + "?deleted=yes"), self.booking.booking_reference)
        self.client.post(page + "?deleted=yes", {"action": "restore", "_selected_action": [self.booking.pk]})
        self.assertEqual(admin.get(f"/api/bookings/{self.booking.pk}/").status_code, 200)

    def test_a_deleted_car_can_be_added_again_but_a_number_is_active_once(self):
        owner = self.as_user(self.owner)
        car = {"brand": "Tata", "model": "Nexon", "registration_number": "KA05MM1234", "year": 2022}
        first = owner.post("/api/vehicles/", car, format="json").data["id"]
        self.assertEqual(owner.post("/api/vehicles/", car, format="json").status_code, 400)
        self.assertEqual(owner.delete(f"/api/vehicles/{first}/").status_code, 200)
        self.assertEqual(self.as_user(self.stranger).post("/api/vehicles/", car, format="json").status_code, 201)
        with self.assertRaises(IntegrityError):
            Vehicle.all_objects.get(pk=first).restore()

    def test_numbers_are_never_given_out_twice(self):
        def new():
            return ServiceBooking.objects.create(customer=self.owner, vehicle=self.vehicle, pickup_address="x")

        a = new()
        number = a.booking_reference
        a.delete()
        self.assertGreater(new().booking_reference, number)

    def test_admin_site_cannot_delete_accounts_or_financial_records(self):
        self.client.force_login(self.admin)
        invoice = Invoice.objects.create(booking=self.booking, grand_total=1)
        for path in (f"user/{self.owner.pk}", f"invoice/{invoice.pk}"):
            self.assertEqual(self.client.post(f"/django-admin/api/{path}/delete/", {"post": "yes"}).status_code, 403)
        self.assertEqual(self.client.get("/django-admin/api/auditevent/").status_code, 200)

    def test_daily_maintenance_removes_only_expired_records(self):
        old = timezone.now() - timedelta(days=500)
        RevokedSession.objects.create(jti="a", expires_at=old)
        RevokedSession.objects.create(jti="b", expires_at=timezone.now() + timedelta(days=1))
        for name in ("old", "new"):
            AuditEvent.objects.create(event=name)
        AuditEvent.objects.filter(event="old").update(created_at=old)
        DriverLocation.objects.create(driver=self.driver, booking=self.booking, latitude=1, longitude=1)
        DriverLocation.objects.update(timestamp=old)
        call_command("daily_maintenance", stdout=StringIO())
        self.assertEqual(list(RevokedSession.objects.values_list("jti", flat=True)), ["b"])
        self.assertEqual(list(AuditEvent.objects.values_list("event", flat=True)), ["new"])
        call_command("daily_maintenance", "--delete-gps-after-days=30", stdout=StringIO())
        self.assertEqual(DriverLocation.objects.count(), 1)  # the booking is still open
        ServiceBooking.objects.update(status=BookingStatus.COMPLETED)
        call_command("daily_maintenance", "--delete-gps-after-days=30", stdout=StringIO())
        self.assertEqual(DriverLocation.objects.count(), 0)

    def test_times_are_utc_and_text_in_any_script_survives(self):
        text = "ಬೆಂಗಳೂರು रमेश 🚗 – é"
        res = self.as_user(self.owner).patch(f"/api/bookings/{self.booking.pk}/", {"customer_notes": text}, format="json")
        self.assertEqual(res.status_code, 400)  # already in service
        ServiceBooking.objects.update(status=BookingStatus.PENDING)
        res = self.as_user(self.owner).patch(f"/api/bookings/{self.booking.pk}/", {"customer_notes": text}, format="json")
        self.assertEqual(json.loads(res.content.decode("utf-8"))["customer_notes"], text)
        self.assertEqual(ServiceBooking.objects.get(pk=self.booking.pk).customer_notes, text)
        self.assertTrue(res.json()["created_at"].endswith("Z"))
        RepairRequest.objects.create(booking=self.booking, mechanic=self.mechanic, issue_title=text, description=text)
        tracking = self.as_user(self.owner).get(f"/api/bookings/{self.booking.pk}/tracking/").json()
        self.assertEqual(tracking["repair_requests"][0]["issue_title"], text)


logging.getLogger("access").setLevel(logging.INFO)
