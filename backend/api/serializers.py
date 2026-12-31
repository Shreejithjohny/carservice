from datetime import timezone as dt_timezone
from decimal import Decimal
import re
import uuid
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework import serializers
from .models import (
    UserRole,
    User,
    CustomerProfile,
    CarBrand,
    CarModel,
    CarVariant,
    Vehicle,
    ServiceType,
    ServiceCenter,
    ServiceBooking,
    BookingStatus,
    DriverLocation,
    ServiceInspection,
    RepairEvidence,
    RepairRequest,
    VehicleConditionPhoto,
    Invoice,
    InvoiceItem,
    Payment,
    CarHealthScore,
    RepairCostEstimate,
    Notification,
    ServiceReview,
)
from .ml_cost_model import SYNTHETIC_MARKER
from .invoice_service import GST_RATE, extra_repair_total
from .otp_service import normalize_phone_number
from .privacy_service import is_deleted_account


class UtcDateTimeField(serializers.DateTimeField):
    """Every time in the API is UTC ("...Z"); the website shows it in the visitor's own time zone."""

    def __init__(self, **kwargs):
        super().__init__(default_timezone=dt_timezone.utc, **kwargs)


class ModelSerializer(serializers.ModelSerializer):
    serializer_field_mapping = {**serializers.ModelSerializer.serializer_field_mapping, models.DateTimeField: UtcDateTimeField}


class UserSerializer(ModelSerializer):
    name = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "phone", "role", "is_verified", "name", "has_password", "avatar_url", "service_reminders"]
        read_only_fields = [f for f in fields if f != "service_reminders"]

    def get_name(self, obj):
        return obj.get_full_name() or obj.username or obj.email.split("@")[0]

    def get_has_password(self, obj):
        return obj.has_password()

    def get_avatar_url(self, obj):
        return f"/api/avatars/{obj.avatar_token}.jpg" if obj.avatar_token else None


class StaffContactSerializer(UserSerializer):
    """What a customer sees of their driver or mechanic: no email, username or account details."""

    class Meta:
        model = User
        fields = ["id", "name", "phone", "role", "avatar_url"]


ACCEPT_TERMS_ERROR = "Please accept the Terms of Service and Privacy Policy to create an account."
CONFIRM_ADULT_ERROR = "Please confirm that you are 18 or older. Accounts are for adults only."


class PasswordRegisterSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    accept_terms = serializers.BooleanField(default=False, write_only=True)
    confirm_adult = serializers.BooleanField(default=False, write_only=True)

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError(ACCEPT_TERMS_ERROR)
        return value

    def validate_confirm_adult(self, value):
        if not value:
            raise serializers.ValidationError(CONFIRM_ADULT_ERROR)
        return value

    def to_internal_value(self, data):
        # Refuse the whole request rather than quietly ignoring e.g. "role": "ADMIN"
        extra = sorted(set(data) - set(self.fields)) if hasattr(data, "keys") else []
        if extra:
            raise serializers.ValidationError({"error": [f"Unknown fields: {', '.join(extra)[:200]}."]})
        return super().to_internal_value(data)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            # Never set a password on someone else's account; the owner can use "Forgot password".
            raise serializers.ValidationError("An account with this email already exists. Sign in, or use Forgot password.")
        return value

    def validate_phone(self, value):
        value = (value or "").strip()
        if not value:
            return ""
        cleaned = re.sub(r"[\s\-\(\)\.]+", "", value)
        if not re.match(r"^\+?\d{10,15}$", cleaned):
            raise serializers.ValidationError("Enter a valid mobile number.")
        phone = normalize_phone_number(value)
        if User.objects.filter(phone=phone).exists():
            raise serializers.ValidationError("This mobile number is already registered.")
        return phone

    def validate(self, attrs):
        candidate = User(email=attrs["email"], first_name=attrs["name"], username=attrs["email"].split("@")[0])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs



class StaffCreateSerializer(PasswordRegisterSerializer):
    """A driver or mechanic account, created by an admin."""

    accept_terms = None  # customers only: these checkboxes are on the public registration form
    confirm_adult = None

    role = serializers.ChoiceField(choices=[UserRole.DRIVER, UserRole.MECHANIC])
    service_center = serializers.PrimaryKeyRelatedField(queryset=ServiceCenter.objects.all(), required=False)
    speciality = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value


class CarVariantSerializer(ModelSerializer):
    model_name = serializers.CharField(source="model.name", read_only=True)
    brand_name = serializers.CharField(source="model.brand.name", read_only=True)

    class Meta:
        model = CarVariant
        fields = [
            "id",
            "model",
            "model_name",
            "brand_name",
            "name",
            "fuel_type",
            "transmission",
            "engine",
            "is_active",
            "created_at",
            "updated_at",
        ]


class CarModelSerializer(ModelSerializer):
    brand_name = serializers.CharField(source="brand.name", read_only=True)
    variants_count = serializers.SerializerMethodField()

    def get_variants_count(self, obj):
        total = getattr(obj, "variants_total", None)  # counted with the list (api/querysets.py)
        return obj.variants.count() if total is None else total

    class Meta:
        model = CarModel
        fields = [
            "id",
            "brand",
            "brand_name",
            "name",
            "body_type",
            "is_active",
            "variants_count",
            "created_at",
            "updated_at",
        ]


class CarBrandSerializer(ModelSerializer):
    models_count = serializers.SerializerMethodField()

    def get_models_count(self, obj):
        total = getattr(obj, "models_total", None)  # counted with the list (api/querysets.py)
        return obj.models.count() if total is None else total

    class Meta:
        model = CarBrand
        fields = [
            "id",
            "name",
            "logo",
            "logo_url",
            "is_active",
            "models_count",
            "created_at",
            "updated_at",
        ]


class VehicleSerializer(ModelSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    car_brand_details = CarBrandSerializer(source="car_brand", read_only=True)
    car_model_details = CarModelSerializer(source="car_model", read_only=True)
    car_variant_details = CarVariantSerializer(source="car_variant", read_only=True)

    car_brand_id = serializers.PrimaryKeyRelatedField(
        queryset=CarBrand.objects.all(), source="car_brand", write_only=True, required=False, allow_null=True
    )
    car_model_id = serializers.PrimaryKeyRelatedField(
        queryset=CarModel.objects.all(), source="car_model", write_only=True, required=False, allow_null=True
    )
    car_variant_id = serializers.PrimaryKeyRelatedField(
        queryset=CarVariant.objects.all(), source="car_variant", write_only=True, required=False, allow_null=True
    )

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "customer",
            "customer_email",
            "car_brand",
            "car_brand_id",
            "car_brand_details",
            "car_model",
            "car_model_id",
            "car_model_details",
            "car_variant",
            "car_variant_id",
            "car_variant_details",
            "brand",
            "model",
            "variant_name",
            "nickname",
            "year",
            "fuel_type",
            "registration_number",
            "color",
            "odometer_km",
            "image",
            "image_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["customer", "created_at", "updated_at"]

    def validate_year(self, value):
        if not 1950 <= value <= timezone.localdate().year + 1:
            raise serializers.ValidationError("Enter the year the car was made.")
        return value

    def validate_odometer_km(self, value):
        if value is not None and value > 2_000_000:
            raise serializers.ValidationError("That odometer reading is out of range.")
        return value

    def validate_image_url(self, value):
        if value and not value.startswith("https://"):
            raise serializers.ValidationError("Enter a full https link.")
        return value

    def validate_image(self, upload):
        return checked_photo(upload) if upload else upload

    def validate_registration_number(self, value):
        val = value.strip().upper()
        if not val:
            raise serializers.ValidationError("Registration number is required.")
        instance = getattr(self, "instance", None)
        qs = Vehicle.objects.filter(registration_number=val)
        if instance:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A vehicle with this registration number already exists.")
        return val


class ServiceTypeSerializer(ModelSerializer):
    price = serializers.SerializerMethodField()

    def get_price(self, obj):
        """For the car in question when there is one (context "prices"), else the general price."""
        return str(self.context.get("prices", {}).get(obj.pk, obj.base_price))

    class Meta:
        model = ServiceType
        fields = [
            "id",
            "name",
            "description",
            "base_price",
            "price",
            "for_electric",
            "estimated_duration",
            "active",
            "created_at",
            "updated_at",
        ]


class ServiceCenterSerializer(ModelSerializer):
    review_count = serializers.SerializerMethodField()
    average_rating = serializers.SerializerMethodField()

    def _ratings(self, obj):
        if hasattr(obj, "rating_count"):  # counted with the list (api/querysets.py)
            return {"n": obj.rating_count, "avg": obj.rating_average}
        if not hasattr(obj, "_rating_stats"):
            obj._rating_stats = obj.reviews.aggregate(n=Count("id"), avg=Avg("center_rating"))
        return obj._rating_stats

    def get_review_count(self, obj):
        return self._ratings(obj)["n"]

    def get_average_rating(self, obj):
        avg = self._ratings(obj)["avg"]
        return round(avg, 1) if avg is not None else None

    class Meta:
        model = ServiceCenter
        fields = [
            "id",
            "name",
            "address",
            "phone",
            "email",
            "latitude",
            "longitude",
            "rating",
            "review_count",
            "average_rating",
            "slot_capacity",
            "is_active",
            "active",
            "created_at",
        ]


def valid_contact_phone(value):
    """A mobile number a driver can call, normalised to +<country><number>. Raises ValidationError."""
    phone = normalize_phone_number(str(value or ""))
    if not re.match(r"^\+[1-9][0-9]{9,14}$", phone) or (phone.startswith("+91") and not re.match(r"^\+91[6-9][0-9]{9}$", phone)):
        raise serializers.ValidationError("Enter a valid mobile number, e.g. 98450 12345.")
    return phone


class OncePerResponse:
    """For details many bookings share (workshop, package, staff): rendered once per response, then reused."""

    def to_representation(self, instance):
        done = self.__dict__.setdefault("_rendered", {})
        if instance.pk not in done:
            done[instance.pk] = super().to_representation(instance)
        return done[instance.pk]


class SharedCarBrandSerializer(OncePerResponse, CarBrandSerializer):
    pass


class SharedCarModelSerializer(OncePerResponse, CarModelSerializer):
    pass


class SharedCarVariantSerializer(OncePerResponse, CarVariantSerializer):
    pass


class BookedVehicleSerializer(VehicleSerializer):
    car_brand_details = SharedCarBrandSerializer(source="car_brand", read_only=True)
    car_model_details = SharedCarModelSerializer(source="car_model", read_only=True)
    car_variant_details = SharedCarVariantSerializer(source="car_variant", read_only=True)


class SharedServiceTypeSerializer(OncePerResponse, ServiceTypeSerializer):
    pass


class SharedServiceCenterSerializer(OncePerResponse, ServiceCenterSerializer):
    pass


class SharedStaffContactSerializer(OncePerResponse, StaffContactSerializer):
    pass


class ServiceBookingSerializer(ModelSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    customer_phone = serializers.SerializerMethodField()
    coupon_code = serializers.CharField(source="coupon.code", read_only=True, default="")
    customer_name = serializers.CharField(source="customer.get_full_name", read_only=True)
    vehicle_details = BookedVehicleSerializer(source="vehicle", read_only=True)
    service_type_details = SharedServiceTypeSerializer(source="service_type", read_only=True)
    service_center_details = SharedServiceCenterSerializer(source="service_center", read_only=True)
    assigned_driver_details = SharedStaffContactSerializer(source="assigned_driver", read_only=True)
    assigned_mechanic_details = SharedStaffContactSerializer(source="assigned_mechanic", read_only=True)
    has_review = serializers.SerializerMethodField()
    estimated_total = serializers.SerializerMethodField()

    def get_estimated_total(self, obj):
        """What the customer will pay as things stand: after the coupon and with GST, like the invoice."""
        net = max(Decimal("0"), Decimal(str(obj.estimated_cost or 0)) - Decimal(str(obj.coupon_discount or 0)))
        return str((net * (1 + GST_RATE)).quantize(Decimal("0.01")))

    def get_has_review(self, obj):
        known = getattr(obj, "review_exists", None)  # loaded with the list (api/querysets.py)
        return ServiceReview.objects.filter(booking_id=obj.pk).exists() if known is None else known

    def get_customer_phone(self, obj):
        # The number confirmed for this booking, else the one on the customer's profile
        return obj.contact_phone or obj.customer.phone

    def validate_contact_phone(self, value):
        if not value and self.instance is None:
            return ""  # the view falls back to the number on the customer's profile
        return valid_contact_phone(value)

    class Meta:
        model = ServiceBooking
        fields = [
            "id",
            "booking_reference",
            "booking_id",
            "customer",
            "customer_email",
            "customer_phone",
            "customer_name",
            "vehicle",
            "vehicle_details",
            "service_type",
            "service_type_details",
            "service_center",
            "service_center_details",
            "assigned_driver",
            "assigned_driver_details",
            "assigned_mechanic",
            "assigned_mechanic_details",
            "pickup_address",
            "pickup_latitude",
            "pickup_longitude",
            "preferred_date",
            "preferred_time",
            "customer_notes",
            "contact_phone",
            "coupon_code",
            "coupon_discount",
            "package_price",
            "estimated_cost",
            "estimated_total",
            "status",
            "handover_otp_verified",
            "delivery_otp_verified",
            "delivered_at",
            "completed_at",
            "pickup_odometer_km",
            "delivery_odometer_km",
            "plate_verified",
            "plate_detected",
            "has_review",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "booking_reference",
            "booking_id",
            "customer",
            "coupon_discount",
            "package_price",
            "handover_otp_verified",
            "delivery_otp_verified",
            "delivered_at",
            "completed_at",
            "pickup_odometer_km",
            "delivery_odometer_km",
            "plate_verified",
            "plate_detected",
            "created_at",
            "updated_at",
        ]

    def validate_vehicle(self, value):
        request = self.context.get("request")
        if request and request.user and request.user.role != UserRole.ADMIN and not request.user.is_superuser:
            if value.customer != request.user:
                raise serializers.ValidationError("Selected vehicle does not belong to you.")
        return value

    def validate_customer_notes(self, value):
        # This marker hides generated demo bookings from staff; a customer must not be able to use it
        if value and value.lstrip().startswith(SYNTHETIC_MARKER):
            raise serializers.ValidationError("Please reword your notes.")
        return value

    def validate_pickup_latitude(self, value):
        if value is not None:
            if value < -90.0 or value > 90.0:
                raise serializers.ValidationError("Latitude must be between -90.0 and 90.0 degrees.")
        return value

    def validate_pickup_longitude(self, value):
        if value is not None:
            if value < -180.0 or value > 180.0:
                raise serializers.ValidationError("Longitude must be between -180.0 and 180.0 degrees.")
        return value


class StaffBookingSerializer(ServiceBookingSerializer):
    """
    A booking as its driver or mechanic sees it. Mechanics work on the car and don't need the
    customer's address or number; drivers need them only until the car is handed back.
    """

    CONTACT_FIELDS = ("customer_phone", "contact_phone", "pickup_address", "pickup_latitude", "pickup_longitude")

    def to_representation(self, booking):
        data = super().to_representation(booking)
        data.pop("customer_email", None)
        if data.get("vehicle_details"):
            data["vehicle_details"].pop("customer_email", None)
        if self.context.get("staff_role") != UserRole.DRIVER or booking.status == BookingStatus.COMPLETED:
            data.update(dict.fromkeys(self.CONTACT_FIELDS))
        return data


class DriverLocationSerializer(ModelSerializer):
    driver_email = serializers.CharField(source="driver.email", read_only=True)

    class Meta:
        model = DriverLocation
        fields = ["id", "booking", "driver", "driver_email", "latitude", "longitude", "timestamp"]
        read_only_fields = ["id", "driver", "timestamp"]


# Rupees. Far above any real repair; stops typing errors and totals too large to store
MAX_REPAIR_COST = 1_000_000


class ServiceInspectionSerializer(ModelSerializer):
    mechanic_name = serializers.CharField(source="mechanic.get_full_name", read_only=True)

    class Meta:
        model = ServiceInspection
        fields = [
            "id",
            "booking",
            "mechanic",
            "mechanic_name",
            "inspection_notes",
            "issue_description",
            "severity",
            "estimated_additional_cost",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "mechanic", "created_at", "updated_at"]
        extra_kwargs = {"estimated_additional_cost": {"min_value": 0, "max_value": MAX_REPAIR_COST}}


MAX_EVIDENCE_BYTES = 25 * 1024 * 1024
EVIDENCE_CONTENT_TYPES = {
    "image/jpeg": "PHOTO",
    "image/png": "PHOTO",
    "image/webp": "PHOTO",
    "video/mp4": "VIDEO",
    "video/quicktime": "VIDEO",
    "video/webm": "VIDEO",
}

EVIDENCE_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}


def _evidence_content_matches(upload, content_type: str) -> bool:
    """Checks the bytes, not just the browser-supplied content type."""
    try:
        if content_type.startswith("image/"):
            from PIL import Image

            with Image.open(upload) as img:
                img.verify()
                return Image.MIME.get(img.format) == content_type
        head = upload.read(12)
        if content_type == "video/webm":
            return head[:4] == b"\x1a\x45\xdf\xa3"
        return head[4:8] == b"ftyp"  # MP4 / QuickTime
    except Exception:
        return False
    finally:
        upload.seek(0)


class RepairEvidenceSerializer(ModelSerializer):
    mechanic_name = serializers.CharField(source="mechanic.get_full_name", read_only=True)

    class Meta:
        model = RepairEvidence
        fields = [
            "id",
            "booking",
            "mechanic",
            "mechanic_name",
            "issue_title",
            "description",
            "media_type",
            "file",
            "file_url",
            "created_at",
        ]
        read_only_fields = ["id", "mechanic", "created_at"]

    def validate(self, attrs):
        upload = attrs.get("file")
        url = (attrs.get("file_url") or "").strip()
        if not upload and not url:
            raise serializers.ValidationError({"file": "Attach a photo or video of the fault."})
        if upload:
            content_type = getattr(upload, "content_type", "") or ""
            if content_type not in EVIDENCE_CONTENT_TYPES:
                raise serializers.ValidationError({"file": "Upload a JPEG, PNG or WebP photo, or an MP4, MOV or WebM video."})
            if upload.size > MAX_EVIDENCE_BYTES:
                raise serializers.ValidationError({"file": "File is too large (max 25 MB)."})
            if not _evidence_content_matches(upload, content_type):
                raise serializers.ValidationError({"file": "The file content does not match its type."})
            # Never keep the uploaded name: a fixed extension stops e.g. "x.html" being served as a page.
            upload.name = f"{uuid.uuid4().hex}{EVIDENCE_EXTENSIONS[content_type]}"
            attrs["media_type"] = EVIDENCE_CONTENT_TYPES[content_type]
        elif not url.startswith("https://"):
            raise serializers.ValidationError({"file_url": "Enter a full https link to the media."})
        return attrs


MAX_CONDITION_PHOTO_BYTES = 10 * 1024 * 1024
PHOTO_CONTENT_TYPES = {k for k, v in EVIDENCE_CONTENT_TYPES.items() if v == "PHOTO"}


def checked_photo(upload):
    """A real JPEG, PNG or WebP photo of a sensible size, renamed so its address can't be guessed."""
    content_type = getattr(upload, "content_type", "") or ""
    if content_type not in PHOTO_CONTENT_TYPES:
        raise serializers.ValidationError("Upload a JPEG, PNG or WebP photo.")
    if upload.size > MAX_CONDITION_PHOTO_BYTES:
        raise serializers.ValidationError("Photo is too large (max 10 MB).")
    if not _evidence_content_matches(upload, content_type):
        raise serializers.ValidationError("The file content does not match its type.")
    upload.name = f"{uuid.uuid4().hex}{EVIDENCE_EXTENSIONS[content_type]}"
    return upload


class VehicleConditionPhotoSerializer(ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.get_full_name", read_only=True)

    class Meta:
        model = VehicleConditionPhoto
        fields = ["id", "booking", "uploaded_by", "uploaded_by_name", "stage", "angle", "file", "notes", "created_at"]
        read_only_fields = ["id", "booking", "uploaded_by", "stage", "created_at"]

    def validate_file(self, upload):
        return checked_photo(upload)


class RepairRequestSerializer(ModelSerializer):
    mechanic_name = serializers.CharField(source="mechanic.get_full_name", read_only=True)
    bill = serializers.SerializerMethodField()

    def get_bill(self, obj):
        """The full amount approving this adds to the invoice: the repair, its labour and GST."""
        return {k: str(v) for k, v in extra_repair_total(obj.additional_cost or obj.estimated_cost, obj.estimated_extra_hours).items()}

    class Meta:
        model = RepairRequest
        fields = [
            "id",
            "booking",
            "mechanic",
            "mechanic_name",
            "issue_title",
            "description",
            "additional_cost",
            "estimated_cost",
            "estimated_extra_hours",
            "bill",
            "status",
            "customer_response",
            "responded_at",
            "created_at",
        ]
        # customer_response is the customer's own answer: the mechanic must not be able to write it
        read_only_fields = ["id", "mechanic", "status", "customer_response", "responded_at", "created_at"]
        # A negative cost would lower the customer's bill
        extra_kwargs = {
            "additional_cost": {"min_value": 0, "max_value": MAX_REPAIR_COST},
            "estimated_cost": {"min_value": 0, "max_value": MAX_REPAIR_COST},
            "estimated_extra_hours": {"min_value": 0, "max_value": 200},
        }


class RepairCostEstimateInputSerializer(serializers.Serializer):
    vehicle = serializers.IntegerField(required=True)
    service_type = serializers.IntegerField(required=False, allow_null=True)
    issue_description = serializers.CharField(required=True, min_length=5)
    severity = serializers.ChoiceField(
        choices=["LOW", "MEDIUM", "HIGH", "CRITICAL"], default="MEDIUM"
    )
    estimated_labor_hours = serializers.DecimalField(
        max_digits=5, decimal_places=1, required=False, default=1.5, min_value=0, max_value=200
    )


class RepairCostEstimateSerializer(ModelSerializer):
    class Meta:
        model = RepairCostEstimate
        fields = [
            "id",
            "booking",
            "repair_request",
            "vehicle",
            "service_type",
            "issue_description",
            "severity",
            "estimated_min_cost",
            "estimated_max_cost",
            "estimated_labor_hours",
            "estimation_source",
            "explanation",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class InvoiceItemSerializer(ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = [
            "id",
            "description",
            "item_type",
            "quantity",
            "unit_price",
            "total_price",
        ]


class PaymentSerializer(ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "amount",
            "method",
            "status",
            "provider",
            "transaction_id",
            "payer_reference",
            "failure_reason",
            "refund_id",
            "refund_reason",
            "refunded_at",
            "created_at",
        ]
        read_only_fields = fields


class InvoiceSerializer(ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    customer_name = serializers.SerializerMethodField()
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    service_center_name = serializers.CharField(source="service_center.name", read_only=True)
    vehicle_details = VehicleSerializer(source="vehicle", read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "invoice_number",
            "booking",
            "booking_reference",
            "customer",
            "customer_name",
            "customer_email",
            "customer_phone",
            "vehicle",
            "vehicle_details",
            "service_center",
            "service_center_name",
            "subtotal",
            "additional_repairs_total",
            "labor_total",
            "tax",
            "discount",
            "grand_total",
            "base_amount",
            "additional_repairs_amount",
            "tax_amount",
            "discount_amount",
            "total_amount",
            "payment_status",
            "invoice_status",
            "issued_at",
            "created_at",
            "updated_at",
            "items",
            "payments",
        ]
        read_only_fields = ["id", "invoice_number", "issued_at", "created_at", "updated_at"]

    def get_customer_name(self, obj):
        if obj.customer:
            return obj.customer.get_full_name() or obj.customer.username or obj.customer.email.split("@")[0]
        return ""


class CarHealthScoreSerializer(ModelSerializer):
    vehicle_details = VehicleSerializer(source="vehicle", read_only=True)

    class Meta:
        model = CarHealthScore
        fields = [
            "id",
            "vehicle",
            "vehicle_details",
            "score",
            "previous_score",
            "service_count",
            "recent_service_count",
            "maintenance_compliance",
            "critical_issue_count",
            "warning_issue_count",
            "resolved_issue_count",
            "explanation",
            "calculated_at",
        ]
        read_only_fields = ["id", "calculated_at"]


class ServiceReviewSerializer(ModelSerializer):
    reviewer = serializers.SerializerMethodField()
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)

    class Meta:
        model = ServiceReview
        fields = [
            "id", "booking", "booking_reference", "reviewer", "service_center", "driver",
            "center_rating", "driver_rating", "comment", "created_at",
        ]
        read_only_fields = ["id", "booking", "service_center", "driver", "created_at"]

    def get_reviewer(self, obj):
        # Public reviews show only a first name and last initial
        user = obj.customer
        if is_deleted_account(user):
            return "Former customer"
        first = (user.first_name or user.username or "Customer").split()[0]
        return f"{first} {user.last_name[:1]}.".strip() if user.last_name else first


class PublicReviewSerializer(ServiceReviewSerializer):
    """Reviews anyone can read: nothing that links them to a booking or a driver."""

    class Meta:
        model = ServiceReview
        fields = ["id", "reviewer", "center_rating", "driver_rating", "comment", "created_at"]


class NotificationSerializer(ModelSerializer):
    type = serializers.CharField(source="notification_type", read_only=True)
    body = serializers.CharField(source="message", read_only=True)
    read = serializers.BooleanField(source="is_read", read_only=True)
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "user",
            "booking",
            "booking_reference",
            "notification_type",
            "type",
            "title",
            "message",
            "body",
            "read",
            "is_read",
            "metadata",
            "created_at",
        ]
        read_only_fields = ["id", "user", "created_at"]



