from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models.functions import Upper
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
import uuid


class UserRole(models.TextChoices):
    CUSTOMER = "CUSTOMER", _("Customer")
    # Retired: admins now do the manager's work. Kept only so old accounts still load; they cannot sign in.
    SERVICE_CENTER_MANAGER = "SERVICE_CENTER_MANAGER", _("Manager (retired role)")
    DRIVER = "DRIVER", _("Driver / Valet")
    MECHANIC = "MECHANIC", _("Mechanic")
    ADMIN = "ADMIN", _("Admin")


class UserManager(DjangoUserManager):
    def get_queryset(self):
        # The photo is loaded only where it is used, not with every request and list row
        return super().get_queryset().defer("avatar")


class User(AbstractUser):
    objects = UserManager()

    role = models.CharField(
        max_length=30, choices=UserRole.choices, default=UserRole.CUSTOMER
    )
    phone = models.CharField(max_length=15, unique=True, null=True, blank=True)
    email = models.EmailField(unique=True)

    # True once the email was confirmed (signed in with Google) or the account was created by staff/demo
    is_verified = models.BooleanField(default=False)

    # Password sign-in: failed attempts in a row, and a temporary lock after too many
    password_attempts = models.PositiveIntegerField(default=0)
    password_locked_until = models.DateTimeField(null=True, blank=True)

    # What the person agreed to when creating the account, and when (empty for accounts from before this was asked)
    terms_accepted_at = models.DateTimeField(null=True, blank=True, editable=False)
    terms_version = models.CharField(max_length=40, blank=True, default="", editable=False)
    adult_confirmed_at = models.DateTimeField(null=True, blank=True, editable=False)
    # "Your car is due for service" messages; can be turned off in the account page or with the link in each message
    service_reminders = models.BooleanField(default=True)

    # Profile photo: a small square JPEG kept in the database (so it works on hosts without a
    # disk), served at /api/avatars/<token>.jpg. A new token per upload changes the address.
    avatar = models.BinaryField(null=True, blank=True, editable=False)
    avatar_token = models.CharField(max_length=32, blank=True, default="", db_index=True)

    def has_password(self):
        """
        Accounts made through the old OTP sign-in have an empty password field, which Django still
        counts as "usable"; treat those (and Google-only accounts) as having no password.
        """
        return bool(self.password) and self.has_usable_password()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta(AbstractUser.Meta):
        indexes = [models.Index(Upper("email"), name="user_email_any_case")]  # sign-in ignores upper/lower case

    def __str__(self):
        return f"{self.email} ({self.role})"


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="customer_profile"
    )

    def __str__(self):
        return f"Customer Profile: {self.user.email}"


class CarBrand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    logo = models.ImageField(upload_to="brand_logos/", null=True, blank=True)
    logo_url = models.CharField(max_length=500, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["name"], name="unique_car_brand_name")
        ]

    def __str__(self):
        return self.name


class CarModel(models.Model):
    class BodyType(models.TextChoices):
        HATCHBACK = "Hatchback", _("Hatchback")
        SEDAN = "Sedan", _("Sedan")
        SUV = "SUV", _("SUV")
        MUV = "MUV", _("MUV")
        COUPE = "Coupe", _("Coupe")
        CONVERTIBLE = "Convertible", _("Convertible")
        EV = "EV", _("Electric Vehicle")

    brand = models.ForeignKey(CarBrand, on_delete=models.CASCADE, related_name="models")
    name = models.CharField(max_length=100)
    body_type = models.CharField(
        max_length=30, choices=BodyType.choices, default=BodyType.HATCHBACK
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["brand", "name"], name="unique_car_model_per_brand")
        ]

    def __str__(self):
        return f"{self.brand.name} {self.name}"


class CarVariant(models.Model):
    class FuelType(models.TextChoices):
        PETROL = "Petrol", _("Petrol")
        DIESEL = "Diesel", _("Diesel")
        CNG = "CNG", _("CNG")
        ELECTRIC = "Electric", _("Electric")
        HYBRID = "Hybrid", _("Hybrid")

    class Transmission(models.TextChoices):
        MANUAL = "Manual", _("Manual")
        AUTOMATIC = "Automatic", _("Automatic")
        AMT = "AMT", _("AMT")
        CVT = "CVT", _("CVT")
        DCT = "DCT", _("DCT")

    model = models.ForeignKey(CarModel, on_delete=models.CASCADE, related_name="variants")
    name = models.CharField(max_length=100)
    fuel_type = models.CharField(
        max_length=20, choices=FuelType.choices, default=FuelType.PETROL
    )
    transmission = models.CharField(
        max_length=20, choices=Transmission.choices, default=Transmission.MANUAL
    )
    engine = models.CharField(max_length=50, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["model", "name"], name="unique_car_variant_per_model")
        ]

    def __str__(self):
        return f"{self.model.brand.name} {self.model.name} {self.name}"


class NumberSequence(models.Model):
    """The last number given out, e.g. for booking references of one year."""

    name = models.CharField(max_length=30, unique=True)
    value = models.PositiveIntegerField(default=0)

    @classmethod
    def next(cls, prefix, existing) -> int:
        """
        The next number for `prefix` (such as "SDV-2026-"). The locked row makes simultaneous requests
        queue up, so two can't get the same number, and a deleted record's number is never reused.
        `existing` is only read the first time: the numbers already in use.
        """
        with transaction.atomic():
            row = cls.objects.select_for_update().filter(name=prefix).first()
            if row is None:
                used = [int(text.rsplit("-", 1)[-1]) for text in existing if text.rsplit("-", 1)[-1].isdigit()]
                cls.objects.get_or_create(name=prefix, defaults={"value": max(used, default=0)})
                row = cls.objects.select_for_update().get(name=prefix)
            row.value += 1
            row.save(update_fields=["value"])
            return row.value


class NotDeletedManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at=None)


class SoftDeleteModel(models.Model):
    """
    "Deleting" only hides the record: `objects` leaves it out, `all_objects` has everything. An admin
    can restore it in the Django admin site. Invoices and payments that point to it stay readable.
    """

    deleted_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = NotDeletedManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def soft_delete(self):
        self.deleted_at = timezone.now()
        self.save()

    def restore(self):
        self.deleted_at = None
        self.save()


class Vehicle(SoftDeleteModel):
    class FuelType(models.TextChoices):
        PETROL = "Petrol", _("Petrol")
        DIESEL = "Diesel", _("Diesel")
        CNG = "CNG", _("CNG")
        ELECTRIC = "Electric", _("Electric")
        HYBRID = "Hybrid", _("Hybrid")

    customer = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="vehicles"
    )
    car_brand = models.ForeignKey(
        CarBrand, on_delete=models.SET_NULL, null=True, blank=True, related_name="customer_vehicles"
    )
    car_model = models.ForeignKey(
        CarModel, on_delete=models.SET_NULL, null=True, blank=True, related_name="customer_vehicles"
    )
    car_variant = models.ForeignKey(
        CarVariant, on_delete=models.SET_NULL, null=True, blank=True, related_name="customer_vehicles"
    )
    brand = models.CharField(max_length=100, blank=True, default="")
    model = models.CharField(max_length=100, blank=True, default="")
    variant_name = models.CharField(max_length=100, blank=True, default="")
    nickname = models.CharField(max_length=100, blank=True, default="")
    year = models.PositiveIntegerField(default=2021)
    fuel_type = models.CharField(
        max_length=20, choices=FuelType.choices, default=FuelType.PETROL
    )
    registration_number = models.CharField(max_length=20, db_index=True)
    # The same number while the car is active, empty once deleted, so that the car can be added again
    active_registration = models.CharField(max_length=20, unique=True, null=True, editable=False)
    color = models.CharField(max_length=30, blank=True, default="")
    # Latest odometer reading we know of (from the customer or a driver's pickup/delivery reading).
    odometer_km = models.PositiveIntegerField(null=True, blank=True)
    image = models.ImageField(upload_to="vehicle_images/", null=True, blank=True)
    image_url = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.car_brand and not self.brand:
            self.brand = self.car_brand.name
        if self.car_model and not self.model:
            self.model = self.car_model.name
        if self.car_variant:
            if not self.variant_name:
                self.variant_name = self.car_variant.name
            if not self.fuel_type or self.fuel_type == Vehicle.FuelType.PETROL:
                self.fuel_type = self.car_variant.fuel_type
        if not self.nickname:
            self.nickname = f"{self.brand} {self.model}".strip() or "My Vehicle"
        self.active_registration = None if self.deleted_at else self.registration_number
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.brand} {self.model} ({self.registration_number})"


class ServiceType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, default="")
    # Used only for cars without a price of their own (see ServicePrice)
    base_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    estimated_duration = models.CharField(max_length=50, default="2 hours")
    for_electric = models.BooleanField(default=True, help_text="Untick for work an electric car doesn't need, such as an oil change.")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} (₹{self.base_price})"


class ServicePrice(models.Model):
    """What a package costs for one car model, before GST."""

    service_type = models.ForeignKey(ServiceType, on_delete=models.CASCADE, related_name="prices")
    car_model = models.ForeignKey(CarModel, on_delete=models.CASCADE, related_name="service_prices")
    fuel_type = models.CharField(
        max_length=20, choices=Vehicle.FuelType.choices, blank=True, default="",
        help_text="Leave empty for every fuel. A price with a fuel wins over one without.",
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["car_model__brand__name", "car_model__name", "service_type__name"]
        constraints = [
            models.UniqueConstraint(fields=["service_type", "car_model", "fuel_type"], name="one_price_per_service_and_car"),
        ]

    def __str__(self):
        return f"{self.car_model}, {self.service_type.name}: ₹{self.price}"


class ServiceCenter(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="service_center_profile",
    )
    name = models.CharField(max_length=150)
    address = models.TextField()
    # A number as printed for customers, e.g. "+91 80 2525 1111" (with spaces)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    latitude = models.FloatField(default=12.9716)
    longitude = models.FloatField(default=77.5946)
    # The average of real customer reviews, set when one is written; empty until then
    rating = models.FloatField(null=True, blank=True, editable=False)
    # Pickups the center can handle in each time slot (roughly its number of drivers).
    slot_capacity = models.PositiveIntegerField(default=3)
    is_active = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.active = self.is_active
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Employee(models.Model):
    class EmployeeType(models.TextChoices):
        VALET = "VALET", _("Pickup Valet")
        MECHANIC = "MECHANIC", _("Mechanic")
        MANAGER = "MANAGER", _("Manager")

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="employee_profile"
    )
    service_center = models.ForeignKey(
        ServiceCenter, on_delete=models.CASCADE, related_name="employees"
    )
    employee_type = models.CharField(
        max_length=20, choices=EmployeeType.choices, default=EmployeeType.VALET
    )
    speciality = models.CharField(max_length=100, blank=True, default="")
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.email} - {self.employee_type}"


class Service(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField()
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_duration_hours = models.PositiveIntegerField(default=2)
    service_center = models.ForeignKey(
        ServiceCenter,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="services",
    )

    def __str__(self):
        return f"{self.name} (₹{self.base_price})"


class BookingStatus(models.TextChoices):
    PENDING = "Pending", _("Pending")
    CONFIRMED = "Confirmed", _("Confirmed")
    PICKUP_SCHEDULED = "Pickup Scheduled", _("Pickup Scheduled")
    VEHICLE_PICKED_UP = "Vehicle Picked Up", _("Vehicle Picked Up")
    IN_SERVICE = "In Service", _("In Service")
    READY_FOR_DELIVERY = "Ready for Delivery", _("Ready for Delivery")
    OUT_FOR_DELIVERY = "Out for Delivery", _("Out for Delivery")
    COMPLETED = "Completed", _("Completed")
    CANCELLED = "Cancelled", _("Cancelled")


class ServiceBooking(SoftDeleteModel):
    booking_reference = models.CharField(max_length=30, unique=True, null=True, blank=True, editable=False)
    booking_id = models.CharField(max_length=30, unique=True, editable=False)
    customer = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="bookings"
    )
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="bookings"
    )
    service_type = models.ForeignKey(
        ServiceType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings",
    )
    service_center = models.ForeignKey(
        ServiceCenter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings",
    )
    service = models.ForeignKey(
        Service,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings",
    )
    service_type_name = models.CharField(max_length=100, blank=True, default="")
    problem_description = models.TextField(blank=True, default="")
    pickup_address = models.TextField()
    pickup_latitude = models.FloatField(null=True, blank=True)
    pickup_longitude = models.FloatField(null=True, blank=True)
    preferred_date = models.DateField(null=True, blank=True)
    preferred_time = models.CharField(max_length=30, blank=True, default="10:00 AM")
    customer_notes = models.TextField(blank=True, default="")
    # Number the driver calls at pickup; confirmed by the customer on the booking form.
    contact_phone = models.CharField(max_length=16, blank=True, default="")
    # Coupon applied at booking. The discount is fixed then, so later coupon edits don't change it.
    coupon = models.ForeignKey("Coupon", on_delete=models.SET_NULL, null=True, blank=True, related_name="bookings")
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    pickup_scheduled_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=35, choices=BookingStatus.choices, default=BookingStatus.PENDING
    )
    # The package's price for this car on the day of booking; later price changes don't touch it.
    # Empty on bookings made before prices depended on the car
    package_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, editable=False)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_cost_min = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_cost_max = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    assigned_driver = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="driver_bookings",
    )
    assigned_mechanic = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mechanic_bookings",
    )
    handover_otp = models.CharField(max_length=6, blank=True, default="")
    handover_otp_verified = models.BooleanField(default=False)
    handover_otp_expires_at = models.DateTimeField(null=True, blank=True)
    handover_otp_attempts = models.PositiveIntegerField(default=0)
    # Return trip: the customer gives this code to the driver when the car is handed back.
    delivery_otp = models.CharField(max_length=6, blank=True, default="")
    delivery_otp_verified = models.BooleanField(default=False)
    delivery_otp_expires_at = models.DateTimeField(null=True, blank=True)
    delivery_otp_attempts = models.PositiveIntegerField(default=0)
    delivered_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Odometer readings taken by the driver, so the customer can see how far the car was driven.
    pickup_odometer_km = models.PositiveIntegerField(null=True, blank=True)
    delivery_odometer_km = models.PositiveIntegerField(null=True, blank=True)
    # Set when the driver's photo of the number plate matched the registration on the booking.
    plate_verified = models.BooleanField(default=False)
    plate_detected = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            prefix = f"SDV-{timezone.localdate().year}-"
            used = ServiceBooking.all_objects.filter(booking_reference__startswith=prefix)
            number = NumberSequence.next(prefix, used.values_list("booking_reference", flat=True))
            self.booking_reference = f"{prefix}{number:06d}"
        if not self.booking_id:
            self.booking_id = self.booking_reference
        if self.service_type:
            if not self.service_type_name:
                self.service_type_name = self.service_type.name
            if self._state.adding and self.package_price is None:
                from .pricing import package_price  # it needs the models above

                self.package_price = package_price(self.vehicle, self.service_type)
            if not self.estimated_cost or self.estimated_cost == 0:
                self.estimated_cost = self.service_type.base_price if self.package_price is None else self.package_price
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.booking_reference} - {self.status}"

    class Meta:
        indexes = [
            models.Index(fields=["-created_at"], name="booking_newest"),
            models.Index(fields=["customer", "-created_at"], name="booking_customer_newest"),
            models.Index(fields=["assigned_driver", "-created_at"], name="booking_driver_newest"),
            models.Index(fields=["assigned_mechanic", "-created_at"], name="booking_mechanic_newest"),
            models.Index(fields=["service_center", "preferred_date"], name="booking_center_day"),  # free slots
        ]


class PickupAssignment(models.Model):
    class AssignmentStatus(models.TextChoices):
        ASSIGNED = "ASSIGNED", _("Assigned")
        EN_ROUTE_PICKUP = "EN_ROUTE_PICKUP", _("En Route for Pickup")
        PICKED_UP = "PICKED_UP", _("Picked Up")
        EN_ROUTE_DELIVERY = "EN_ROUTE_DELIVERY", _("En Route for Delivery")
        DELIVERED = "DELIVERED", _("Delivered")

    booking = models.OneToOneField(
        ServiceBooking, on_delete=models.CASCADE, related_name="pickup_assignment"
    )
    employee = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="assigned_pickups"
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=25, choices=AssignmentStatus.choices, default=AssignmentStatus.ASSIGNED
    )

    def __str__(self):
        return f"Assignment for {self.booking.booking_reference} to {self.employee.email}"


class DriverLocation(models.Model):
    driver = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="driver_locations"
    )
    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.CASCADE, related_name="driver_locations"
    )
    latitude = models.FloatField()
    longitude = models.FloatField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [  # the largest table: a point every few seconds per trip
            models.Index(fields=["booking", "-timestamp"], name="gps_booking_newest"),
            models.Index(fields=["driver", "-timestamp"], name="gps_driver_newest"),
        ]

    def __str__(self):
        return f"Loc for {self.booking.booking_reference} by {self.driver.email} at {self.timestamp}"


# Alias for backward compatibility
LocationTracking = DriverLocation


class ServiceInspection(models.Model):
    class SeverityLevel(models.TextChoices):
        LOW = "LOW", _("Low")
        MEDIUM = "MEDIUM", _("Medium")
        HIGH = "HIGH", _("High")
        CRITICAL = "CRITICAL", _("Critical")

    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.CASCADE, related_name="inspections"
    )
    mechanic = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="conducted_inspections"
    )
    inspection_notes = models.TextField()
    issue_description = models.TextField(blank=True, default="")
    severity = models.CharField(
        max_length=15, choices=SeverityLevel.choices, default=SeverityLevel.MEDIUM
    )
    estimated_additional_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Inspection for {self.booking.booking_reference} by {self.mechanic.email}"


class RepairEvidence(models.Model):
    class MediaType(models.TextChoices):
        PHOTO = "PHOTO", _("Photo")
        VIDEO = "VIDEO", _("Video")

    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.CASCADE, related_name="evidence_items"
    )
    mechanic = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="uploaded_evidence"
    )
    issue_title = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    media_type = models.CharField(
        max_length=10, choices=MediaType.choices, default=MediaType.PHOTO
    )
    file = models.FileField(upload_to="repair_evidence/", null=True, blank=True)
    file_url = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Evidence {self.issue_title} for {self.booking.booking_reference}"


class VehicleConditionPhoto(models.Model):
    """Photos the driver takes at pickup and again at delivery, so any new damage is visible."""

    class Stage(models.TextChoices):
        PICKUP = "PICKUP", _("Pickup")
        DELIVERY = "DELIVERY", _("Delivery")

    class Angle(models.TextChoices):
        FRONT = "FRONT", _("Front")
        REAR = "REAR", _("Rear")
        LEFT = "LEFT", _("Left side")
        RIGHT = "RIGHT", _("Right side")
        INTERIOR = "INTERIOR", _("Interior")
        ODOMETER = "ODOMETER", _("Odometer")
        OTHER = "OTHER", _("Other / close-up")

    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.CASCADE, related_name="condition_photos"
    )
    uploaded_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="condition_photos"
    )
    stage = models.CharField(max_length=10, choices=Stage.choices)
    angle = models.CharField(max_length=10, choices=Angle.choices, default=Angle.OTHER)
    file = models.FileField(upload_to="condition_photos/")
    notes = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.stage} {self.angle} photo for {self.booking.booking_reference}"


class RepairRequestStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    APPROVED = "APPROVED", _("Approved")
    REJECTED = "REJECTED", _("Rejected")


class RepairRequest(models.Model):
    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.CASCADE, related_name="repair_requests"
    )
    mechanic = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="created_repair_requests"
    )
    issue_title = models.CharField(max_length=150)
    description = models.TextField()
    additional_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_extra_hours = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=15, choices=RepairRequestStatus.choices, default=RepairRequestStatus.PENDING
    )
    customer_response = models.TextField(blank=True, default="")
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.estimated_cost or self.estimated_cost == 0:
            self.estimated_cost = self.additional_cost
        elif not self.additional_cost or self.additional_cost == 0:
            self.additional_cost = self.estimated_cost
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Repair: {self.issue_title} for {self.booking.booking_reference} ({self.status})"



class EstimationSource(models.TextChoices):
    AI = "AI", _("AI")
    ML = "ML", _("Learned model")
    RULE_BASED = "RULE_BASED", _("Rule-Based")
    MANUAL = "MANUAL", _("Manual")


class RepairCostEstimate(models.Model):
    booking = models.ForeignKey(
        ServiceBooking,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cost_estimates",
    )
    repair_request = models.ForeignKey(
        RepairRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cost_estimates",
    )
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="repair_cost_estimates"
    )
    service_type = models.ForeignKey(
        ServiceType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="repair_cost_estimates",
    )
    issue_description = models.TextField()
    severity = models.CharField(max_length=20, default="MEDIUM")
    estimated_min_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_max_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_labor_hours = models.DecimalField(max_digits=5, decimal_places=1, default=1.0)
    estimation_source = models.CharField(
        max_length=20, choices=EstimationSource.choices, default=EstimationSource.AI
    )
    explanation = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Estimate for {self.vehicle}: ₹{self.estimated_min_cost}–₹{self.estimated_max_cost} ({self.estimation_source})"


class CostModel(models.Model):
    """A repair-cost regression trained on billed repairs (see ml_cost_model.py). One is active at a time."""

    trained_at = models.DateTimeField(auto_now_add=True)
    n_samples = models.PositiveIntegerField()
    # Percentage of training repairs that came from the demo data generator, not real jobs
    synthetic_share = models.FloatField(default=0)
    features = models.JSONField()
    weights = models.JSONField()
    feature_mean = models.JSONField()
    feature_std = models.JSONField()
    residual_q10 = models.FloatField()
    residual_q90 = models.FloatField()
    metrics = models.JSONField(default=dict)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["-trained_at"]

    def __str__(self):
        return f"Cost model {self.trained_at:%Y-%m-%d %H:%M} ({self.n_samples} samples)"


class InvoiceStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    ISSUED = "ISSUED", _("Issued")
    PAID = "PAID", _("Paid")
    CANCELLED = "CANCELLED", _("Cancelled")


class Invoice(models.Model):
    class PaymentStatus(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        PAID = "PAID", _("Paid")
        FAILED = "FAILED", _("Failed")
        REFUNDED = "REFUNDED", _("Refunded")

    invoice_number = models.CharField(max_length=40, unique=True, editable=False)
    booking = models.OneToOneField(
        ServiceBooking, on_delete=models.CASCADE, related_name="invoice"
    )
    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="invoices",
        null=True,
        blank=True,
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.CASCADE,
        related_name="invoices",
        null=True,
        blank=True,
    )
    service_center = models.ForeignKey(
        ServiceCenter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices",
    )

    # Breakdown fields
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    additional_repairs_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    labor_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Legacy alias fields for backward compatibility
    base_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    additional_repairs_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    payment_status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    invoice_status = models.CharField(
        max_length=20, choices=InvoiceStatus.choices, default=InvoiceStatus.ISSUED
    )
    issued_at = models.DateTimeField(default=timezone.now)
    # Latest Razorpay order created for this invoice (empty with other gateways)
    razorpay_order_id = models.CharField(max_length=40, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="invoice_newest"),
            models.Index(fields=["customer", "-created_at"], name="invoice_customer_newest"),
        ]

    def save(self, *args, **kwargs):
        if self.booking:
            if not self.customer_id:
                self.customer = self.booking.customer
            if not self.vehicle_id:
                self.vehicle = self.booking.vehicle
            if not self.service_center_id:
                self.service_center = self.booking.service_center

        if not self.invoice_number:
            prefix = f"SDV-INV-{timezone.localdate().year}-"
            used = Invoice.objects.filter(invoice_number__startswith=prefix)
            number = NumberSequence.next(prefix, used.values_list("invoice_number", flat=True))
            self.invoice_number = f"{prefix}{number:06d}"

        # Keep synchronized
        if self.subtotal and not self.base_amount:
            self.base_amount = self.subtotal
        elif self.base_amount and not self.subtotal:
            self.subtotal = self.base_amount

        if self.additional_repairs_total and not self.additional_repairs_amount:
            self.additional_repairs_amount = self.additional_repairs_total
        elif self.additional_repairs_amount and not self.additional_repairs_total:
            self.additional_repairs_total = self.additional_repairs_amount

        if self.tax and not self.tax_amount:
            self.tax_amount = self.tax
        elif self.tax_amount and not self.tax:
            self.tax = self.tax_amount

        if self.discount and not self.discount_amount:
            self.discount_amount = self.discount
        elif self.discount_amount and not self.discount:
            self.discount = self.discount_amount

        if self.grand_total and not self.total_amount:
            self.total_amount = self.grand_total
        elif self.total_amount and not self.grand_total:
            self.grand_total = self.total_amount

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.invoice_number} (₹{self.grand_total})"


class InvoiceItem(models.Model):
    class ItemType(models.TextChoices):
        SERVICE = "SERVICE", _("Service")
        PART = "PART", _("Part")
        LABOR = "LABOR", _("Labor")
        LABOUR = "LABOUR", _("Labour")
        ADDITIONAL_REPAIR = "ADDITIONAL_REPAIR", _("Additional Repair")
        EXTRA_REPAIR = "EXTRA_REPAIR", _("Extra Repair")
        DISCOUNT = "DISCOUNT", _("Discount")
        OTHER = "OTHER", _("Other")

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="items"
    )
    description = models.CharField(max_length=200)
    item_type = models.CharField(
        max_length=25, choices=ItemType.choices, default=ItemType.SERVICE
    )
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.description} - ₹{self.total_price}"


class Payment(models.Model):
    """One payment attempt against an invoice (successful or failed)."""

    class Method(models.TextChoices):
        UPI = "UPI", _("UPI")
        CARD = "CARD", _("Card")
        NETBANKING = "NETBANKING", _("Net banking")
        WALLET = "WALLET", _("Wallet")
        OTHER = "OTHER", _("Other")

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", _("Success")
        FAILED = "FAILED", _("Failed")
        REFUNDED = "REFUNDED", _("Refunded")

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    provider = models.CharField(max_length=20, default="MOCK")
    transaction_id = models.CharField(max_length=40, unique=True)
    # Masked payer reference only (UPI ID or card last 4); full card numbers are never stored.
    payer_reference = models.CharField(max_length=60, blank=True)
    failure_reason = models.CharField(max_length=200, blank=True)
    # Set when an admin refunds the payment (the whole amount goes back to the customer)
    refund_id = models.CharField(max_length=40, blank=True, default="")
    refund_reason = models.CharField(max_length=200, blank=True, default="")
    refunded_at = models.DateTimeField(null=True, blank=True)
    refunded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="refunds_made")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.transaction_id} {self.status} ₹{self.amount}"


class CarHealthScore(models.Model):
    vehicle = models.OneToOneField(
        Vehicle, on_delete=models.CASCADE, related_name="health_score"
    )
    score = models.IntegerField(default=100)
    previous_score = models.IntegerField(default=100)
    service_count = models.IntegerField(default=0)
    recent_service_count = models.IntegerField(default=0)
    maintenance_compliance = models.CharField(max_length=30, default="Good")
    critical_issue_count = models.IntegerField(default=0)
    warning_issue_count = models.IntegerField(default=0)
    resolved_issue_count = models.IntegerField(default=0)
    explanation = models.TextField(blank=True, default="")
    calculated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-calculated_at"]

    def __str__(self):
        return f"Health Score for {self.vehicle}: {self.score}/100"


class ServiceReview(models.Model):
    """A customer's rating of a completed booking: the service center, and the driver if one was assigned."""

    booking = models.OneToOneField(
        ServiceBooking, on_delete=models.CASCADE, related_name="review"
    )
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reviews")
    service_center = models.ForeignKey(
        ServiceCenter, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviews"
    )
    driver = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="driver_reviews"
    )
    center_rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    driver_rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True, default="", max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.center_rating}/5 for {self.booking.booking_reference}"


class NotificationType(models.TextChoices):
    BOOKING_CREATED = "BOOKING_CREATED", _("Booking Created")
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED", _("Booking Confirmed")
    PICKUP_SCHEDULED = "PICKUP_SCHEDULED", _("Pickup Scheduled")
    DRIVER_ASSIGNED = "DRIVER_ASSIGNED", _("Driver Assigned")
    VEHICLE_PICKED_UP = "VEHICLE_PICKED_UP", _("Vehicle Picked Up")
    SERVICE_STARTED = "SERVICE_STARTED", _("Service Started")
    REPAIR_APPROVAL_REQUIRED = "REPAIR_APPROVAL_REQUIRED", _("Repair Approval Required")
    REPAIR_APPROVED = "REPAIR_APPROVED", _("Repair Approved")
    REPAIR_REJECTED = "REPAIR_REJECTED", _("Repair Rejected")
    SERVICE_COMPLETED = "SERVICE_COMPLETED", _("Service Completed")
    READY_FOR_DELIVERY = "READY_FOR_DELIVERY", _("Ready for Delivery")
    DELIVERY_COMPLETED = "DELIVERY_COMPLETED", _("Delivery Completed")
    INVOICE_GENERATED = "INVOICE_GENERATED", _("Invoice Generated")
    PAYMENT_RECEIVED = "PAYMENT_RECEIVED", _("Payment Received")
    REFUND_ISSUED = "REFUND_ISSUED", _("Refund Issued")
    SERVICE_REMINDER = "SERVICE_REMINDER", _("Service Reminder")
    GENERAL = "GENERAL", _("General")


class Notification(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications"
    )
    booking = models.ForeignKey(
        ServiceBooking,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    notification_type = models.CharField(
        max_length=50, choices=NotificationType.choices, default=NotificationType.GENERAL
    )
    title = models.CharField(max_length=150)
    message = models.TextField(blank=True, default="")
    body = models.TextField(blank=True, default="")
    read = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"], name="notification_user_newest")]

    def save(self, *args, **kwargs):
        if self.message and not self.body:
            self.body = self.message
        elif self.body and not self.message:
            self.message = self.body
        if self.read != self.is_read:
            if self.read:
                self.is_read = True
            elif self.is_read:
                self.read = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Notification to {self.user.email}: {self.title}"


class ServiceHistory(models.Model):
    customer = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="service_histories"
    )
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="service_histories"
    )
    booking = models.ForeignKey(
        ServiceBooking, on_delete=models.SET_NULL, null=True, blank=True
    )
    service_summary = models.CharField(max_length=200)
    completed_at = models.DateTimeField()
    health_impact_score = models.IntegerField(default=0)
    total_cost = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["-completed_at"]

    def __str__(self):
        return f"History for {self.vehicle.registration_number} on {self.completed_at.strftime('%Y-%m-%d')}"


class Coupon(models.Model):
    """A discount code customers can enter when booking. The discount applies to the package price."""

    class DiscountType(models.TextChoices):
        PERCENT = "PERCENT", _("Percent off")
        FLAT = "FLAT", _("Flat amount off")

    code = models.CharField(max_length=30, unique=True, help_text="Stored in capitals, e.g. WELCOME10")
    description = models.CharField(max_length=200, blank=True, default="")
    discount_type = models.CharField(max_length=10, choices=DiscountType.choices, default=DiscountType.PERCENT)
    value = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)],
        help_text="Percent (e.g. 10) or rupees (e.g. 200), depending on the type",
    )
    max_discount = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)], help_text="Cap in rupees for percent coupons (optional)"
    )
    min_order = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)], help_text="Smallest package price it works on")
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Total uses allowed (empty = unlimited)")
    per_customer_limit = models.PositiveIntegerField(default=1, help_text="Uses allowed per customer (0 = unlimited)")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        amount = f"{self.value:g}%" if self.discount_type == self.DiscountType.PERCENT else f"₹{self.value:g}"
        return f"{self.code} ({amount} off)"


class PushSubscription(models.Model):
    """A browser that agreed to receive push notifications for a user (Web Push)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Push subscription of {self.user.email}"


class RevokedSession(models.Model):
    """A signed-out session's token id, kept until the token would have expired by itself."""

    jti = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)

    def __str__(self):
        return self.jti


class IdempotencyKey(models.Model):
    """One "do this once" request and its answer; see api/idempotency.py. Kept for a day."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=64)
    fingerprint = models.CharField(max_length=64)  # of the address and body, so a key can't be reused for something else
    status_code = models.PositiveSmallIntegerField(null=True)  # empty while the request is running
    response = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_idempotency_key")]


class AuditEvent(models.Model):
    """Who did something sensitive, and when; see api/audit.py. Read-only in the Django admin site."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    event = models.CharField(max_length=50, db_index=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    target = models.CharField(max_length=100, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True)
    request_id = models.CharField(max_length=32, blank=True, default="")
    details = models.JSONField(default=dict)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event} {self.target}".strip()
