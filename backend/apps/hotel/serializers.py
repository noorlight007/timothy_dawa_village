from rest_framework import serializers

from .models import HotelProfile


class HotelProfileSerializer(serializers.ModelSerializer):
    social_links = serializers.ListField(
        child=serializers.CharField(max_length=500, allow_blank=False),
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
