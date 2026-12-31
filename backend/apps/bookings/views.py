from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.rooms.serializers import RoomSerializer
from config.cache_utils import build_cache_key, bump_cache_version, cached_get, cached_set

from .filters import BookingFilter, BookingNotificationFilter
from .models import Booking, BookingNotification
from .serializers import (
    ActiveStaysResponseSerializer,
    BookingCalendarResponseSerializer,
    BookingNotificationSerializer,
    BookingReadSerializer,
    BookingWriteSerializer,
    MarkAllNotificationsReadResponseSerializer,
    UnreadNotificationsCountSerializer,
)
from .services import (
    cancel_booking,
    create_booking,
    get_available_room_objects,
    get_booking_calendar,
    get_unread_booking_notifications_count,
    update_booking,
)


@extend_schema(tags=["Bookings"])
class BookingViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"[A-Za-z0-9]+"
    filterset_class = BookingFilter
    search_fields = ["id", "guest_name", "contact_number", "rooms__room_name"]
    ordering_fields = ["created_at", "check_in", "check_out", "total_price", "status"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Booking.objects.with_related().distinct()

    def get_object(self):
        lookup_value = self.kwargs.get(self.lookup_field, "")
        self.kwargs[self.lookup_field] = str(lookup_value).strip().upper()
        return super().get_object()

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return BookingWriteSerializer
        return BookingReadSerializer

    @extend_schema(
        tags=["Bookings"],
        request=BookingWriteSerializer,
        responses={201: BookingReadSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = BookingWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = create_booking(
            guest_name=data["guest_name"],
            contact_number=data["contact_number"],
            check_in=data["check_in"],
            check_out=data["check_out"],
            adults=data["adults"],
            children=data.get("children", 0),
            room_ids=data.get("room_ids"),
            room_names=data.get("room_names"),
            special_requests=data.get("special_requests", ""),
            dining_preferences=data.get("dining_preferences", ""),
            allergies=data.get("allergies", ""),
            status=data.get("status", Booking.Status.OPEN),
            created_by_admin=request.user,
            source=Booking.Source.MANUAL,
        )
        if not result["success"]:
            http_status = (
                status.HTTP_409_CONFLICT
                if "already booked" in result["reason"].lower()
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": result["reason"]}, status=http_status)

        return Response(BookingReadSerializer(result["booking"]).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Bookings"],
        request=BookingWriteSerializer,
        responses={200: BookingReadSerializer},
    )
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = BookingWriteSerializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        try:
            result = update_booking(
                instance.id,
                allow_status_change=True,
                **serializer.validated_data,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if result is None:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)
        if not result["success"]:
            http_status = (
                status.HTTP_409_CONFLICT
                if "already booked" in result["reason"].lower()
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": result["reason"]}, status=http_status)

        return Response(BookingReadSerializer(result["booking"]).data)

    def perform_destroy(self, instance):
        instance.delete()
        bump_cache_version("bookings", "rooms")

    @extend_schema(
        tags=["Bookings"],
        request=None,
        responses={200: BookingReadSerializer},
    )
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        instance = self.get_object()
        cancel_booking(instance.id)
        booking = self.get_queryset().get(pk=instance.pk)
        return Response(BookingReadSerializer(booking).data)

    @extend_schema(
        tags=["Bookings"],
        parameters=[
            OpenApiParameter(name="check_in", type=str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter(name="check_out", type=str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter(name="exclude_booking_id", type=str, required=False),
        ],
        responses={200: RoomSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="available-rooms")
    def available_rooms(self, request):
        check_in = request.query_params.get("check_in")
        check_out = request.query_params.get("check_out")
        exclude_booking_id = request.query_params.get("exclude_booking_id")
        if not check_in or not check_out:
            return Response(
                {"detail": "Both check_in and check_out query parameters are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            rooms = get_available_room_objects(check_in, check_out, exclude_booking_id=exclude_booking_id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(RoomSerializer(rooms, many=True).data)

    @extend_schema(
        tags=["Bookings"],
        parameters=[
            OpenApiParameter(
                name="start_date",
                type=str,
                required=False,
                description="Calendar start date (YYYY-MM-DD). Defaults to 1st of current month.",
            ),
            OpenApiParameter(
                name="end_date",
                type=str,
                required=False,
                description="Calendar end date inclusive (YYYY-MM-DD). Defaults to start_date + 30 days (max 366 days).",
            ),
            OpenApiParameter(name="room_id", type=int, required=False, description="Filter to a single room ID."),
            OpenApiParameter(
                name="floor",
                type=str,
                required=False,
                description="Filter by floor: ground_floor or first_floor.",
            ),
            OpenApiParameter(
                name="status",
                type=str,
                required=False,
                description="Filter bookings by status: open (or pending), confirmed, cancelled.",
            ),
            OpenApiParameter(
                name="include_cancelled",
                type=bool,
                required=False,
                description="Include cancelled bookings in summary counts (default false).",
            ),
        ],
        responses={200: BookingCalendarResponseSerializer},
    )
    @action(detail=False, methods=["get"], url_path="calendar")
    def calendar(self, request):
        """
        Return a room-by-date occupancy matrix and day-by-day summary showing booked (`confirmed`),
        pending (`open`), available, and paused rooms, plus check-ins and check-outs.
        """
        include_cancelled = request.query_params.get("include_cancelled", "false").lower() in {
            "1",
            "true",
            "yes",
        }
        try:
            payload = get_booking_calendar(
                start_date=request.query_params.get("start_date"),
                end_date=request.query_params.get("end_date"),
                room_id=request.query_params.get("room_id"),
                floor=request.query_params.get("floor"),
                status_filter=request.query_params.get("status"),
                include_cancelled=include_cancelled,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(payload)

    @extend_schema(
        tags=["Bookings"],
        responses={200: ActiveStaysResponseSerializer},
    )
    @action(detail=False, methods=["get"], url_path="active-stays")
    def active_stays(self, request):
        """
        Inspect currently in-house stays (`check_in <= today < check_out`), today's check-ins,
        today's check-outs, upcoming stays, and pending (`open`) reservations.
        """
        today = timezone.localdate()
        cache_key = build_cache_key(("bookings", "rooms"), "active_stays", today.isoformat())
        cached = cached_get(cache_key)
        if cached is not None:
            return Response(cached)

        active_bookings = list(
            Booking.objects.with_related()
            .exclude(status=Booking.Status.CANCELLED)
            .filter(check_out__gte=today)
            .order_by("check_in", "id")
        )

        in_house = [b for b in active_bookings if b.check_in <= today < b.check_out]
        checking_in_today = [b for b in active_bookings if b.check_in == today]
        checking_out_today = [b for b in active_bookings if b.check_out == today]
        upcoming = [b for b in active_bookings if b.check_in > today]
        pending = [b for b in active_bookings if b.status == Booking.Status.OPEN and b.check_out > today]

        payload = {
            "today": today.isoformat(),
            "in_house_count": len(in_house),
            "checking_in_today_count": len(checking_in_today),
            "checking_out_today_count": len(checking_out_today),
            "upcoming_count": len(upcoming),
            "pending_confirmation_count": len(pending),
            "in_house_stays": BookingReadSerializer(in_house, many=True).data,
            "checking_in_today": BookingReadSerializer(checking_in_today, many=True).data,
            "checking_out_today": BookingReadSerializer(checking_out_today, many=True).data,
            "pending_stays": BookingReadSerializer(pending, many=True).data,
        }
        cached_set(cache_key, payload, timeout=60)
        return Response(payload)


@extend_schema(tags=["Bookings"])
class BookingNotificationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    In-app booking activity notifications (created, updated, confirmed, cancelled)
    with unread counters and single/bulk read actions.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = BookingNotificationSerializer
    filterset_class = BookingNotificationFilter
    search_fields = ["title", "message", "booking__id", "booking__guest_name"]
    ordering_fields = ["created_at", "is_read"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        return BookingNotification.objects.select_related("booking").order_by("-created_at", "-id")

    @extend_schema(
        tags=["Bookings"],
        responses={200: UnreadNotificationsCountSerializer},
    )
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread_count": get_unread_booking_notifications_count()})

    @extend_schema(
        tags=["Bookings"],
        request=None,
        responses={200: BookingNotificationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = timezone.now()
            notif.save(update_fields=["is_read", "read_at"])
            bump_cache_version("bookings")
        return Response(self.get_serializer(notif).data)

    @extend_schema(
        tags=["Bookings"],
        request=None,
        responses={200: MarkAllNotificationsReadResponseSerializer},
    )
    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        updated = BookingNotification.objects.filter(is_read=False).update(
            is_read=True,
            read_at=timezone.now(),
        )
        if updated:
            bump_cache_version("bookings")
        return Response({"success": True, "marked_read": updated})
