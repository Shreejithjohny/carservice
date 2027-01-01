"""Security tests: who may call what, and the holes found in the December 2026 security audit."""
import re
import tempfile
import time
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import get_resolver
from PIL import Image
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from api.models import (
    BookingStatus, Invoice, Payment, PushSubscription, RepairRequest, ServiceBooking, ServiceCenter, ServiceReview, ServiceType,
    UserRole, Vehicle,
)

from api.razorpay_service import record_payment

User = get_user_model()
PASSWORD = "Garage#Blue77"


def photo(name="car.png", size=(8, 8)):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, "PNG")
    return SimpleUploadedFile(name, out.getvalue(), content_type="image/png")


class SecurityTestCase(TestCase):
    def setUp(self):
        def user(name, role, **kw):
            return User.objects.create_user(
                username=name, email=f"{name}@example.com", password=PASSWORD, role=role, is_verified=True, **kw
            )

        self.owner = user("owner", UserRole.CUSTOMER, phone="+919845000001", first_name="Asha", last_name="Rao")
        self.stranger = user("stranger", UserRole.CUSTOMER)
        self.driver = user("driver", UserRole.DRIVER, phone="+919845000002")
        self.other_driver = user("driver2", UserRole.DRIVER)
        self.mechanic = user("mechanic", UserRole.MECHANIC)
        self.other_mechanic = user("mechanic2", UserRole.MECHANIC)
        self.admin = user("boss", UserRole.ADMIN, is_staff=True, is_superuser=True)
        self.center = ServiceCenter.objects.create(name="C", address="x", phone="+918000000001", email="c@example.com")
        self.package = ServiceType.objects.create(name="General", base_price=1000)
        self.vehicle = Vehicle.objects.create(customer=self.owner, brand="Tata", model="Nexon", registration_number="KA01AA0001")
        self.booking = ServiceBooking.objects.create(
            customer=self.owner, vehicle=self.vehicle, service_type=self.package, service_center=self.center,
            pickup_address="12 Secret Street", pickup_latitude=12.9, pickup_longitude=77.6, contact_phone="+919845000001",
            assigned_driver=self.driver, assigned_mechanic=self.mechanic, status=BookingStatus.IN_SERVICE,
        )

    def as_user(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def sign_in(self, email="owner@example.com", password=PASSWORD, client=None):
        client = client or APIClient()
        res = client.post("/api/auth/login/", {"identifier": email, "password": password}, format="json")
        return client, res

    def me(self, access):
        return APIClient().get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}").status_code


class AccessMatrixTests(SecurityTestCase):
    # Everything a visitor who isn't signed in may call. A new address must be added here on purpose.
    PUBLIC = {
        "bypass_login", "quick_login", "google_login", "register_with_password", "password_login", "token_refresh", "logout",
        "avatar_image", "car_brand_list_create", "car_brand_detail", "car_brand_models", "car_model_list_create",
        "car_model_detail", "car_model_variants", "car_variant_list_create", "car_variant_detail", "service_type_list",
        "service_center_list", "service_center_reviews", "service_center_slots", "invoice_verify", "health_check",
        "razorpay_webhook", "reminders_unsubscribe",
    }

    def routes(self):
        api = next(p for p in get_resolver().url_patterns if str(p.pattern) == "api/")
        for pattern in api.url_patterns:
            yield pattern.name, "/api/" + re.sub(r"<[^>]+>", "1", str(pattern.pattern))

    def test_every_other_address_needs_a_sign_in(self):
        checked = 0
        for name, url in self.routes():
            if name in self.PUBLIC:
                continue
            for method in ("get", "post", "put", "patch", "delete"):
                res = getattr(APIClient(), method)(url, {}, format="json")
                self.assertIn(res.status_code, (401, 405), f"{method} {url}")
            checked += 1
        self.assertGreater(checked, 45)

    def test_visitors_and_customers_cannot_change_the_catalog(self):
        for client in (APIClient(), self.as_user(self.owner), self.as_user(self.driver)):
            for url in ("/api/car-brands/", "/api/car-models/", "/api/car-variants/"):
                self.assertIn(client.post(url, {"name": "x"}, format="json").status_code, (401, 403), url)

    def test_a_persons_records_are_closed_to_everyone_else(self):
        self.booking.status = BookingStatus.COMPLETED
        self.booking.save()
        invoice = Invoice.objects.create(booking=self.booking, customer=self.owner, vehicle=self.vehicle, grand_total=1)
        repair = RepairRequest.objects.create(booking=self.booking, mechanic=self.mechanic, issue_title="x", description="x")
        b, v, i = self.booking.pk, self.vehicle.pk, invoice.pk
        calls = [
            ("get", f"/api/bookings/{b}/"), ("patch", f"/api/bookings/{b}/"), ("delete", f"/api/bookings/{b}/"),
            ("get", f"/api/bookings/{b}/tracking/"), ("get", f"/api/bookings/{b}/condition-report/"),
            ("get", f"/api/bookings/{b}/review/"), ("post", f"/api/bookings/{b}/review/"),
            ("get", f"/api/bookings/{self.booking.booking_reference}/"),
            ("post", f"/api/bookings/{b}/generate-invoice/"),
            ("get", f"/api/vehicles/{v}/"), ("patch", f"/api/vehicles/{v}/"), ("delete", f"/api/vehicles/{v}/"),
            ("get", f"/api/vehicles/{v}/health-score/"),
            ("get", f"/api/invoices/{i}/"), ("get", f"/api/invoices/{i}/pdf/"), ("post", f"/api/payments/{i}/refund/"),
            ("post", f"/api/repair-requests/{repair.pk}/approve/"), ("post", f"/api/repair-requests/{repair.pk}/reject/"),
            ("post", f"/api/driver/pickups/{b}/location/"), ("post", f"/api/driver/pickups/{b}/handover-otp/request/"),
            ("patch", f"/api/mechanic/jobs/{b}/status/"),
        ]
        for person in (self.stranger, self.other_driver, self.other_mechanic):
            for method, url in calls:
                res = getattr(self.as_user(person), method)(url, {}, format="json")
                self.assertIn(res.status_code, (403, 404), f"{person.username}: {method} {url}")

    def test_admin_pages_refuse_every_other_role(self):
        for person in (self.owner, self.driver, self.mechanic):
            for url in ("/api/service-center/bookings/", "/api/service-center/analytics/", "/api/service-center/employees/",
                        "/api/staff/", "/api/admin/dashboard-stats/", "/api/admin/cost-model/"):
                self.assertEqual(self.as_user(person).get(url).status_code, 403, f"{person.username} {url}")

    def test_registering_cannot_choose_a_role(self):
        res = APIClient().post("/api/auth/register/", {
            "name": "Eve", "email": "eve@example.com", "password": PASSWORD, "role": "ADMIN", "is_staff": True, "is_superuser": True,
        }, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(User.objects.filter(email="eve@example.com").exists())


class SessionTests(SecurityTestCase):
    def test_refresh_token_is_only_in_a_protected_cookie(self):
        _, res = self.sign_in()
        self.assertNotIn("refresh", res.data)
        cookie = res.cookies["doorstep_refresh"]
        self.assertNotIn(cookie.value, res.content.decode())
        self.assertTrue(cookie["httponly"] and cookie["secure"])
        self.assertEqual((cookie["samesite"], cookie["path"]), ("Strict", "/api/auth/"))

    def test_refresh_then_sign_out_ends_the_session_even_for_a_copied_cookie(self):
        client, res = self.sign_in()
        copied = res.cookies["doorstep_refresh"].value
        renewed = client.post("/api/auth/refresh/")
        self.assertEqual(self.me(renewed.data["access"]), 200)
        self.assertEqual(client.post("/api/auth/logout/").status_code, 200)
        thief = APIClient()
        thief.cookies["doorstep_refresh"] = copied
        self.assertEqual(thief.post("/api/auth/refresh/").status_code, 401)

    def test_refresh_refuses_missing_wrong_and_disabled(self):
        self.assertEqual(APIClient().post("/api/auth/refresh/").status_code, 401)
        client, res = self.sign_in()
        swapped = APIClient()
        swapped.cookies["doorstep_refresh"] = res.data["access"]  # an access token is not a refresh token
        self.assertEqual(swapped.post("/api/auth/refresh/").status_code, 401)
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assertEqual(client.post("/api/auth/refresh/").status_code, 401)

    def test_changing_the_password_signs_out_other_devices_but_not_this_one(self):
        thief, stolen = self.sign_in()
        mine, res = self.sign_in()
        changed = mine.post(
            "/api/auth/change-password/", {"current_password": PASSWORD, "new_password": "Brand#New2026"},
            format="json", HTTP_AUTHORIZATION=f"Bearer {res.data['access']}",
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.me(stolen.data["access"]), 401)
        self.assertEqual(thief.post("/api/auth/refresh/").status_code, 401)
        self.assertEqual(self.me(changed.data["access"]), 200)
        self.assertEqual(mine.post("/api/auth/refresh/").status_code, 200)

    def test_google_sign_in_shuts_out_someone_who_registered_the_email_first(self):
        attacker = APIClient()
        res = attacker.post("/api/auth/register/", {"name": "Eve", "email": "victim@gmail.com", "password": PASSWORD, "accept_terms": True, "confirm_adult": True}, format="json")
        claims = {"email": "victim@gmail.com", "email_verified": True, "given_name": "Vic"}
        with override_settings(GOOGLE_CLIENT_ID="x"), mock.patch("api.views.verify_google_credential", return_value=claims):
            victim = APIClient().post("/api/auth/google/", {"credential": "c"}, format="json")
        self.assertEqual(victim.status_code, 200)
        self.assertFalse(victim.data["user"]["has_password"])
        self.assertEqual(self.sign_in("victim@gmail.com")[1].status_code, 401)
        self.assertEqual(self.me(res.data["access"]), 401)
        self.assertEqual(attacker.post("/api/auth/refresh/").status_code, 401)


class GuessingTests(SecurityTestCase):
    def test_django_admin_sign_in_locks_too(self):
        site = Client()
        for _ in range(5):
            site.post("/django-admin/login/", {"username": self.admin.email, "password": "wrong"}, secure=True)
        site.post("/django-admin/login/", {"username": self.admin.email, "password": PASSWORD}, secure=True)
        self.assertNotIn("_auth_user_id", site.session)
        User.objects.filter(pk=self.admin.pk).update(password_locked_until=None)
        site.post("/django-admin/login/", {"username": self.admin.email, "password": PASSWORD}, secure=True)
        self.assertIn("_auth_user_id", site.session)

    def test_current_password_cannot_be_guessed_without_limit(self):
        client = self.as_user(self.owner)
        body = {"current_password": "wrong", "new_password": "Brand#New2026"}
        codes = [client.post("/api/auth/change-password/", body, format="json").status_code for _ in range(6)]
        self.assertEqual(codes, [400] * 5 + [429])

    def test_sign_in_and_new_codes_are_rate_limited(self):
        with mock.patch.object(SimpleRateThrottle, "THROTTLE_RATES", {
            "anon": None, "user": None, "sign_in": "3/min", "register": "3/min", "handover_code": "2/hour", "location": None,
        }):
            codes = [self.sign_in(f"nobody{i}@example.com")[1].status_code for i in range(4)]
            self.assertEqual(codes, [401, 401, 401, 429])
            ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.CONFIRMED)
            url = f"/api/driver/pickups/{self.booking.pk}/handover-otp/request/"
            self.assertEqual([self.as_user(self.driver).post(url).status_code for _ in range(3)], [200, 200, 429])


class DataExposureTests(SecurityTestCase):
    def test_mechanics_do_not_see_contact_details(self):
        body = self.as_user(self.mechanic).get("/api/mechanic/jobs/").content.decode()
        for secret in ("12 Secret Street", "+919845000001", "owner@example.com"):
            self.assertNotIn(secret, body)

    def test_drivers_see_contact_details_only_until_the_job_is_done(self):
        client = self.as_user(self.driver)
        body = client.get("/api/driver/pickups/").content.decode()
        self.assertIn("12 Secret Street", body)
        self.assertNotIn("owner@example.com", body)
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.COMPLETED)
        body = client.get("/api/driver/pickups/").content.decode()
        self.assertNotIn("12 Secret Street", body)
        self.assertNotIn("+919845000001", body)

    def test_customers_do_not_see_staff_emails(self):
        client = self.as_user(self.owner)
        for url in ("/api/bookings/", f"/api/bookings/{self.booking.pk}/tracking/"):
            body = client.get(url).content.decode()
            self.assertNotIn("driver@example.com", body.replace("driver_email", ""))
            self.assertNotIn("mechanic@example.com", body)

    def test_public_reviews_do_not_name_the_booking(self):
        ServiceReview.objects.create(booking=self.booking, customer=self.owner, service_center=self.center, center_rating=5)
        body = APIClient().get(f"/api/service-centers/{self.center.pk}/reviews/").json()
        self.assertEqual(set(body["reviews"][0]), {"id", "reviewer", "center_rating", "driver_rating", "comment", "created_at"})

    def test_uploads_open_only_with_a_valid_link(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            res = self.as_user(self.owner).patch(f"/api/vehicles/{self.vehicle.pk}/", {"image": photo("KA01AA0001.png")}, format="multipart")
            self.assertEqual(res.status_code, 200, res.data)
            link = res.data["image"]
            self.assertNotIn("KA01AA0001", link)
            path, _, query = link.partition("?")
            site = Client()
            good = site.get(link)
            self.assertEqual(good.status_code, 200)
            good.close()
            self.assertEqual(site.get(path).status_code, 404)
            self.assertEqual(site.get(f"{path}?{query[:-1]}").status_code, 404)
            self.assertEqual(site.get("/media/other.png?" + query).status_code, 404)
            with mock.patch("api.media_storage.time.time", return_value=time.time() + 14 * 3600):
                self.assertEqual(site.get(link).status_code, 404)


class InputTests(SecurityTestCase):
    def test_vehicle_picture_must_be_a_real_photo(self):
        fake = SimpleUploadedFile("x.png", b"<script>alert(1)</script>", content_type="image/png")
        gif = BytesIO()
        Image.new("RGB", (4, 4)).save(gif, "GIF")
        for upload in (fake, SimpleUploadedFile("x.gif", gif.getvalue(), content_type="image/gif")):
            res = self.as_user(self.owner).patch(f"/api/vehicles/{self.vehicle.pk}/", {"image": upload}, format="multipart")
            self.assertEqual(res.status_code, 400)

    @override_settings(VAPID_PUBLIC_KEY="x", VAPID_PRIVATE_KEY="y")
    def test_push_address_must_be_a_browser_push_service(self):
        client = self.as_user(self.owner)
        keys = {"p256dh": "k", "auth": "a"}
        for bad in ("https://169.254.169.254/latest/", "https://localhost/", "https://fcm.googleapis.com.evil.com/x",
                    "https://fcm.googleapis.com@evil.com/x", "https://fcm.googleapis.com:8443/x", "https://[bad/"):
            res = client.post("/api/push/subscription/", {"endpoint": bad, "keys": keys}, format="json")
            self.assertEqual(res.status_code, 400, bad)
        for good in ("https://fcm.googleapis.com/fcm/send/a", "https://updates.push.services.mozilla.com/wpush/v2/a",
                     "https://web.push.apple.com/a", "https://db5p.notify.windows.com/w/?token=a"):
            res = client.post("/api/push/subscription/", {"endpoint": good, "keys": keys}, format="json")
            self.assertEqual(res.status_code, 201, good)
        self.assertEqual(PushSubscription.objects.count(), 4)

    def test_mechanic_cannot_forge_the_customers_answer_or_a_negative_cost(self):
        client = self.as_user(self.mechanic)
        body = {"booking": self.booking.pk, "issue_title": "Pads", "description": "Worn", "additional_cost": 500}
        res = client.post("/api/repair-requests/", {**body, "customer_response": "I agree"}, format="json")
        self.assertEqual((res.status_code, res.data["customer_response"]), (201, ""))
        res = client.post("/api/repair-requests/", {**body, "additional_cost": -500}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_customer_cannot_hide_a_booking_from_staff(self):
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.PENDING)
        res = self.as_user(self.owner).patch(f"/api/bookings/{self.booking.pk}/", {"customer_notes": "[synthetic] x"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_nonsense_ids_are_refused_without_a_server_error(self):
        client = self.as_user(self.admin)
        for method, url, body in [
            ("get", "/api/car-models/?brand=abc", None), ("get", "/api/car-variants/?model=1'--", None),
            ("get", "/api/bookings/²/", None), ("get", "/api/service-center/analytics/?center=abc", None),
            ("post", "/api/repair-requests/", {"booking": "abc"}), ("post", "/api/coupons/check/", {"service_type": "abc"}),
            ("patch", f"/api/service-center/bookings/{self.booking.pk}/", {"assigned_driver_id": "abc"}),
            ("get", "/api/bookings/%00/", None),
        ]:
            res = getattr(client, method)(url, body, format="json") if body else getattr(client, method)(url)
            self.assertLess(res.status_code, 500, url)


class NumberLimitTests(SecurityTestCase):
    def test_negative_and_absurd_numbers_are_refused(self):
        mechanic, owner = self.as_user(self.mechanic), self.as_user(self.owner)
        repair = {"booking": self.booking.pk, "issue_title": "x", "description": "x", "additional_cost": 100}
        for field, value in (("additional_cost", -1), ("estimated_cost", -1), ("estimated_extra_hours", -1),
                             ("additional_cost", 99999999), ("estimated_extra_hours", 999999), ("additional_cost", "NaN")):
            res = mechanic.post("/api/repair-requests/", {**repair, field: value}, format="json")
            self.assertEqual(res.status_code, 400, (field, value))
        inspection = {"booking": self.booking.pk, "inspection_notes": "x", "estimated_additional_cost": -1}
        self.assertEqual(mechanic.post("/api/inspections/", inspection, format="json").status_code, 400)
        estimate = {"vehicle": self.vehicle.pk, "issue_description": "brakes squeal", "estimated_labor_hours": -5}
        self.assertEqual(owner.post("/api/repair-cost/estimate/", estimate, format="json").status_code, 400)
        for body in ({"year": -1}, {"year": 9999}, {"odometer_km": -1}, {"odometer_km": 10**9}, {"image_url": "javascript:alert(1)"}):
            res = owner.patch(f"/api/vehicles/{self.vehicle.pk}/", body, format="json")
            self.assertEqual(res.status_code, 400, body)


class PaymentReplayTests(SecurityTestCase):
    @override_settings(PAYMENT_GATEWAY="razorpay", RAZORPAY_KEY_ID="k", RAZORPAY_KEY_SECRET="s", RAZORPAY_WEBHOOK_SECRET="w")
    def test_replayed_messages_cannot_undo_a_refund(self):
        invoice = Invoice.objects.create(
            booking=self.booking, customer=self.owner, vehicle=self.vehicle, grand_total=100, razorpay_order_id="order_1",
        )
        entity = {"id": "pay_1", "order_id": "order_1", "status": "captured", "amount": 10000, "currency": "INR", "method": "upi"}
        record_payment(entity)
        payment = Payment.objects.get(transaction_id="pay_1")
        self.assertEqual(payment.status, "SUCCESS")
        with mock.patch("api.razorpay_service._api", return_value={"id": "rfnd_1"}):
            self.assertEqual(self.as_user(self.admin).post(
                f"/api/payments/{payment.pk}/refund/", {"reason": "cancelled job"}, format="json").status_code, 200)
        for replay in (entity, {**entity, "status": "refunded"}):
            record_payment(replay)
            payment.refresh_from_db()
            invoice.refresh_from_db()
            self.assertEqual((payment.status, invoice.payment_status), ("REFUNDED", "REFUNDED"))


class HeaderTests(TestCase):
    def test_security_headers(self):
        res = self.client.get("/api/health-check/")
        policy = res["Content-Security-Policy"]
        for part in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'self'"):
            self.assertIn(part, policy)
        script = next(p for p in policy.split(";") if p.strip().startswith("script-src"))
        self.assertNotIn("unsafe-inline", script)
        self.assertNotIn("'unsafe-eval'", script)
        self.assertEqual(res["X-Frame-Options"], "DENY")
        self.assertEqual(res["X-Content-Type-Options"], "nosniff")
        self.assertEqual(res["Cache-Control"], "no-store")
        self.assertIn("microphone=()", res["Permissions-Policy"])
