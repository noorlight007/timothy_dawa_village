from django.contrib import admin

from .models import Room


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("room_name", "floor", "price_per_night", "max_guests", "is_bookable", "is_active")
    list_filter = ("floor", "is_bookable", "is_active")
    search_fields = ("room_name", "description")
