"""
Privacy rights: recorded consent, a copy of one's data, and deleting an account.

Deleting removes everything that says who the person is. The bookings, invoices and payments stay,
without name, contact details, address or photos, because tax law requires the amounts to be kept.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import (
    BookingStatus, CustomerProfile, DriverLocation, IdempotencyKey, Invoice, InvoiceStatus, Notification, Payment,
    PushSubscription, RepairCostEstimate, RepairEvidence, RepairRequest, ServiceBooking, ServiceReview, User, Vehicle,
    VehicleConditionPhoto,
)

DELETED_EMAIL_DOMAIN = "deleted.invalid"  # ".invalid" can never be a real address
FINISHED = [BookingStatus.COMPLETED, BookingStatus.CANCELLED]


class AccountNotDeletable(Exception):
    """The message is shown to the customer."""


def consent_record() -> dict:
    """User fields that record what was agreed to: call only after both checkboxes were confirmed."""
    now = timezone.now()
    return {"terms_accepted_at": now, "adult_confirmed_at": now, "terms_version": settings.BUSINESS["policies_updated"][:40]}


def is_deleted_account(user) -> bool:
    return user.email.endswith(f"@{DELETED_EMAIL_DOMAIN}")


def export_account(user) -> dict:
    vehicles = Vehicle.all_objects.filter(customer=user)
    return {
        "exported_at": timezone.now(),
        "account": {
            "name": user.get_full_name(), "email": user.email, "phone": user.phone, "role": user.role,
            "created_at": user.date_joined, "last_login": user.last_login, "has_profile_photo": bool(user.avatar_token),
            "service_reminders": user.service_reminders, "terms_accepted_at": user.terms_accepted_at,
            "terms_version": user.terms_version, "adult_confirmed_at": user.adult_confirmed_at,
            "devices_with_alerts": PushSubscription.objects.filter(user=user).count(),
        },
        "vehicles": list(vehicles.values(
            "registration_number", "brand", "model", "variant_name", "nickname", "year", "fuel_type", "color", "odometer_km",
            "created_at", "deleted_at",
        )),
        "bookings": list(ServiceBooking.all_objects.filter(customer=user).values(
            "booking_reference", "status", "service_type_name", "vehicle__registration_number", "service_center__name",
            "pickup_address", "pickup_latitude", "pickup_longitude", "preferred_date", "preferred_time", "contact_phone",
            "problem_description", "customer_notes", "estimated_cost", "coupon_discount", "created_at", "completed_at", "deleted_at",
        )),
        "vehicle_photos": list(VehicleConditionPhoto.objects.filter(booking__customer=user).values(
            "booking__booking_reference", "stage", "angle", "notes", "created_at",
        )),
        "repair_requests": list(RepairRequest.objects.filter(booking__customer=user).values(
            "booking__booking_reference", "issue_title", "description", "estimated_cost", "estimated_extra_hours", "status",
            "customer_response", "responded_at",
        )),
        "cost_estimates": list(RepairCostEstimate.objects.filter(vehicle__in=vehicles).values(
            "vehicle__registration_number", "issue_description", "severity", "estimated_min_cost", "estimated_max_cost", "created_at",
        )),
        "invoices": list(Invoice.objects.filter(customer=user).values(
            "invoice_number", "booking__booking_reference", "subtotal", "additional_repairs_total", "labor_total", "discount", "tax",
            "grand_total", "payment_status", "issued_at",
        )),
        "payments": list(Payment.objects.filter(customer=user).values(
            "invoice__invoice_number", "amount", "method", "status", "transaction_id", "payer_reference", "refunded_at", "created_at",
        )),
        "reviews": list(ServiceReview.objects.filter(customer=user).values(
            "booking__booking_reference", "center_rating", "driver_rating", "comment", "created_at",
        )),
        "notifications": list(Notification.objects.filter(user=user).values("title", "message", "is_read", "created_at")),
    }


@transaction.atomic
def close_account(user) -> None:
    user = User.objects.select_for_update().get(pk=user.pk)
    bookings = ServiceBooking.all_objects.filter(customer=user)
    if bookings.filter(deleted_at=None).exclude(status__in=FINISHED).exists():
        raise AccountNotDeletable("You have a booking in progress. Cancel it, or wait until your car is back, then delete the account.")
    unpaid = Invoice.objects.filter(customer=user).exclude(invoice_status=InvoiceStatus.CANCELLED)
    if unpaid.filter(payment_status__in=[Invoice.PaymentStatus.PENDING, Invoice.PaymentStatus.FAILED]).exists():
        raise AccountNotDeletable("You have an unpaid invoice. Please pay it first, or contact us if it is wrong.")

    vehicles = Vehicle.all_objects.filter(customer=user)
    evidence = RepairEvidence.objects.filter(booking__customer=user)
    photos = VehicleConditionPhoto.objects.filter(booking__customer=user)
    files = [field for row in (*evidence, *photos) if (field := row.file)] + [v.image for v in vehicles if v.image]

    for rows in (
        evidence, photos,
        DriverLocation.objects.filter(booking__customer=user),
        RepairCostEstimate.objects.filter(vehicle__in=vehicles),
        Notification.objects.filter(user=user),
        # Staff alerts about this customer's bookings can name the car or the pickup address
        Notification.objects.filter(booking__customer=user),
        PushSubscription.objects.filter(user=user),
        IdempotencyKey.objects.filter(user=user),
        CustomerProfile.objects.filter(user=user),
    ):
        rows.delete()
    RepairRequest.objects.filter(booking__customer=user).update(customer_response="")
    ServiceReview.objects.filter(customer=user).update(comment="")  # the stars stay: they are part of the public average
    Payment.objects.filter(customer=user).update(payer_reference="")
    bookings.update(
        pickup_address="Removed", pickup_latitude=None, pickup_longitude=None, contact_phone="", problem_description="",
        customer_notes="", handover_otp="", delivery_otp="", plate_detected="",
    )
    now = timezone.now()
    for vehicle in vehicles:  # one by one: each needs its own replacement number
        Vehicle.all_objects.filter(pk=vehicle.pk).update(
            registration_number=f"REMOVED-{vehicle.pk}", active_registration=None, nickname="", color="", image="", image_url="",
            deleted_at=vehicle.deleted_at or now,
        )

    user.email = f"deleted-{user.pk}@{DELETED_EMAIL_DOMAIN}"
    user.username = f"deleted-{user.pk}"
    user.first_name, user.last_name, user.phone = "Former", "customer", None
    user.avatar, user.avatar_token = None, ""
    user.is_active = user.is_verified = user.service_reminders = False
    user.last_login = None
    user.set_unusable_password()  # also ends every session
    user.save()

    def remove_files():
        for file in files:
            file.storage.delete(file.name)

    transaction.on_commit(remove_files)
