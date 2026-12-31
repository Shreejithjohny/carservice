"""
Querysets that load everything a serializer needs in a fixed number of queries, however many rows
there are, and the paging of long lists.
"""
from django.conf import settings
from django.db.models import Avg, Count, Exists, OuterRef, Prefetch, Q

from .models import (
    BookingStatus, CarBrand, CarModel, CarVariant, Invoice, ServiceBooking, ServiceCenter, ServiceReview, User, Vehicle,
)

CLOSED_STATUSES = (BookingStatus.COMPLETED, BookingStatus.CANCELLED)


def with_user(queryset, *fields):
    """Loads related users without their photos, which select_related would fetch for every row."""
    return queryset.prefetch_related(*(Prefetch(field, User.objects.all()) for field in fields))


def catalog_brands():
    return CarBrand.objects.annotate(models_total=Count("models"))


def catalog_models():
    return CarModel.objects.select_related("brand").annotate(variants_total=Count("variants"))


def catalog_variants():
    return CarVariant.objects.select_related("model__brand")


def rated_centers():
    return ServiceCenter.objects.annotate(rating_count=Count("reviews"), rating_average=Avg("reviews__center_rating"))


def vehicles_with_details(queryset):
    return with_user(queryset, "customer").prefetch_related(
        Prefetch("car_brand", catalog_brands()), Prefetch("car_model", catalog_models()), Prefetch("car_variant", catalog_variants()),
    )


def bookings_with_details(queryset):
    queryset = queryset.select_related("coupon", "service_type").annotate(
        review_exists=Exists(ServiceReview.objects.filter(booking=OuterRef("pk")))
    )
    return with_user(queryset, "customer", "assigned_driver", "assigned_mechanic").prefetch_related(
        Prefetch("service_center", rated_centers()),
        Prefetch("vehicle", vehicles_with_details(Vehicle.all_objects.all())),
    )


def invoices_with_details(queryset):
    return with_user(queryset.select_related("booking", "service_center"), "customer").prefetch_related(
        "items", "payments", Prefetch("vehicle", vehicles_with_details(Vehicle.all_objects.all())),
    )


def booking_details(pk):
    return bookings_with_details(ServiceBooking.objects.filter(pk=pk)).first()


def invoice_details(pk):
    return invoices_with_details(Invoice.objects.filter(pk=pk)).first()


# --- Long lists ------------------------------------------------------------------------------
# A list answers with a plain JSON array. When there is more, X-Next-Page has the next ?page= value.

def _page_number(request) -> int:
    text = request.query_params.get("page", "1")
    return min(max(int(text), 1), 100_000) if text.isascii() and text.isdigit() and len(text) < 7 else 1


def _headers(page, has_more, total) -> dict:
    return {"X-Total-Count": str(total), **({"X-Next-Page": str(page + 1)} if has_more else {})}


def page_of(request, queryset):
    """(rows, headers) for one page, newest first."""
    page, size = _page_number(request), settings.LIST_PAGE_SIZE
    rows = list(queryset.order_by("-created_at", "-pk")[(page - 1) * size:page * size + 1])
    return rows[:size], _headers(page, len(rows) > size, queryset.count())


def page_of_bookings(request, queryset):
    """
    Like page_of, but the first page always has every open booking, however old, so no job can
    disappear from someone's screen; only finished and cancelled ones are split into pages.
    """
    page, size = _page_number(request), settings.LIST_PAGE_SIZE
    closed = queryset.filter(status__in=CLOSED_STATUSES).order_by("-created_at", "-pk")
    ids = list(closed.values_list("pk", flat=True)[(page - 1) * size:page * size + 1])
    wanted = Q(pk__in=ids[:size])
    if page == 1:
        wanted |= ~Q(status__in=CLOSED_STATUSES)
    rows = bookings_with_details(queryset.filter(wanted)).order_by("-created_at", "-pk")
    return rows, _headers(page, len(ids) > size, queryset.count())
