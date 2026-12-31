from rest_framework import serializers

from apps.bookings.serializers import BookingReadSerializer
from apps.rooms.serializers import RoomSerializer

from .models import WhatsAppMessage, WhatsAppTemplate, WhatsAppUser


class WhatsAppUserSerializer(serializers.ModelSerializer):
    last_message_preview = serializers.CharField(read_only=True, allow_null=True, default=None)
    last_message_role = serializers.CharField(read_only=True, allow_null=True, default=None)
    last_message_at = serializers.DateTimeField(read_only=True, allow_null=True, default=None)
    messages_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = WhatsAppUser
        fields = (
            "id",
            "wp_name",
            "wp_number",
            "unread_message_count",
            "auto_bot_reply",
            "last_user_message_datetime",
            "last_message_preview",
            "last_message_role",
            "last_message_at",
            "messages_count",
            "created_at",
            "updated_at",
        )


class WhatsAppConfigSerializer(serializers.Serializer):
    business_number = serializers.CharField()
    admin_notification_numbers = serializers.ListField(child=serializers.CharField())
    booking_notify_number_configured = serializers.BooleanField()
    booking_notify_template_name = serializers.CharField()
    admin_connect_notify_template_name = serializers.CharField()
    graph_version = serializers.CharField()
    webhook_url = serializers.CharField()
    credentials_configured = serializers.BooleanField()
    deepseek_configured = serializers.BooleanField()
    verify_token_configured = serializers.BooleanField()


class WhatsAppMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = WhatsAppMessage
        fields = ("id", "role", "content", "created_at")


class IncomingWhatsAppMessageSerializer(serializers.ModelSerializer):
    wp_number = serializers.CharField(source="user.wp_number", read_only=True)
    wp_name = serializers.CharField(source="user.wp_name", read_only=True)
    unread_message_count = serializers.IntegerField(source="user.unread_message_count", read_only=True)
    auto_bot_reply = serializers.BooleanField(source="user.auto_bot_reply", read_only=True)

    class Meta:
        model = WhatsAppMessage
        fields = (
            "id",
            "wp_number",
            "wp_name",
            "unread_message_count",
            "auto_bot_reply",
            "role",
            "content",
            "created_at",
        )


class WhatsAppTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = WhatsAppTemplate
        fields = ("id", "template_name", "template_language", "template_parameters", "created_at")


class AdminSendMessageSerializer(serializers.Serializer):
    wp_number = serializers.CharField(max_length=50)
    message_type = serializers.ChoiceField(choices=["text", "media"])
    message = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    media_type = serializers.ChoiceField(
        choices=["image", "video", "audio", "document"],
        required=False,
        allow_null=True,
    )
    media = serializers.FileField(required=False, allow_null=True)


class AutoBotToggleSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["on", "off"])


class AutoBotStatusResponseSerializer(serializers.Serializer):
    wp_number = serializers.CharField()
    auto_bot_reply = serializers.BooleanField()


class LastMessageTimeframeSerializer(serializers.Serializer):
    wp_number = serializers.CharField()
    timeframe_minutes = serializers.IntegerField()
    is_within_timeframe = serializers.BooleanField()


class SendTemplateSerializer(serializers.Serializer):
    wp_number = serializers.CharField(max_length=50)
    template_name = serializers.CharField(max_length=150)
    template_language = serializers.CharField(max_length=32)
    template_parameters = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )


class SendTemplateResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    message = serializers.CharField()
    wp_number = serializers.CharField()
    response = serializers.DictField(required=False)


class TotalUnreadMessagesSerializer(serializers.Serializer):
    total_unread_messages = serializers.IntegerField()
    contacts_with_unread = serializers.IntegerField()
    unread_booking_notifications = serializers.IntegerField()


class MarkReadResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    wp_number = serializers.CharField(required=False)
    unread_message_count = serializers.IntegerField(required=False)
    contacts_marked_read = serializers.IntegerField(required=False)


class ResetConversationRequestSerializer(serializers.Serializer):
    clear_messages = serializers.BooleanField(required=False, default=True)
    reset_auto_bot = serializers.BooleanField(required=False, default=True)


class ResetConversationResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    wp_number = serializers.CharField()
    unread_message_count = serializers.IntegerField()
    auto_bot_reply = serializers.BooleanField()
    messages_deleted = serializers.IntegerField()
    ai_context_cleared = serializers.BooleanField()


class GenericSuccessSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    message = serializers.CharField()
    media_url = serializers.CharField(required=False)


class DashboardStatsSerializer(serializers.Serializer):
    rooms_total = serializers.IntegerField()
    rooms_open = serializers.IntegerField()
    rooms_paused = serializers.IntegerField()
    rooms_occupied_today = serializers.IntegerField()
    rooms_available_today = serializers.IntegerField()
    bookings_total = serializers.IntegerField()
    bookings_open = serializers.IntegerField()
    bookings_confirmed = serializers.IntegerField()
    bookings_cancelled = serializers.IntegerField()
    in_house_stays = serializers.IntegerField()
    checking_in_today_count = serializers.IntegerField()
    checking_out_today_count = serializers.IntegerField()
    unread_booking_notifications = serializers.IntegerField()
    total_revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    whatsapp_contacts = serializers.IntegerField()
    unread_messages = serializers.IntegerField()
    room_availability = RoomSerializer(many=True)
    upcoming_check_ins = BookingReadSerializer(many=True)
    recent_bookings = BookingReadSerializer(many=True)


class ReportTrendPointSerializer(serializers.Serializer):
    period = serializers.CharField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    bookings = serializers.IntegerField()
    cancelled = serializers.IntegerField()


class ReportSourceBreakdownSerializer(serializers.Serializer):
    source = serializers.CharField()
    count = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)


class ReportRoomPerformanceSerializer(serializers.Serializer):
    room_id = serializers.IntegerField()
    room_name = serializers.CharField()
    floor = serializers.CharField()
    availability_status = serializers.CharField()
    bookings_count = serializers.IntegerField()
    nights_booked = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)


class DashboardReportSerializer(serializers.Serializer):
    range_label = serializers.CharField()
    start_date = serializers.CharField(allow_null=True)
    end_date = serializers.CharField()
    total_revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    confirmed_revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    open_revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    bookings_total = serializers.IntegerField()
    bookings_confirmed = serializers.IntegerField()
    bookings_open = serializers.IntegerField()
    bookings_cancelled = serializers.IntegerField()
    cancellation_rate = serializers.FloatField()
    average_booking_value = serializers.DecimalField(max_digits=14, decimal_places=2)
    average_nights = serializers.FloatField()
    total_room_nights = serializers.IntegerField()
    occupancy_rate = serializers.FloatField()
    trend = ReportTrendPointSerializer(many=True)
    by_source = ReportSourceBreakdownSerializer(many=True)
    room_performance = ReportRoomPerformanceSerializer(many=True)
