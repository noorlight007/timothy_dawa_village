from django.contrib import admin

from .models import Booking, BookingNotification, BookingRoomNight


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "guest_name", "contact_number", "check_in", "check_out", "status", "source", "total_price")
    list_filter = ("status", "source", "check_in")
    search_fields = ("id", "guest_name", "contact_number")


@admin.register(BookingRoomNight)
class BookingRoomNightAdmin(admin.ModelAdmin):
    list_display = ("booking", "room", "night")
    list_filter = ("night", "room")


@admin.register(BookingNotification)
class BookingNotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "event_type", "booking", "title", "is_read", "created_at")
    list_filter = ("event_type", "is_read", "created_at")
    search_fields = ("title", "message", "booking__id", "booking__guest_name")
