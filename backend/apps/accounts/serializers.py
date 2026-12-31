from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import AdminUser


class AdminUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdminUser
        fields = ("id", "name", "email", "role", "is_active", "created_at", "updated_at")
        read_only_fields = fields


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        if "email" in attrs and isinstance(attrs["email"], str):
            attrs["email"] = attrs["email"].strip().lower()
        data = super().validate(attrs)
        data["user"] = AdminUserSerializer(self.user).data
        return data


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = AdminUserSerializer()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=True)


class MessageResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class CreateAdminSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    class Meta:
        model = AdminUser
        fields = ("id", "name", "email", "password", "role", "created_at")
        read_only_fields = ("id", "role", "created_at")

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if AdminUser.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data):
        return AdminUser.objects.create_user(
            name=validated_data["name"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=AdminUser.Role.ADMIN,
        )


class UpdateMeSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False)
    email = serializers.EmailField(required=False)
    current_password = serializers.CharField(write_only=True, required=False, allow_blank=False)
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        user = self.context["request"].user
        if AdminUser.objects.filter(email=normalized).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate(self, attrs):
        user = self.context["request"].user
        new_password = attrs.get("password")
        if new_password:
            current_password = attrs.get("current_password")
            if not current_password:
                raise serializers.ValidationError(
                    {"current_password": "Current password is required to set a new password."}
                )
            if not user.check_password(current_password):
                raise serializers.ValidationError(
                    {"current_password": "Current password is incorrect."}
                )
            validate_password(new_password, user=user)
        return attrs

    def update(self, instance: AdminUser, validated_data):
        if "name" in validated_data:
            instance.name = validated_data["name"].strip()
        if "email" in validated_data:
            instance.email = validated_data["email"].strip().lower()
        if "password" in validated_data:
            instance.set_password(validated_data["password"])
        instance.save()
        return instance
