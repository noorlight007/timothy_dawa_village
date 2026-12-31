import secrets

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Prefetch, Q


def generate_booking_id() -> str:
    return secrets.token_hex(4).upper()


class BookingQuerySet(models.QuerySet):
    def with_related(self):
        from apps.rooms.models import Room

        return self.select_related("booked_by_user", "created_by_admin").prefetch_related(
            Prefetch("rooms", queryset=Room.objects.with_availability_schedule().order_by("id"))
        )


class Booking(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    class Source(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        MANUAL = "manual", "Manual"

    id = models.CharField(primary_key=True, max_length=16, default=generate_booking_id, editable=False)
    booked_by_user = models.ForeignKey(
        "whatsapp.WhatsAppUser",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bookings",
    )
    created_by_admin = models.ForeignKey(
        "accounts.AdminUser",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_bookings",
    )
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.WHATSAPP)
    guest_name = models.CharField(max_length=150)
    contact_number = models.CharField(max_length=50)
    check_in = models.DateField()
    check_out = models.DateField()
    adults = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    children = models.PositiveIntegerField(default=0)
    rooms = models.ManyToManyField("rooms.Room", related_name="bookings")
    special_requests = models.TextField(blank=True, default="")
    dining_preferences = models.TextField(blank=True, default="")
    allergies = models.TextField(blank=True, default="")
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = BookingQuerySet.as_manager()

    class Meta:
        db_table = "dawa_bookings"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "check_in"], name="bookings_status_checkin_idx"),
            models.Index(fields=["status", "check_out"], name="bookings_status_checkout_idx"),
            models.Index(fields=["check_in", "check_out"], name="bookings_stay_dates_idx"),
            models.Index(fields=["created_at"], name="bookings_created_at_idx"),
            models.Index(fields=["booked_by_user"], name="bookings_wp_user_idx"),
            models.Index(fields=["created_by_admin"], name="bookings_admin_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(check_out__gt=F("check_in")),
                name="booking_checkout_after_checkin",
            ),
        ]

    @property
    def nights_count(self) -> int:
        if self.check_in and self.check_out:
            return (self.check_out - self.check_in).days
        return 0

    def __str__(self) -> str:
        return f"{self.id} - {self.guest_name} ({self.status})"


class BookingRoomNight(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="occupied_nights")
    room = models.ForeignKey("rooms.Room", on_delete=models.PROTECT, related_name="occupied_nights")
    night = models.DateField()

    class Meta:
        db_table = "booking_room_nights"
        indexes = [
            models.Index(fields=["booking"], name="brn_booking_idx"),
            models.Index(fields=["night"], name="brn_night_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["room", "night"], name="unique_room_night"),
        ]

    def __str__(self) -> str:
        return f"{self.room_id}:{self.night} ({self.booking_id})"


class BookingNotification(models.Model):
    class EventType(models.TextChoices):
        BOOKING_CREATED = "booking_created", "Booking Created"
        BOOKING_UPDATED = "booking_updated", "Booking Updated"
        BOOKING_CONFIRMED = "booking_confirmed", "Booking Confirmed"
        BOOKING_CANCELLED = "booking_cancelled", "Booking Cancelled"

    booking = models.ForeignKey(
        Booking,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "dawa_booking_notifications"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["is_read", "-created_at"], name="bnotif_unread_created_idx"),
            models.Index(fields=["booking", "-created_at"], name="bnotif_booking_created_idx"),
        ]

    def __str__(self) -> str:
        return f"[{self.event_type}] {self.title}"
