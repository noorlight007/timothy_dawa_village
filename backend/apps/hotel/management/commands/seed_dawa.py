from decimal import Decimal
import os

from django.core.management.base import BaseCommand

from apps.accounts.models import AdminUser
from apps.hotel.models import HotelProfile
from apps.rooms.models import Room

DEFAULT_ROOMS = [
    {
        "room_name": "Aloe",
        "floor": Room.Floor.GROUND_FLOOR,
        "description": "Ground-floor suite with garden access and smart-home lighting.",
        "price_per_night": Decimal("120.00"),
        "max_guests": 2,
        "images": ["/static/villa_pictures/a2.webp", "/static/villa_pictures/a1.webp"],
    },
    {
        "room_name": "Ginger",
        "floor": Room.Floor.GROUND_FLOOR,
        "description": "Warm, serene ground-floor room close to the village lounge.",
        "price_per_night": Decimal("120.00"),
        "max_guests": 2,
        "images": ["/static/villa_pictures/a3.webp", "/static/villa_pictures/a1.webp"],
    },
    {
        "room_name": "Lemongrass",
        "floor": Room.Floor.GROUND_FLOOR,
        "description": "Spacious ground-floor suite steps from the dining hall.",
        "price_per_night": Decimal("135.00"),
        "max_guests": 3,
        "images": ["/static/villa_pictures/a4.webp", "/static/villa_pictures/a2.webp"],
    },
    {
        "room_name": "Lavender",
        "floor": Room.Floor.FIRST_FLOOR,
        "description": "Elevated first-floor suite with tranquil views and workspace.",
        "price_per_night": Decimal("150.00"),
        "max_guests": 2,
        "images": ["/static/villa_pictures/a6.webp", "/static/villa_pictures/a1.webp"],
    },
    {
        "room_name": "Mint",
        "floor": Room.Floor.FIRST_FLOOR,
        "description": "Bright first-floor room with contemporary finishes and smart controls.",
        "price_per_night": Decimal("150.00"),
        "max_guests": 2,
        "images": ["/static/villa_pictures/a7.webp", "/static/villa_pictures/a3.webp"],
    },
    {
        "room_name": "Rosemary",
        "floor": Room.Floor.FIRST_FLOOR,
        "description": "Signature first-floor suite ideal for extended villa stays.",
        "price_per_night": Decimal("165.00"),
        "max_guests": 3,
        "images": ["/static/villa_pictures/a8.webp", "/static/villa_pictures/a1.webp"],
    },
]


class Command(BaseCommand):
    help = "Idempotently seed the single owner account, hotel profile, and default rooms."

    def handle(self, *args, **options):
        # 1. Single owner account
        owner_email = os.getenv("OWNER_EMAIL", "owner@dawavillage.com").strip().lower()
        owner_password = os.getenv("OWNER_PASSWORD", "Owner@12345")
        owner_name = os.getenv("OWNER_NAME", "Dawa Village Owner").strip()

        if AdminUser.objects.filter(role=AdminUser.Role.OWNER).exists():
            owner = AdminUser.objects.get(role=AdminUser.Role.OWNER)
            self.stdout.write(f"Owner already exists: {owner.email}")
        else:
            owner = AdminUser.objects.create_owner(
                email=owner_email,
                password=owner_password,
                name=owner_name,
            )
            self.stdout.write(self.style.SUCCESS(f"Created owner: {owner.email}"))

        # 2. Hotel singleton profile
        profile = HotelProfile.get_solo()
        self.stdout.write(f"Hotel profile ready: {profile.villa_name}")

        # 3. Default rooms
        for data in DEFAULT_ROOMS:
            room, created = Room.objects.get_or_create(
                room_name=data["room_name"],
                defaults={
                    "floor": data["floor"],
                    "description": data["description"],
                    "price_per_night": data["price_per_night"],
                    "max_guests": data["max_guests"],
                    "is_bookable": True,
                    "is_active": True,
                    "images": data.get("images", []),
                },
            )
            status_label = "Created" if created else "Already exists"
            self.stdout.write(f"{status_label} room: {room.room_name} ({room.floor})")
