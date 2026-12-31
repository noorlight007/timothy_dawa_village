from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.rooms.serializers import RoomSerializer

from .models import Booking, BookingNotification


class BookingReadSerializer(serializers.ModelSerializer):
    room_ids = serializers.SerializerMethodField()
    room_names = serializers.SerializerMethodField()
    rooms = RoomSerializer(many=True, read_only=True)
    nights = serializers.IntegerField(source="nights_count", read_only=True)
    is_pending = serializers.SerializerMethodField()
    created_by_admin_name = serializers.SerializerMethodField()
    whatsapp_number = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = (
            "id",
            "booked_by_user_id",
            "whatsapp_number",
            "created_by_admin_id",
            "created_by_admin_name",
            "source",
            "guest_name",
            "contact_number",
            "check_in",
            "check_out",
            "nights",
            "adults",
            "children",
            "room_ids",
            "room_names",
            "rooms",
            "special_requests",
            "dining_preferences",
            "allergies",
            "total_price",
            "status",
            "is_pending",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(serializers.ListField(child=serializers.IntegerField()))
    def get_room_ids(self, obj: Booking) -> list[int]:
        return [r.id for r in obj.rooms.all()]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_room_names(self, obj: Booking) -> list[str]:
        return [r.room_name for r in obj.rooms.all()]

    @extend_schema_field(serializers.BooleanField())
    def get_is_pending(self, obj: Booking) -> bool:
        return obj.status == Booking.Status.OPEN

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_created_by_admin_name(self, obj: Booking) -> str | None:
        return obj.created_by_admin.name if obj.created_by_admin else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_whatsapp_number(self, obj: Booking) -> str | None:
        return obj.booked_by_user.wp_number if obj.booked_by_user else None


class BookingWriteSerializer(serializers.Serializer):
    guest_name = serializers.CharField(max_length=150)
    contact_number = serializers.CharField(max_length=50)
    check_in = serializers.DateField()
    check_out = serializers.DateField()
    adults = serializers.IntegerField(min_value=1)
    children = serializers.IntegerField(min_value=0, default=0)
    room_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )
    room_names = serializers.ListField(
        child=serializers.CharField(max_length=120),
        required=False,
        allow_empty=False,
    )
    special_requests = serializers.CharField(required=False, allow_blank=True, default="")
    dining_preferences = serializers.CharField(required=False, allow_blank=True, default="")
    allergies = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        choices=Booking.Status.choices,
        required=False,
        default=Booking.Status.OPEN,
    )

    def validate(self, attrs):
        if not self.partial:
            if not attrs.get("room_ids") and not attrs.get("room_names"):
                raise serializers.ValidationError("Provide either 'room_ids' or 'room_names'.")
            if attrs["check_out"] <= attrs["check_in"]:
                raise serializers.ValidationError({"check_out": "check_out must be after check_in."})
        return attrs


class BookingNotificationSerializer(serializers.ModelSerializer):
    booking_id = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = BookingNotification
        fields = (
            "id",
            "booking_id",
            "event_type",
            "title",
            "message",
            "is_read",
            "read_at",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class UnreadNotificationsCountSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField()


class MarkAllNotificationsReadResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    marked_read = serializers.IntegerField()


class CalendarSummarySerializer(serializers.Serializer):
    total_rooms = serializers.IntegerField()
    open_rooms = serializers.IntegerField()
    paused_rooms = serializers.IntegerField()
    overlapping_bookings_total = serializers.IntegerField()
    confirmed_bookings = serializers.IntegerField()
    pending_bookings = serializers.IntegerField()
    cancelled_bookings = serializers.IntegerField()
    occupied_room_nights = serializers.IntegerField()
    confirmed_room_nights = serializers.IntegerField()
    pending_room_nights = serializers.IntegerField()
    available_room_nights = serializers.IntegerField()
    paused_room_nights = serializers.IntegerField()
    occupancy_rate = serializers.FloatField()


class CalendarRoomBookingItemSerializer(serializers.Serializer):
    booking_id = serializers.CharField()
    guest_name = serializers.CharField()
    contact_number = serializers.CharField()
    check_in = serializers.CharField()
    check_out = serializers.CharField()
    nights = serializers.IntegerField()
    adults = serializers.IntegerField()
    children = serializers.IntegerField()
    status = serializers.CharField()
    is_pending = serializers.BooleanField()
    source = serializers.CharField()
    total_price = serializers.CharField(allow_null=True)


class CalendarRoomDayCellSerializer(serializers.Serializer):
    date = serializers.CharField()
    state = serializers.ChoiceField(choices=["booked", "pending", "available", "paused"])
    booking_id = serializers.CharField(allow_null=True)
    guest_name = serializers.CharField(allow_null=True)
    booking_status = serializers.CharField(allow_null=True)
    is_check_in = serializers.BooleanField()
    is_check_out = serializers.BooleanField()
    check_out_booking_id = serializers.CharField(allow_null=True)


class CalendarRoomTimelineSerializer(serializers.Serializer):
    room_id = serializers.IntegerField()
    room_name = serializers.CharField()
    floor = serializers.CharField()
    price_per_night = serializers.CharField(allow_null=True)
    max_guests = serializers.IntegerField()
    is_bookable = serializers.BooleanField()
    availability_status = serializers.CharField()
    active_bookings_count = serializers.IntegerField()
    is_occupied_today = serializers.BooleanField()
    images = serializers.ListField(child=serializers.CharField())
    bookings = CalendarRoomBookingItemSerializer(many=True)
    days = CalendarRoomDayCellSerializer(many=True)


class CalendarDayEntrySerializer(serializers.Serializer):
    room_id = serializers.IntegerField()
    room_name = serializers.CharField()
    booking_id = serializers.CharField()
    guest_name = serializers.CharField()
    status = serializers.CharField()
    state = serializers.CharField()
    is_check_in = serializers.BooleanField()


class CalendarDaySummarySerializer(serializers.Serializer):
    date = serializers.CharField()
    booked_rooms_count = serializers.IntegerField()
    pending_rooms_count = serializers.IntegerField()
    available_rooms_count = serializers.IntegerField()
    paused_rooms_count = serializers.IntegerField()
    check_ins_count = serializers.IntegerField()
    check_outs_count = serializers.IntegerField()
    entries = CalendarDayEntrySerializer(many=True)


class BookingCalendarResponseSerializer(serializers.Serializer):
    start_date = serializers.CharField()
    end_date = serializers.CharField()
    today = serializers.CharField()
    total_days = serializers.IntegerField()
    summary = CalendarSummarySerializer()
    rooms = CalendarRoomTimelineSerializer(many=True)
    days = CalendarDaySummarySerializer(many=True)


class ActiveStaysResponseSerializer(serializers.Serializer):
    today = serializers.CharField()
    in_house_count = serializers.IntegerField()
    checking_in_today_count = serializers.IntegerField()
    checking_out_today_count = serializers.IntegerField()
    upcoming_count = serializers.IntegerField()
    pending_confirmation_count = serializers.IntegerField()
    in_house_stays = BookingReadSerializer(many=True)
    checking_in_today = BookingReadSerializer(many=True)
    checking_out_today = BookingReadSerializer(many=True)
    pending_stays = BookingReadSerializer(many=True)
