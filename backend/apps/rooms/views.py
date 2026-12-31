from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db.models import Prefetch
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.bookings.models import Booking
from config.cache_utils import build_cache_key, cached_get, cached_set

from .filters import RoomFilter
from .models import Room
from .serializers import (
    LIVE_ROOM_STATUS_CHOICES,
    RoomAvailabilityBoardResponseSerializer,
    RoomAvailabilitySerializer,
    RoomImageRemoveSerializer,
    RoomImageUploadSerializer,
    RoomSerializer,
    build_room_availability_snapshot,
    serialize_room_stay,
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB per image


def _parse_iso_date(raw: str, label: str) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {label} '{raw}'. Expected YYYY-MM-DD.") from exc


@extend_schema(tags=["Rooms"])
class RoomViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = RoomSerializer
    filterset_class = RoomFilter
    search_fields = ["room_name", "description"]
    ordering_fields = ["id", "room_name", "price_per_night", "max_guests", "created_at"]
    ordering = ["id"]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        return Room.objects.with_availability_schedule().order_by("id")

    def perform_create(self, serializer):
        room = serializer.save()
        room.prefetched_active_bookings = []
        room.active_bookings_count = 0
        room.is_occupied_today = False

    @extend_schema(
        tags=["Rooms"],
        parameters=[
            OpenApiParameter("check_in", str, required=False, description="Optional check-in date (YYYY-MM-DD)"),
            OpenApiParameter("check_out", str, required=False, description="Optional check-out date (YYYY-MM-DD)"),
            OpenApiParameter(
                "nights",
                int,
                required=False,
                description="Optional stay length in nights when check_in is provided without check_out",
            ),
            OpenApiParameter("floor", str, required=False, description="Filter by floor (ground_floor | first_floor)"),
            OpenApiParameter(
                "live_status",
                str,
                required=False,
                description="Filter by live status (available | occupied | pending_occupied | paused)",
            ),
        ],
        responses={200: RoomAvailabilityBoardResponseSerializer},
    )
    @action(detail=False, methods=["get"], url_path="availability")
    def availability_overview(self, request):
        """
        Return a complete per-room live availability board including booking date (`booked_at` / `booked_date`),
        stay duration (`total_nights`, `nights_stayed`, `stay_day_number`, `nights_remaining`), departure date
        (`check_out`), next free date (`available_from`, `free_until`, `free_nights_window`), and optional
        conflict evaluation for a requested `[check_in, check_out)` range.
        """
        today = timezone.localdate()
        raw_ci = (request.query_params.get("check_in") or "").strip()
        raw_co = (request.query_params.get("check_out") or "").strip()
        raw_nights = (request.query_params.get("nights") or "").strip()
        floor_filter = (request.query_params.get("floor") or "").strip()
        live_status_filter = (request.query_params.get("live_status") or "").strip().lower()

        if live_status_filter and live_status_filter not in LIVE_ROOM_STATUS_CHOICES:
            return Response(
                {"detail": f"Invalid live_status '{live_status_filter}'. Allowed: {', '.join(LIVE_ROOM_STATUS_CHOICES)}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        req_ci: date | None = None
        req_co: date | None = None
        req_nights: int | None = None

        try:
            if raw_ci:
                req_ci = _parse_iso_date(raw_ci, "check_in")
                if raw_co:
                    req_co = _parse_iso_date(raw_co, "check_out")
                elif raw_nights:
                    nights_val = int(raw_nights)
                    if nights_val < 1:
                        raise ValueError("nights must be at least 1.")
                    req_co = req_ci + timedelta(days=nights_val)
                else:
                    req_co = req_ci + timedelta(days=1)
                if req_co <= req_ci:
                    raise ValueError("check_out must be after check_in.")
                req_nights = (req_co - req_ci).days
            elif raw_co or raw_nights:
                raise ValueError("Provide 'check_in' when specifying 'check_out' or 'nights'.")
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        cache_key = build_cache_key(
            ("rooms", "bookings"),
            "rooms_availability_board",
            today.isoformat(),
            req_ci.isoformat() if req_ci else "",
            req_co.isoformat() if req_co else "",
            floor_filter,
            live_status_filter,
        )
        cached = cached_get(cache_key)
        if cached is not None:
            return Response(cached)

        min_checkout = min(today, req_ci) if req_ci else today
        bookings_prefetch_qs = (
            Booking.objects.exclude(status=Booking.Status.CANCELLED)
            .filter(check_out__gte=min_checkout)
            .order_by("check_in", "created_at", "id")
        )
        rooms_qs = (
            Room.objects.with_active_stats()
            .filter(is_active=True)
            .prefetch_related(
                Prefetch("bookings", queryset=bookings_prefetch_qs, to_attr="prefetched_range_bookings")
            )
            .order_by("id")
        )
        if floor_filter:
            rooms_qs = rooms_qs.filter(floor=floor_filter)

        all_rooms = list(rooms_qs)
        for rm in all_rooms:
            rm.prefetched_active_bookings = [
                b for b in getattr(rm, "prefetched_range_bookings", []) if b.check_out >= today
            ]

        rooms_payload = []
        rooms_open = 0
        rooms_paused = 0
        rooms_occupied_today = 0
        rooms_confirmed_today = 0
        rooms_pending_today = 0
        rooms_available_today = 0
        rooms_checking_in_today = 0
        rooms_checking_out_today = 0
        rooms_available_for_requested = 0

        for rm in all_rooms:
            snapshot = build_room_availability_snapshot(rm, today=today)
            if live_status_filter and snapshot["live_status"] != live_status_filter:
                continue

            if rm.is_bookable:
                rooms_open += 1
            else:
                rooms_paused += 1

            if snapshot["current_stay"] is not None:
                rooms_occupied_today += 1
                if snapshot["current_stay"]["is_pending"]:
                    rooms_pending_today += 1
                else:
                    rooms_confirmed_today += 1
                if snapshot["current_stay"]["check_in"] == today.isoformat():
                    rooms_checking_in_today += 1
            elif rm.is_bookable:
                rooms_available_today += 1

            if snapshot["checking_out_today"] is not None:
                rooms_checking_out_today += 1

            if req_ci and req_co:
                overlapping = [
                    serialize_room_stay(b, today=today)
                    for b in getattr(rm, "prefetched_range_bookings", [])
                    if b.check_in < req_co and b.check_out > req_ci
                ]
            else:
                overlapping = [snapshot["current_stay"]] if snapshot["current_stay"] else []

            if not rm.is_bookable:
                is_avail_req = False
                reason = "paused"
            elif overlapping:
                is_avail_req = False
                reason = "date_conflict"
            else:
                is_avail_req = True
                reason = None

            if is_avail_req:
                rooms_available_for_requested += 1

            item = RoomSerializer(rm).data
            item["is_available_for_requested_dates"] = is_avail_req
            item["unavailable_reason"] = reason
            item["conflicting_bookings"] = overlapping
            rooms_payload.append(item)

        payload = {
            "today": today.isoformat(),
            "requested_check_in": req_ci.isoformat() if req_ci else None,
            "requested_check_out": req_co.isoformat() if req_co else None,
            "requested_nights": req_nights,
            "summary": {
                "rooms_total": len(rooms_payload),
                "rooms_open": rooms_open,
                "rooms_paused": rooms_paused,
                "rooms_occupied_today": rooms_occupied_today,
                "rooms_confirmed_today": rooms_confirmed_today,
                "rooms_pending_today": rooms_pending_today,
                "rooms_available_today": rooms_available_today,
                "rooms_checking_in_today": rooms_checking_in_today,
                "rooms_checking_out_today": rooms_checking_out_today,
                "rooms_available_for_requested_dates": rooms_available_for_requested,
            },
            "rooms": rooms_payload,
        }
        cached_set(cache_key, payload, timeout=60)
        return Response(payload)

    @extend_schema(
        tags=["Rooms"],
        request=RoomAvailabilitySerializer,
        responses={200: RoomSerializer},
    )
    @action(detail=True, methods=["patch"], url_path="availability")
    def set_availability(self, request, pk=None):
        room = self.get_object()
        serializer = RoomAvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        room.is_bookable = serializer.validated_data["is_bookable"]
        room.save(update_fields=["is_bookable", "updated_at"])
        return Response(self.get_serializer(room).data)

    @extend_schema(
        tags=["Rooms"],
        request=RoomImageUploadSerializer,
        responses={200: RoomSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="upload-image",
        parser_classes=[MultiPartParser, FormParser],
    )
    def upload_image(self, request, pk=None):
        """Upload one (`image`) or multiple (`images`) photos for a room (JPG/PNG/WebP, max 5 MB each)."""
        room = self.get_object()
        files = list(request.FILES.getlist("images"))
        if not files and "image" in request.FILES:
            files = [request.FILES["image"]]

        if not files:
            return Response(
                {"detail": "Provide at least one image file in 'image' or 'images'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for uploaded in files:
            ext = Path(uploaded.name).suffix.lower()
            if ext not in ALLOWED_IMAGE_EXTENSIONS:
                return Response(
                    {"detail": f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if uploaded.size > MAX_IMAGE_SIZE_BYTES:
                return Response(
                    {"detail": f"Image '{uploaded.name}' exceeds the 5 MB size limit."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        target_dir = Path(settings.MEDIA_ROOT) / "room_images"
        target_dir.mkdir(parents=True, exist_ok=True)

        images = list(room.images or [])
        for uploaded in files:
            ext = Path(uploaded.name).suffix.lower()
            filename = f"{uuid4().hex}{ext}"
            file_path = target_dir / filename
            with open(file_path, "wb") as destination:
                for chunk in uploaded.chunks():
                    destination.write(chunk)
            images.append(f"{settings.MEDIA_URL}room_images/{filename}")

        room.images = images
        room.save(update_fields=["images", "updated_at"])
        return Response(self.get_serializer(room).data)

    @extend_schema(
        tags=["Rooms"],
        request=RoomImageRemoveSerializer,
        responses={200: RoomSerializer},
    )
    @action(detail=True, methods=["post"], url_path="remove-image")
    def remove_image(self, request, pk=None):
        """Remove a specific image URL from a room and delete the local file if stored under MEDIA_ROOT/room_images."""
        room = self.get_object()
        serializer = RoomImageRemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image_url = serializer.validated_data["image_url"].strip()

        images = list(room.images or [])
        if image_url not in images:
            return Response({"detail": "Image not found on this room."}, status=status.HTTP_404_NOT_FOUND)

        images = [img for img in images if img != image_url]
        room.images = images
        room.save(update_fields=["images", "updated_at"])

        prefix = f"{settings.MEDIA_URL}room_images/"
        if image_url.startswith(prefix):
            room_images_dir = (Path(settings.MEDIA_ROOT) / "room_images").resolve()
            candidate = (room_images_dir / Path(image_url[len(prefix):]).name).resolve()
            if candidate.parent == room_images_dir and candidate.is_file():
                try:
                    candidate.unlink()
                except OSError:
                    pass

        return Response(self.get_serializer(room).data)

    def destroy(self, request, *args, **kwargs):
        room = self.get_object()
        if room.occupied_nights.exists():
            return Response(
                {"detail": "Cannot delete this room because it has active (non-cancelled) bookings. Pause or cancel those bookings first."},
                status=status.HTTP_409_CONFLICT,
            )
        room.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
