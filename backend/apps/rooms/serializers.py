from datetime import date

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Room

LIVE_ROOM_STATUS_CHOICES = ("available", "occupied", "pending_occupied", "paused")


class RoomStaySummarySerializer(serializers.Serializer):
    booking_id = serializers.CharField()
    guest_name = serializers.CharField()
    contact_number = serializers.CharField()
    status = serializers.CharField()
    is_pending = serializers.BooleanField()
    source = serializers.CharField()
    booked_at = serializers.CharField(allow_null=True)
    booked_date = serializers.CharField(allow_null=True)
    check_in = serializers.CharField()
    check_out = serializers.CharField()
    total_nights = serializers.IntegerField()
    nights_stayed = serializers.IntegerField()
    stay_day_number = serializers.IntegerField()
    nights_remaining = serializers.IntegerField()
    starts_in_days = serializers.IntegerField()
    adults = serializers.IntegerField()
    children = serializers.IntegerField()


def serialize_room_stay(booking, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    booked_dt = timezone.localtime(booking.created_at) if booking.created_at else None
    total_nights = max((booking.check_out - booking.check_in).days, 0)

    if booking.check_in <= today < booking.check_out:
        nights_stayed = (today - booking.check_in).days
        stay_day_number = nights_stayed + 1
        nights_remaining = (booking.check_out - today).days
        starts_in_days = 0
    elif booking.check_out <= today:
        nights_stayed = total_nights
        stay_day_number = total_nights
        nights_remaining = 0
        starts_in_days = 0
    else:
        nights_stayed = 0
        stay_day_number = 0
        nights_remaining = total_nights
        starts_in_days = (booking.check_in - today).days

    return {
        "booking_id": booking.id,
        "guest_name": booking.guest_name,
        "contact_number": booking.contact_number,
        "status": booking.status,
        "is_pending": booking.status == "open",
        "source": booking.source,
        "booked_at": booked_dt.isoformat() if booked_dt else None,
        "booked_date": booked_dt.date().isoformat() if booked_dt else None,
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "total_nights": total_nights,
        "nights_stayed": nights_stayed,
        "stay_day_number": stay_day_number,
        "nights_remaining": nights_remaining,
        "starts_in_days": starts_in_days,
        "adults": booking.adults,
        "children": booking.children,
    }


def _get_room_active_bookings(room: Room, today: date) -> list:
    prefetched = getattr(room, "prefetched_active_bookings", None)
    if prefetched is not None:
        return list(prefetched)
    if not room.pk:
        return []
    from apps.bookings.models import Booking

    fetched = list(
        room.bookings.exclude(status=Booking.Status.CANCELLED)
        .filter(check_out__gte=today)
        .order_by("check_in", "created_at", "id")
    )
    room.prefetched_active_bookings = fetched
    return fetched


def build_room_availability_snapshot(room: Room, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    cache_attr = "_availability_snapshot_cache"
    cached_tuple = getattr(room, cache_attr, None)
    if cached_tuple is not None and cached_tuple[0] == (today, room.is_bookable):
        return cached_tuple[1]

    active_bookings = sorted(
        _get_room_active_bookings(room, today),
        key=lambda b: (b.check_in, b.check_out, b.id),
    )

    departing_bk = next((b for b in active_bookings if b.check_out == today), None)
    current_bk = next((b for b in active_bookings if b.check_in <= today < b.check_out), None)
    future_bks = [b for b in active_bookings if b.check_in > today]

    # Walk contiguous occupied nights starting from today to find exact next free date & free window
    cursor = today
    free_until_date: date | None = None
    for bk in active_bookings:
        if bk.check_out <= cursor:
            continue
        if bk.check_in <= cursor:
            if bk.check_out > cursor:
                cursor = bk.check_out
        else:
            free_until_date = bk.check_in
            break

    next_unoccupied_date = cursor.isoformat()

    if not room.is_bookable:
        live_status = "paused"
        is_free_today = False
        available_from = None
        free_until = None
        free_nights_window = None
    else:
        if current_bk is not None:
            live_status = "pending_occupied" if current_bk.status == "open" else "occupied"
            is_free_today = False
        else:
            live_status = "available"
            is_free_today = True
        available_from = next_unoccupied_date
        free_until = free_until_date.isoformat() if free_until_date else None
        free_nights_window = (free_until_date - cursor).days if free_until_date else None

    upcoming_stays = [serialize_room_stay(b, today) for b in active_bookings if b.check_out > today][:6]

    snapshot = {
        "live_status": live_status,
        "is_occupied_today": current_bk is not None,
        "is_free_today": is_free_today,
        "available_from": available_from,
        "next_unoccupied_date": next_unoccupied_date,
        "free_until": free_until,
        "free_nights_window": free_nights_window,
        "current_stay": serialize_room_stay(current_bk, today) if current_bk else None,
        "checking_out_today": serialize_room_stay(departing_bk, today) if departing_bk else None,
        "next_booking": serialize_room_stay(future_bks[0], today) if future_bks else None,
        "upcoming_bookings": upcoming_stays,
    }
    setattr(room, cache_attr, ((today, room.is_bookable), snapshot))
    return snapshot


class RoomSerializer(serializers.ModelSerializer):
    availability_status = serializers.ChoiceField(
        choices=["open", "paused"],
        required=False,
    )
    images = serializers.ListField(
        child=serializers.CharField(max_length=1000, allow_blank=False),
        required=False,
    )
    active_bookings_count = serializers.SerializerMethodField()
    is_occupied_today = serializers.SerializerMethodField()
    live_status = serializers.SerializerMethodField()
    is_free_today = serializers.SerializerMethodField()
    available_from = serializers.SerializerMethodField()
    next_unoccupied_date = serializers.SerializerMethodField()
    free_until = serializers.SerializerMethodField()
    free_nights_window = serializers.SerializerMethodField()
    current_stay = serializers.SerializerMethodField()
    checking_out_today = serializers.SerializerMethodField()
    next_booking = serializers.SerializerMethodField()
    upcoming_bookings = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            "id",
            "room_name",
            "floor",
            "description",
            "images",
            "price_per_night",
            "max_guests",
            "is_bookable",
            "availability_status",
            "live_status",
            "is_active",
            "active_bookings_count",
            "is_occupied_today",
            "is_free_today",
            "available_from",
            "next_unoccupied_date",
            "free_until",
            "free_nights_window",
            "current_stay",
            "checking_out_today",
            "next_booking",
            "upcoming_bookings",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "live_status",
            "active_bookings_count",
            "is_occupied_today",
            "is_free_today",
            "available_from",
            "next_unoccupied_date",
            "free_until",
            "free_nights_window",
            "current_stay",
            "checking_out_today",
            "next_booking",
            "upcoming_bookings",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(serializers.IntegerField())
    def get_active_bookings_count(self, obj: Room) -> int:
        annotated = getattr(obj, "active_bookings_count", None)
        if annotated is not None:
            return int(annotated)
        prefetched = getattr(obj, "prefetched_active_bookings", None)
        if prefetched is not None:
            today = timezone.localdate()
            return sum(1 for b in prefetched if b.check_out > today)
        return (
            obj.occupied_nights.filter(night__gte=timezone.localdate())
            .values("booking_id")
            .distinct()
            .count()
        )

    @extend_schema_field(serializers.BooleanField())
    def get_is_occupied_today(self, obj: Room) -> bool:
        annotated = getattr(obj, "is_occupied_today", None)
        if annotated is not None:
            return bool(annotated)
        return build_room_availability_snapshot(obj)["is_occupied_today"]

    @extend_schema_field(serializers.ChoiceField(choices=list(LIVE_ROOM_STATUS_CHOICES)))
    def get_live_status(self, obj: Room) -> str:
        return build_room_availability_snapshot(obj)["live_status"]

    @extend_schema_field(serializers.BooleanField())
    def get_is_free_today(self, obj: Room) -> bool:
        return build_room_availability_snapshot(obj)["is_free_today"]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_available_from(self, obj: Room) -> str | None:
        return build_room_availability_snapshot(obj)["available_from"]

    @extend_schema_field(serializers.CharField())
    def get_next_unoccupied_date(self, obj: Room) -> str:
        return build_room_availability_snapshot(obj)["next_unoccupied_date"]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_free_until(self, obj: Room) -> str | None:
        return build_room_availability_snapshot(obj)["free_until"]

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_free_nights_window(self, obj: Room) -> int | None:
        return build_room_availability_snapshot(obj)["free_nights_window"]

    @extend_schema_field(RoomStaySummarySerializer(allow_null=True))
    def get_current_stay(self, obj: Room) -> dict | None:
        return build_room_availability_snapshot(obj)["current_stay"]

    @extend_schema_field(RoomStaySummarySerializer(allow_null=True))
    def get_checking_out_today(self, obj: Room) -> dict | None:
        return build_room_availability_snapshot(obj)["checking_out_today"]

    @extend_schema_field(RoomStaySummarySerializer(allow_null=True))
    def get_next_booking(self, obj: Room) -> dict | None:
        return build_room_availability_snapshot(obj)["next_booking"]

    @extend_schema_field(RoomStaySummarySerializer(many=True))
    def get_upcoming_bookings(self, obj: Room) -> list[dict]:
        return build_room_availability_snapshot(obj)["upcoming_bookings"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["availability_status"] = "open" if instance.is_bookable else "paused"
        return data

    def validate_room_name(self, value: str) -> str:
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Room name cannot be empty.")
        qs = Room.objects.filter(room_name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f"A room named '{name}' already exists.")
        return name

    def validate_price_per_night(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Price per night cannot be negative.")
        return value

    def validate_max_guests(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Max guests must be at least 1.")
        return value

    def validate_images(self, value: list[str]) -> list[str]:
        return [str(v).strip() for v in value if str(v).strip()]

    def validate(self, attrs):
        availability_status = attrs.pop("availability_status", None)
        if availability_status is not None:
            attrs["is_bookable"] = availability_status == "open"
        return attrs


class RoomAvailabilityBoardSummarySerializer(serializers.Serializer):
    rooms_total = serializers.IntegerField()
    rooms_open = serializers.IntegerField()
    rooms_paused = serializers.IntegerField()
    rooms_occupied_today = serializers.IntegerField()
    rooms_confirmed_today = serializers.IntegerField()
    rooms_pending_today = serializers.IntegerField()
    rooms_available_today = serializers.IntegerField()
    rooms_checking_in_today = serializers.IntegerField()
    rooms_checking_out_today = serializers.IntegerField()
    rooms_available_for_requested_dates = serializers.IntegerField()


class RoomAvailabilityBoardItemSerializer(RoomSerializer):
    is_available_for_requested_dates = serializers.BooleanField(read_only=True)
    unavailable_reason = serializers.ChoiceField(
        choices=["paused", "date_conflict"],
        allow_null=True,
        read_only=True,
    )
    conflicting_bookings = RoomStaySummarySerializer(many=True, read_only=True)

    class Meta(RoomSerializer.Meta):
        fields = RoomSerializer.Meta.fields + (
            "is_available_for_requested_dates",
            "unavailable_reason",
            "conflicting_bookings",
        )


class RoomAvailabilityBoardResponseSerializer(serializers.Serializer):
    today = serializers.CharField()
    requested_check_in = serializers.CharField(allow_null=True)
    requested_check_out = serializers.CharField(allow_null=True)
    requested_nights = serializers.IntegerField(allow_null=True)
    summary = RoomAvailabilityBoardSummarySerializer()
    rooms = RoomAvailabilityBoardItemSerializer(many=True)


class RoomAvailabilitySerializer(serializers.Serializer):
    availability_status = serializers.ChoiceField(choices=["open", "paused"], required=False)
    is_bookable = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if "availability_status" not in attrs and "is_bookable" not in attrs:
            raise serializers.ValidationError("Provide either 'availability_status' or 'is_bookable'.")
        if "availability_status" in attrs:
            attrs["is_bookable"] = attrs["availability_status"] == "open"
        return attrs


class RoomImageUploadSerializer(serializers.Serializer):
    image = serializers.ImageField(required=False)
    images = serializers.ListField(
        child=serializers.ImageField(),
        required=False,
        allow_empty=False,
    )


class RoomImageRemoveSerializer(serializers.Serializer):
    image_url = serializers.CharField(max_length=1000, required=True)


def room_to_dict(room: Room) -> dict:
    snapshot = build_room_availability_snapshot(room)
    return {
        "id": room.id,
        "room_name": room.room_name,
        "floor": room.floor,
        "description": room.description,
        "images": list(room.images or []),
        "price_per_night": f"{room.price_per_night:.2f}" if room.price_per_night is not None else None,
        "max_guests": room.max_guests,
        "is_bookable": room.is_bookable,
        "availability_status": room.availability_status,
        "live_status": snapshot["live_status"],
        "is_active": room.is_active,
        "is_occupied_today": snapshot["is_occupied_today"],
        "is_free_today": snapshot["is_free_today"],
        "available_from": snapshot["available_from"],
        "next_unoccupied_date": snapshot["next_unoccupied_date"],
        "free_until": snapshot["free_until"],
        "free_nights_window": snapshot["free_nights_window"],
        "current_stay": snapshot["current_stay"],
        "checking_out_today": snapshot["checking_out_today"],
        "next_booking": snapshot["next_booking"],
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "updated_at": room.updated_at.isoformat() if room.updated_at else None,
    }
