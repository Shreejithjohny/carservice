"""Consent, data download, account deletion, reminder opt-out and honest prices."""
import json
import tempfile
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core.files.storage import default_storage
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.invoice_service import generate_invoice_for_booking
from api.models import (
    AuditEvent, BookingStatus, DriverLocation, Invoice, Notification, NotificationType, Payment, PushSubscription, RepairRequest,
    ServiceBooking, ServiceCenter, ServiceReview, User, Vehicle, VehicleConditionPhoto,
)
from api.reminder_service import send_service_reminders
from api.test_security import PASSWORD, SecurityTestCase, photo

NEW = {"name": "Meera Iyer", "email": "meera@example.com", "password": PASSWORD}
AGREED = {"accept_terms": True, "confirm_adult": True}


class ConsentTests(SecurityTestCase):
    def test_registration_needs_both_checkboxes_and_records_them(self):
        for missing in ("accept_terms", "confirm_adult"):
            for value in (None, False):
                body = {**NEW, **AGREED, missing: value}
                if value is None:
                    del body[missing]
                res = APIClient().post("/api/auth/register/", body, format="json")
                self.assertEqual(res.status_code, 400, body)
        self.assertFalse(User.objects.filter(email=NEW["email"]).exists())
        with override_settings(BUSINESS={"policies_updated": "1 January 2027"}):
            self.assertEqual(APIClient().post("/api/auth/register/", {**NEW, **AGREED}, format="json").status_code, 201)
        user = User.objects.get(email=NEW["email"])
        self.assertEqual(user.terms_version, "1 January 2027")
        self.assertIsNotNone(user.terms_accepted_at)
        self.assertIsNotNone(user.adult_confirmed_at)

    def test_google_creates_an_account_only_after_the_same_confirmations(self):
        claims = {"email": "new@gmail.com", "email_verified": True, "given_name": "New"}
        with override_settings(GOOGLE_CLIENT_ID="x"), mock.patch("api.views.verify_google_credential", return_value=claims):
            for body in ({}, {"accept_terms": True}, {"accept_terms": "true", "confirm_adult": "true"}):
                res = APIClient().post("/api/auth/google/", {"credential": "c", **body}, format="json")
                self.assertEqual(res.status_code, 400)
                self.assertTrue(res.data["needs_registration"])
            self.assertFalse(User.objects.filter(email="new@gmail.com").exists())
            self.assertEqual(APIClient().post("/api/auth/google/", {"credential": "c", **AGREED}, format="json").status_code, 201)
            # Someone who already has an account just signs in
            self.assertEqual(APIClient().post("/api/auth/google/", {"credential": "c"}, format="json").status_code, 200)
        self.assertIsNotNone(User.objects.get(email="new@gmail.com").terms_accepted_at)


class MyDataTests(SecurityTestCase):
    def test_the_copy_has_my_data_and_nobody_elses(self):
        Vehicle.objects.create(customer=self.stranger, brand="Kia", model="Seltos", registration_number="KA05OTHER")
        res = self.as_user(self.owner).get("/api/auth/my-data/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment", res["Content-Disposition"])
        text = res.content.decode()
        self.assertEqual(json.loads(text)["vehicles"][0]["registration_number"], "KA01AA0001")
        for mine in ("12 Secret Street", "owner@example.com", self.booking.booking_reference):
            self.assertIn(mine, text)
        for other in ("KA05OTHER", "stranger@example.com", "otp", "password"):
            self.assertNotIn(other, text.lower() if other.islower() else text)


class DeleteAccountTests(SecurityTestCase):
    URL = "/api/auth/delete-account/"

    def finish_booking(self, paid=True):
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.COMPLETED, customer_notes="Gate code 4321")
        return Invoice.objects.create(
            booking=self.booking, customer=self.owner, vehicle=self.vehicle, grand_total=1180,
            payment_status=Invoice.PaymentStatus.PAID if paid else Invoice.PaymentStatus.PENDING,
        )

    def delete(self, client=None, password=PASSWORD):
        if client is None:
            client, res = self.sign_in()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        return client.post(self.URL, {"password": password}, format="json")

    def test_refused_while_a_booking_or_bill_is_open_or_the_password_is_wrong(self):
        self.assertEqual(self.delete().status_code, 409)
        invoice = self.finish_booking(paid=False)
        self.assertEqual(self.delete().status_code, 409)
        Invoice.objects.filter(pk=invoice.pk).update(payment_status=Invoice.PaymentStatus.PAID)
        self.assertEqual(self.delete(password="wrong").status_code, 400)
        self.assertTrue(User.objects.get(pk=self.owner.pk).is_active)
        self.assertEqual(self.delete(self.as_user(self.driver)).status_code, 403)
        self.assertEqual(self.delete(self.as_user(self.admin)).status_code, 403)

    def test_personal_details_go_and_the_invoice_stays(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            invoice = self.finish_booking()
            Payment.objects.create(invoice=invoice, customer=self.owner, amount=1180, method="UPI", status="SUCCESS",
                                   transaction_id="T1", payer_reference="asha@okbank")
            ServiceReview.objects.create(booking=self.booking, customer=self.owner, service_center=self.center, center_rating=4,
                                         comment="Asha was here")
            DriverLocation.objects.create(driver=self.driver, booking=self.booking, latitude=12.9, longitude=77.6)
            picture = VehicleConditionPhoto.objects.create(booking=self.booking, uploaded_by=self.driver, stage="PICKUP", file=photo())
            PushSubscription.objects.create(user=self.owner, endpoint="https://push.example.com/1", p256dh="a", auth="b")
            Notification.objects.create(user=self.admin, booking=self.booking, title="New booking", message="12 Secret Street")
            path = picture.file.name
            self.assertTrue(default_storage.exists(path))

            client, res = self.sign_in()
            access = res.data["access"]
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.delete(client).status_code, 200)
            self.assertFalse(default_storage.exists(path))

        # Every session is over and the old details no longer sign in
        self.assertEqual(self.me(access), 401)
        self.assertEqual(client.post("/api/auth/refresh/").status_code, 401)
        self.assertEqual(self.sign_in()[1].status_code, 401)

        # Nothing that names the person is left in any table
        from django.apps import apps
        left = [
            f"{model.__name__}.{key}"
            for model in apps.get_app_config("api").get_models()
            for row in model._base_manager.values()
            for key, value in row.items()
            for secret in ("Asha", "Rao", "owner@example.com", "9845000001", "12 Secret Street", "KA01AA0001", "asha@okbank", "Gate code")
            if secret in str(value)
        ]
        self.assertEqual(left, [])
        invoice.refresh_from_db()
        self.assertEqual((invoice.grand_total, invoice.customer_id), (Decimal("1180.00"), self.owner.pk))
        self.assertEqual(AuditEvent.objects.filter(event="account.deleted").count(), 1)
        reviews = APIClient().get(f"/api/service-centers/{self.center.pk}/reviews/").json()["reviews"]
        self.assertEqual((reviews[0]["reviewer"], reviews[0]["center_rating"], reviews[0]["comment"]), ("Former customer", 4, ""))
        # The invoice can still be opened by an admin, and the same email and car can be registered again
        self.assertEqual(self.as_user(self.admin).get(f"/api/invoices/{invoice.pk}/pdf/").status_code, 200)
        again = APIClient().post("/api/auth/register/", {"name": "Asha Rao", "email": "owner@example.com", "password": PASSWORD, **AGREED}, format="json")
        self.assertEqual(again.status_code, 201)
        car = {"brand": "Tata", "model": "Nexon", "registration_number": "KA01AA0001", "year": 2022}
        self.assertEqual(self.as_user(User.objects.get(email="owner@example.com")).post("/api/vehicles/", car, format="json").status_code, 201)

    def test_a_google_account_needs_a_fresh_google_sign_in(self):
        self.finish_booking()
        self.owner.set_unusable_password()
        self.owner.save()
        self.assertEqual(self.delete(self.as_user(self.owner)).status_code, 400)
        claims = {"email": "owner@example.com", "email_verified": True}
        with override_settings(GOOGLE_CLIENT_ID="x"), mock.patch("api.views.verify_google_credential", return_value=claims):
            token = APIClient().post("/api/auth/google/", {"credential": "c"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.delete(client, "").status_code, 200)


class ReminderTests(SecurityTestCase):
    def setUp(self):
        super().setUp()
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status=BookingStatus.CANCELLED)
        Vehicle.objects.filter(pk=self.vehicle.pk).update(created_at=timezone.now() - timedelta(days=200))

    def test_every_reminder_has_a_link_that_turns_them_off(self):
        self.assertEqual(send_service_reminders(timezone.localdate()), 1)
        reminder = Notification.objects.get(notification_type=NotificationType.SERVICE_REMINDER)
        prefix, token = reminder.metadata["unsubscribe_path"].rsplit("/", 1)
        self.assertEqual(prefix, "/unsubscribe")

        url = "/api/reminders/unsubscribe/"
        self.assertEqual(APIClient().get(url).status_code, 405)  # opening a link (a mail scanner) changes nothing
        for bad in ("", token[:-1], "x" * 500, f"{self.owner.pk}"):
            self.assertEqual(APIClient().post(url, {"token": bad}, format="json").status_code, 400)
        self.assertEqual(APIClient().post(url, {"token": token}, format="json").status_code, 200)
        self.assertFalse(User.objects.get(pk=self.owner.pk).service_reminders)

        Notification.objects.all().delete()
        self.assertEqual(send_service_reminders(timezone.localdate()), 0)
        self.as_user(self.owner).patch("/api/auth/me/", {"service_reminders": True}, format="json")
        self.assertEqual(send_service_reminders(timezone.localdate()), 1)


class HonestPriceTests(SecurityTestCase):
    def test_the_price_shown_for_approval_is_what_the_invoice_adds(self):
        repair = RepairRequest.objects.create(booking=self.booking, mechanic=self.mechanic, issue_title="Pads", description="Worn",
                                              additional_cost=1000, estimated_extra_hours=2)
        ServiceBooking.objects.filter(pk=self.booking.pk).update(status="Repair Approval Required")
        client = self.as_user(self.owner)
        shown = client.get(f"/api/bookings/{self.booking.pk}/tracking/").json()["repair_requests"][0]["bill"]
        self.assertEqual(shown, {"labor_cost": "800.00", "tax": "324.00", "total_cost": "2124.00"})
        self.assertEqual(client.post(f"/api/repair-requests/{repair.pk}/approve/").status_code, 200)
        self.booking.refresh_from_db()
        self.booking.status = BookingStatus.COMPLETED
        self.booking.save()
        package_with_gst = Decimal("1180.00")
        self.assertEqual(generate_invoice_for_booking(self.booking).grand_total, package_with_gst + Decimal(shown["total_cost"]))

    def test_a_new_service_center_has_no_invented_rating(self):
        center = ServiceCenter.objects.create(name="New", address="x", phone="1", email="n@example.com")
        listed = next(c for c in APIClient().get("/api/service-centers/").json() if c["id"] == center.pk)
        self.assertEqual((listed["rating"], listed["average_rating"], listed["review_count"]), (None, None, 0))
