from rest_framework import serializers

from apps.whatsapp.services.whatsapp_api import normalize_whatsapp_number

from .models import HotelProfile


class HotelProfileSerializer(serializers.ModelSerializer):
    social_links = serializers.ListField(
        child=serializers.CharField(max_length=500, allow_blank=False),
        required=False,
    )
    admin_notification_numbers = serializers.ListField(
        child=serializers.CharField(max_length=32, allow_blank=False),
        required=False,
    )

    class Meta:
        model = HotelProfile
        fields = (
            "villa_name",
            "address",
            "google_location",
            "openstreetmap_location",
            "opening_hours",
            "whatsapp_business_number",
            "admin_notification_numbers",
            "about",
            "social_links",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate_social_links(self, value: list[str]) -> list[str]:
        cleaned = []
        for item in value:
            text = str(item).strip()
            if not text:
                raise serializers.ValidationError("Social links cannot contain empty values.")
            cleaned.append(text)
        return cleaned

    def validate_admin_notification_numbers(self, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            raw = str(item).strip()
            if not raw:
                raise serializers.ValidationError("Admin WhatsApp numbers cannot contain empty values.")
            try:
                digits = normalize_whatsapp_number(raw)
            except ValueError as exc:
                raise serializers.ValidationError(f"Invalid WhatsApp number '{raw}': {exc}") from exc
            formatted = f"+{digits}"
            if digits not in seen:
                seen.add(digits)
                cleaned.append(formatted)
        return cleaned
