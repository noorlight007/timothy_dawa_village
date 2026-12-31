from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.utils import timezone

from config.cache_utils import bump_cache_version


class RoomQuerySet(models.QuerySet):
    def with_active_stats(self):
        from apps.bookings.models import BookingRoomNight

        today = timezone.localdate()
        return self.annotate(
            active_bookings_count=Count(
                "occupied_nights__booking_id",
                filter=Q(occupied_nights__night__gte=today),
                distinct=True,
            ),
            is_occupied_today=Exists(
                BookingRoomNight.objects.filter(
                    room=OuterRef("pk"),
                    night=today,
                )
            ),
        )

    def with_availability_schedule(self):
        from apps.bookings.models import Booking

        today = timezone.localdate()
        active_bookings_qs = (
            Booking.objects.exclude(status=Booking.Status.CANCELLED)
            .filter(check_out__gte=today)
            .order_by("check_in", "created_at", "id")
        )
        return self.with_active_stats().prefetch_related(
            Prefetch(
                "bookings",
                queryset=active_bookings_qs,
                to_attr="prefetched_active_bookings",
            )
        )


class Room(models.Model):
    class Floor(models.TextChoices):
        GROUND_FLOOR = "ground_floor", "Ground Floor"
        FIRST_FLOOR = "first_floor", "First Floor"

    room_name = models.CharField(max_length=120, unique=True)
    floor = models.CharField(max_length=32, choices=Floor.choices)
    description = models.TextField(blank=True, default="")
    images = models.JSONField(default=list, blank=True)
    price_per_night = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    max_guests = models.PositiveIntegerField(default=2, validators=[MinValueValidator(1)])
    is_bookable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = RoomQuerySet.as_manager()

    class Meta:
        db_table = "dawa_rooms"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["is_active", "is_bookable"], name="rooms_active_bookable_idx"),
            models.Index(fields=["floor"], name="rooms_floor_idx"),
        ]

    @property
    def availability_status(self) -> str:
        return "open" if self.is_bookable else "paused"

    def save(self, *args, **kwargs):
        if self.room_name:
            self.room_name = self.room_name.strip()
        super().save(*args, **kwargs)
        bump_cache_version("rooms", "bookings")

    def delete(self, *args, **kwargs):
        res = super().delete(*args, **kwargs)
        bump_cache_version("rooms", "bookings")
        return res

    def __str__(self) -> str:
        return f"{self.room_name} ({self.get_floor_display()})"
