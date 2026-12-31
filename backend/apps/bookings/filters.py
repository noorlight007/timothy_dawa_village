from django_filters import rest_framework as filters

from .models import Booking, BookingNotification


class BookingFilter(filters.FilterSet):
    check_in_from = filters.DateFilter(field_name="check_in", lookup_expr="gte")
    check_in_to = filters.DateFilter(field_name="check_in", lookup_expr="lte")
    check_out_from = filters.DateFilter(field_name="check_out", lookup_expr="gte")
    check_out_to = filters.DateFilter(field_name="check_out", lookup_expr="lte")
    room_id = filters.NumberFilter(field_name="rooms__id")

    class Meta:
        model = Booking
        fields = ["status", "source", "check_in", "check_out"]


class BookingNotificationFilter(filters.FilterSet):
    booking_id = filters.CharFilter(field_name="booking_id", lookup_expr="iexact")

    class Meta:
        model = BookingNotification
        fields = ["is_read", "event_type", "booking_id"]
