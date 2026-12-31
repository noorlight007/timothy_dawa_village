from django.contrib import admin

from .models import HotelProfile


@admin.register(HotelProfile)
class HotelProfileAdmin(admin.ModelAdmin):
    list_display = ("villa_name", "address", "opening_hours", "updated_at")
