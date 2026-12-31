from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db import IntegrityError, transaction

from .models import (
    AuditEvent,
    User,
    CustomerProfile,
    CarBrand,
    CarModel,
    CarVariant,
    Vehicle,
    ServicePrice,
    ServiceType,
    ServiceCenter,
    Employee,
    Service,
    ServiceBooking,
    PickupAssignment,
    DriverLocation,
    ServiceInspection,
    RepairEvidence,
    VehicleConditionPhoto,
    RepairRequest,
    Invoice,
    InvoiceItem,
    Payment,
    Notification,
    ServiceHistory,
    RepairCostEstimate,
    CarHealthScore,
    ServiceReview,
    Coupon,
)


class SoftDeleteAdmin(admin.ModelAdmin):
    """Deleting here only hides the record; "Deleted" in the filter lists it and the action brings it back."""

    actions = ["restore"]

    class DeletedFilter(admin.SimpleListFilter):
        title = "deleted"
        parameter_name = "deleted"

        def lookups(self, request, model_admin):
            return [("yes", "Deleted"), ("all", "All")]

        def queryset(self, request, queryset):
            if self.value() == "all" or request.resolver_match.url_name.endswith("_change"):
                return queryset
            return queryset.exclude(deleted_at=None) if self.value() == "yes" else queryset.filter(deleted_at=None)

    def get_queryset(self, request):
        return self.model.all_objects.all()

    def get_list_filter(self, request):
        return [self.DeletedFilter, *super().get_list_filter(request)]

    def delete_model(self, request, obj):
        obj.soft_delete()

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            obj.soft_delete()

    @admin.action(description="Restore selected (undo delete)")
    def restore(self, request, queryset):
        restored = 0
        for obj in queryset.exclude(deleted_at=None):
            try:
                with transaction.atomic():
                    obj.restore()
                restored += 1
            except IntegrityError:
                self.message_user(request, f"{obj}: an active record with this number exists.", messages.ERROR)
        self.message_user(request, f"Restored {restored}.")


class KeepRecordsAdmin(admin.ModelAdmin):
    """Financial records can't be deleted here, and nothing that would take them along."""

    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(KeepRecordsAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "event", "actor", "target", "ip_address"]
    list_filter = ["event", "created_at"]
    search_fields = ["target", "request_id", "actor__email"]
    list_select_related = ["actor"]


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # Deleting an account would delete its bookings, invoices and payments: untick "Active" instead
    def has_delete_permission(self, request, obj=None):
        return False

    fieldsets = BaseUserAdmin.fieldsets + (
        ("Custom Fields", {"fields": ("role", "phone", "is_verified")}),
    )
    list_display = ["email", "username", "role", "phone", "is_verified", "is_staff"]
    list_filter = ["role", "is_verified", "is_staff"]


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ["user"]


@admin.register(CarBrand)
class CarBrandAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active", "created_at"]
    search_fields = ["name"]
    list_filter = ["is_active"]


@admin.register(CarModel)
class CarModelAdmin(admin.ModelAdmin):
    list_display = ["name", "brand", "body_type", "is_active"]
    search_fields = ["name", "brand__name"]
    list_filter = ["brand", "body_type", "is_active"]


@admin.register(CarVariant)
class CarVariantAdmin(admin.ModelAdmin):
    list_display = ["name", "model", "fuel_type", "transmission", "engine", "is_active"]
    search_fields = ["name", "model__name", "model__brand__name"]
    list_filter = ["fuel_type", "transmission", "is_active"]


@admin.register(Vehicle)
class VehicleAdmin(SoftDeleteAdmin):
    list_display = ["registration_number", "brand", "model", "variant_name", "customer", "fuel_type", "year"]
    search_fields = ["registration_number", "brand", "model", "variant_name"]


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "base_price", "estimated_duration", "for_electric", "active", "created_at"]
    search_fields = ["name", "description"]
    list_filter = ["active"]


@admin.register(ServicePrice)
class ServicePriceAdmin(admin.ModelAdmin):
    """One row per package and car model; change prices right in the list."""

    list_display = ["car_model", "service_type", "fuel_type", "price"]
    list_editable = ["price"]
    list_filter = ["service_type", "car_model__brand"]
    search_fields = ["car_model__name", "car_model__brand__name"]
    list_select_related = ["car_model__brand", "service_type"]
    autocomplete_fields = ["car_model"]


@admin.register(ServiceCenter)
class ServiceCenterAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "email", "rating", "slot_capacity", "is_active", "active"]
    search_fields = ["name", "email"]
    list_filter = ["is_active"]


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["user", "service_center", "employee_type", "is_available"]
    list_filter = ["employee_type", "is_available"]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ["name", "base_price", "estimated_duration_hours", "service_center"]


@admin.register(ServiceBooking)
class ServiceBookingAdmin(SoftDeleteAdmin):
    list_display = [
        "booking_reference",
        "customer",
        "vehicle",
        "service_type",
        "service_center",
        "preferred_date",
        "preferred_time",
        "estimated_cost",
        "status",
        "created_at",
    ]
    list_filter = ["status", "preferred_date", "created_at"]
    search_fields = [
        "booking_reference",
        "booking_id",
        "customer__email",
        "vehicle__registration_number",
    ]


@admin.register(PickupAssignment)
class PickupAssignmentAdmin(admin.ModelAdmin):
    list_display = ["booking", "employee", "status", "assigned_at"]


@admin.register(DriverLocation)
class DriverLocationAdmin(admin.ModelAdmin):
    list_display = ["booking", "driver", "latitude", "longitude", "timestamp"]


@admin.register(ServiceInspection)
class ServiceInspectionAdmin(admin.ModelAdmin):
    list_display = ["booking", "mechanic", "severity", "estimated_additional_cost", "created_at"]


@admin.register(RepairEvidence)
class RepairEvidenceAdmin(admin.ModelAdmin):
    list_display = ["booking", "mechanic", "issue_title", "media_type", "created_at"]


@admin.register(VehicleConditionPhoto)
class VehicleConditionPhotoAdmin(admin.ModelAdmin):
    list_display = ["booking", "stage", "angle", "uploaded_by", "created_at"]
    list_filter = ["stage", "angle"]


@admin.register(RepairRequest)
class RepairRequestAdmin(admin.ModelAdmin):
    list_display = ["booking", "mechanic", "issue_title", "estimated_cost", "status", "created_at"]


@admin.register(Invoice)
class InvoiceAdmin(KeepRecordsAdmin):
    list_display = ["invoice_number", "booking", "total_amount", "payment_status", "created_at"]


@admin.register(InvoiceItem)
class InvoiceItemAdmin(KeepRecordsAdmin):
    list_display = ["invoice", "description", "item_type", "quantity", "total_price"]


@admin.register(Payment)
class PaymentAdmin(KeepRecordsAdmin):
    list_display = ["transaction_id", "invoice", "customer", "amount", "method", "status", "created_at"]
    list_filter = ["status", "method", "provider"]
    search_fields = ["transaction_id", "invoice__invoice_number", "customer__email"]
    readonly_fields = ["transaction_id", "amount", "payer_reference", "created_at"]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "title", "notification_type", "is_read", "created_at"]


@admin.register(ServiceHistory)
class ServiceHistoryAdmin(admin.ModelAdmin):
    list_display = ["customer", "vehicle", "service_summary", "completed_at", "total_cost"]


@admin.register(RepairCostEstimate)
class RepairCostEstimateAdmin(admin.ModelAdmin):
    list_display = ["vehicle", "service_type", "severity", "estimated_min_cost", "estimated_max_cost", "estimation_source", "created_at"]


@admin.register(CarHealthScore)
class CarHealthScoreAdmin(admin.ModelAdmin):
    list_display = ["vehicle", "score", "maintenance_compliance", "critical_issue_count", "calculated_at"]



@admin.register(ServiceReview)
class ServiceReviewAdmin(admin.ModelAdmin):
    list_display = ["booking", "customer", "service_center", "center_rating", "driver_rating", "created_at"]
    list_filter = ["center_rating", "service_center"]


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ["code", "discount_type", "value", "max_discount", "min_order", "valid_until", "usage_limit", "active"]
    search_fields = ["code", "description"]
    list_filter = ["active", "discount_type"]
