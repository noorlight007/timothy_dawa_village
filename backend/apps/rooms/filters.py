from datetime import date

from django.utils import timezone
from django_filters import rest_framework as filters

from apps.bookings.models import Booking, BookingRoomNight

from .models import Room


class RoomFilter(filters.FilterSet):
    availability_status = filters.CharFilter(method="filter_availability_status")
    live_status = filters.CharFilter(method="filter_live_status")
    is_occupied_today = filters.BooleanFilter(method="filter_is_occupied_today")
    available_on = filters.DateFilter(method="filter_available_on")

    class Meta:
        model = Room
        fields = ["floor", "is_bookable", "is_active"]

    def filter_availability_status(self, queryset, name, value):
        val = (value or "").strip().lower()
        if val == "open":
            return queryset.filter(is_bookable=True)
        if val == "paused":
            return queryset.filter(is_bookable=False)
        return queryset

    def filter_is_occupied_today(self, queryset, name, value: bool):
        today = timezone.localdate()
        occupied_room_ids = BookingRoomNight.objects.filter(night=today).values("room_id")
        if value:
            return queryset.filter(id__in=occupied_room_ids)
        return queryset.exclude(id__in=occupied_room_ids)

    def filter_live_status(self, queryset, name, value):
        val = (value or "").strip().lower()
        today = timezone.localdate()
        if val == "paused":
            return queryset.filter(is_bookable=False)
        if val == "available":
            occupied_ids = BookingRoomNight.objects.filter(night=today).values("room_id")
            return queryset.filter(is_bookable=True).exclude(id__in=occupied_ids)
        if val == "occupied":
            confirmed_ids = BookingRoomNight.objects.filter(
                night=today,
                booking__status=Booking.Status.CONFIRMED,
            ).values("room_id")
            return queryset.filter(is_bookable=True, id__in=confirmed_ids)
        if val == "pending_occupied":
            pending_ids = BookingRoomNight.objects.filter(
                night=today,
                booking__status=Booking.Status.OPEN,
            ).values("room_id")
            return queryset.filter(is_bookable=True, id__in=pending_ids)
        return queryset

    def filter_available_on(self, queryset, name, value: date):
        if not value:
            return queryset
        occupied_ids = BookingRoomNight.objects.filter(night=value).values("room_id")
        return queryset.filter(is_active=True, is_bookable=True).exclude(id__in=occupied_ids)
