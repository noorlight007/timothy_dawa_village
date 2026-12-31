from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models import Q


class AdminUserManager(BaseUserManager):
    def create_user(self, email: str, password: str | None = None, name: str = "", **extra_fields):
        if not email:
            raise ValueError("Email is required.")
        email = self.normalize_email(email).strip().lower()
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", True)
        user = self.model(email=email, name=(name or "").strip(), **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_owner(self, email: str, password: str, name: str = "Dawa Village Owner"):
        return self.create_user(
            email=email,
            password=password,
            name=name,
            role=AdminUser.Role.OWNER,
            is_staff=True,
            is_superuser=True,
        )

    def create_superuser(self, email: str, password: str | None = None, name: str = "Owner", **extra_fields):
        extra_fields.setdefault("role", AdminUser.Role.OWNER)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email=email, password=password, name=name, **extra_fields)


class AdminUser(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.ADMIN)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AdminUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        db_table = "admin_users"
        ordering = ["-role", "created_at"]  # 'owner' sorts before 'admin' descending
        constraints = [
            models.UniqueConstraint(
                fields=["role"],
                condition=Q(role="owner"),
                name="unique_single_owner",
            ),
        ]

    @property
    def is_owner(self) -> bool:
        return self.role == self.Role.OWNER

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.name:
            self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} <{self.email}> ({self.role})"
