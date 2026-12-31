from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.rooms.models import Room
from apps.rooms.serializers import room_to_dict
from config.cache_utils import build_cache_key, bump_cache_version, cached_get, cached_set

from .models import Booking, BookingNotification, BookingRoomNight

UPDATABLE_BOT_FIELDS = {
    "guest_name",
    "contact_number",
    "check_in",
    "check_out",
    "adults",
    "children",
    "room_names",
    "room_ids",
    "special_requests",
    "dining_preferences",
    "allergies",
}


def _to_date(value) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        raise ValueError(f"Invalid date: {value!r}. Use YYYY-MM-DD.")


def _nights(check_in: date, check_out: date) -> list[date]:
    if check_out <= check_in:
        raise ValueError("check_out must be after check_in.")
    return [check_in + timedelta(days=n) for n in range((check_out - check_in).days)]


def _today_kampala() -> date:
    return timezone.localdate()


def booking_to_dict(booking: Booking) -> dict:
    # Sort in Python from prefetched rooms cache when available to avoid extra SQL queries
    rooms = sorted(booking.rooms.all(), key=lambda r: r.id)
    return {
        "id": booking.id,
        "booked_by_user_id": booking.booked_by_user_id,
        "created_by_admin_id": booking.created_by_admin_id,
        "source": booking.source,
        "guest_name": booking.guest_name,
        "contact_number": booking.contact_number,
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "nights": booking.nights_count,
        "adults": booking.adults,
        "children": booking.children,
        "room_ids": [r.id for r in rooms],
        "room_names": [r.room_name for r in rooms],
        "special_requests": booking.special_requests,
        "dining_preferences": booking.dining_preferences,
        "allergies": booking.allergies,
        "total_price": f"{booking.total_price:.2f}" if booking.total_price is not None else None,
        "status": booking.status,
        "created_at": booking.created_at.isoformat() if booking.created_at else None,
        "updated_at": booking.updated_at.isoformat() if booking.updated_at else None,
    }


def create_booking_notification(
    booking: Booking,
    event_type: str,
    rooms: list[Room] | None = None,
) -> BookingNotification:
    room_objs = rooms if rooms is not None else sorted(booking.rooms.all(), key=lambda r: r.id)
    room_names = [r.room_name for r in room_objs]
    rooms_str = ", ".join(room_names) or "N/A"
    dates_str = f"{booking.check_in.isoformat()} to {booking.check_out.isoformat()}"

    if event_type == BookingNotification.EventType.BOOKING_CREATED:
        status_note = "Pending (open)" if booking.status == Booking.Status.OPEN else booking.status.capitalize()
        title = f"New booking #{booking.id} — {booking.guest_name}"
        message = (
            f"{booking.guest_name} booked {rooms_str} ({dates_str}, {booking.nights_count} night(s)) "
            f"via {booking.source}. Status: {status_note}."
        )
    elif event_type == BookingNotification.EventType.BOOKING_CONFIRMED:
        title = f"Booking #{booking.id} confirmed — {booking.guest_name}"
        message = f"Booking #{booking.id} for {rooms_str} ({dates_str}) is now confirmed."
    elif event_type == BookingNotification.EventType.BOOKING_CANCELLED:
        title = f"Booking #{booking.id} cancelled — {booking.guest_name}"
        message = f"Booking #{booking.id} for {rooms_str} ({dates_str}) was cancelled and dates were released."
    else:
        title = f"Booking #{booking.id} updated — {booking.guest_name}"
        message = (
            f"Booking #{booking.id} for {booking.guest_name} ({rooms_str}, {dates_str}) was updated "
            f"(status: {booking.status})."
        )

    metadata = {
        "booking_id": booking.id,
        "guest_name": booking.guest_name,
        "contact_number": booking.contact_number,
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "nights": booking.nights_count,
        "room_ids": [r.id for r in room_objs],
        "room_names": room_names,
        "status": booking.status,
        "source": booking.source,
        "total_price": f"{booking.total_price:.2f}" if booking.total_price is not None else None,
    }
    return BookingNotification.objects.create(
        booking=booking,
        event_type=event_type,
        title=title,
        message=message,
        metadata=metadata,
    )


def get_unread_booking_notifications_count() -> int:
    cache_key = build_cache_key(("bookings",), "booking_notif_unread")
    cached = cached_get(cache_key)
    if cached is not None:
        return int(cached)
    count = BookingNotification.objects.filter(is_read=False).count()
    cached_set(cache_key, count, timeout=60)
    return count


def resolve_rooms(room_names=None, room_ids=None) -> list[Room]:
    """Resolve active and bookable (open) rooms from room_names or room_ids in a single SQL query."""
    selected: list[Room] = []
    seen_ids: set[int] = set()

    if room_ids:
        clean_ids = [int(rid) for rid in room_ids]
        by_id = {
            r.id: r
            for r in Room.objects.filter(id__in=clean_ids, is_active=True, is_bookable=True)
        }
        for rid in clean_ids:
            room = by_id.get(rid)
            if not room:
                raise ValueError(f"Room with id '{rid}' does not exist or is currently paused.")
            if room.id not in seen_ids:
                selected.append(room)
                seen_ids.add(room.id)
    elif room_names:
        if isinstance(room_names, str):
            room_names = [room_names]
        cleaned_names = [str(n).strip() for n in room_names]
        q_filter = Q()
        for name in cleaned_names:
            if not name:
                raise ValueError("Room '' does not exist or is currently paused.")
            q_filter |= Q(room_name__iexact=name)
        by_lower = {
            r.room_name.lower(): r
            for r in Room.objects.filter(q_filter, is_active=True, is_bookable=True)
        }
        for name in cleaned_names:
            room = by_lower.get(name.lower())
            if not room:
                raise ValueError(f"Room '{name}' does not exist or is currently paused.")
            if room.id not in seen_ids:
                selected.append(room)
                seen_ids.add(room.id)

    if not selected:
        raise ValueError("At least one room is required.")
    return selected


def calculate_total_price(rooms: list[Room], nights_count: int) -> Decimal | None:
    prices = [r.price_per_night for r in rooms]
    if any(p is None for p in prices):
        return None
    total = sum(prices, Decimal("0.00")) * nights_count
    return total.quantize(Decimal("0.01"))


def get_available_rooms(check_in, check_out, exclude_booking_id: str | None = None) -> list[dict]:
    rooms = get_available_room_objects(check_in, check_out, exclude_booking_id=exclude_booking_id)
    return [room_to_dict(r) for r in rooms]


def get_available_room_objects(check_in, check_out, exclude_booking_id: str | None = None):
    ci = _to_date(check_in)
    co = _to_date(check_out)
    nights = _nights(ci, co)
    if nights[0] < _today_kampala():
        raise ValueError("check_in cannot be in the past.")

    occupied_qs = BookingRoomNight.objects.filter(night__in=nights)
    if exclude_booking_id:
        occupied_qs = occupied_qs.exclude(booking_id=str(exclude_booking_id).strip().upper())

    return (
        Room.objects.with_active_stats()
        .filter(is_active=True, is_bookable=True)
        .exclude(id__in=occupied_qs.values("room_id"))
        .order_by("id")
    )


def create_booking(
    guest_name,
    contact_number,
    check_in,
    check_out,
    adults,
    room_names=None,
    room_ids=None,
    children=0,
    special_requests="",
    dining_preferences="",
    allergies="",
    booked_by_user=None,
    created_by_admin=None,
    source=Booking.Source.WHATSAPP,
    status=Booking.Status.OPEN,
    reject_past: bool = True,
) -> dict:
    try:
        ci = _to_date(check_in)
        co = _to_date(check_out)
        nights = _nights(ci, co)
        if reject_past and ci < _today_kampala():
            return {"success": False, "reason": "check_in cannot be in the past."}

        clean_name = (guest_name or "").strip()
        clean_contact = str(contact_number or "").strip()
        if not clean_name:
            return {"success": False, "reason": "guest_name is required."}
        if not clean_contact:
            return {"success": False, "reason": "contact_number is required."}

        adults_int = int(adults)
        children_int = int(children or 0)
        if adults_int < 1:
            return {"success": False, "reason": "adults must be at least 1."}
        if children_int < 0:
            return {"success": False, "reason": "children cannot be negative."}

        if status not in Booking.Status.values:
            return {"success": False, "reason": f"Invalid status: {status!r}."}

        selected_rooms = resolve_rooms(room_names=room_names, room_ids=room_ids)

        max_capacity = sum(r.max_guests for r in selected_rooms)
        if adults_int + children_int > max_capacity:
            return {
                "success": False,
                "reason": (
                    f"Guest count ({adults_int + children_int}) exceeds the selected rooms' "
                    f"combined capacity of {max_capacity} guests."
                ),
            }

        with transaction.atomic():
            if status != Booking.Status.CANCELLED:
                taken_ids = set(
                    BookingRoomNight.objects.filter(
                        room_id__in=[r.id for r in selected_rooms],
                        night__in=nights,
                    ).values_list("room_id", flat=True)
                )
                if taken_ids:
                    taken_names = ", ".join(r.room_name for r in selected_rooms if r.id in taken_ids)
                    return {
                        "success": False,
                        "reason": f"Already booked for these dates: {taken_names}.",
                    }

            total_price = calculate_total_price(selected_rooms, len(nights))
            booking = Booking.objects.create(
                booked_by_user=booked_by_user,
                created_by_admin=created_by_admin,
                source=source,
                guest_name=clean_name,
                contact_number=clean_contact,
                check_in=ci,
                check_out=co,
                adults=adults_int,
                children=children_int,
                special_requests=(special_requests or "").strip(),
                dining_preferences=(dining_preferences or "").strip(),
                allergies=(allergies or "").strip(),
                total_price=total_price,
                status=status,
            )
            booking.rooms.set(selected_rooms)

            if status != Booking.Status.CANCELLED:
                BookingRoomNight.objects.bulk_create(
                    [
                        BookingRoomNight(booking=booking, room=room, night=night)
                        for room in selected_rooms
                        for night in nights
                    ]
                )

            create_booking_notification(
                booking,
                BookingNotification.EventType.BOOKING_CREATED,
                rooms=selected_rooms,
            )

        bump_cache_version("bookings", "rooms")
        booking = Booking.objects.with_related().get(pk=booking.pk)
        return {"success": True, "booking_data": booking_to_dict(booking), "booking": booking}

    except IntegrityError:
        return {
            "success": False,
            "reason": "One or more of the rooms are already booked for these dates.",
        }
    except (ValueError, TypeError) as exc:
        return {"success": False, "reason": str(exc)}


def get_booking(booking_id: str) -> dict | None:
    if not booking_id:
        return None
    booking = (
        Booking.objects.with_related()
        .filter(id=str(booking_id).strip().upper())
        .first()
    )
    return booking_to_dict(booking) if booking else None


def update_booking(booking_id: str, allow_status_change: bool = False, **changes) -> dict | None:
    if not booking_id:
        return None
    booking = Booking.objects.with_related().filter(id=str(booking_id).strip().upper()).first()
    if not booking:
        return None

    allowed = set(UPDATABLE_BOT_FIELDS)
    if allow_status_change:
        allowed.add("status")
    unknown = set(changes) - allowed
    if unknown:
        return {"success": False, "reason": f"Unknown field(s): {', '.join(sorted(unknown))}."}

    if booking.status == Booking.Status.CANCELLED and not allow_status_change:
        return {"success": False, "reason": "A cancelled booking cannot be updated."}

    old_status = booking.status
    new_check_in = _to_date(changes["check_in"]) if "check_in" in changes else booking.check_in
    new_check_out = _to_date(changes["check_out"]) if "check_out" in changes else booking.check_out
    if "check_in" in changes and new_check_in != booking.check_in and new_check_in < _today_kampala():
        return {"success": False, "reason": "check_in cannot be in the past."}

    nights = _nights(new_check_in, new_check_out)

    stay_changed = False
    new_rooms = sorted(booking.rooms.all(), key=lambda r: r.id)
    if "room_ids" in changes or "room_names" in changes:
        new_rooms = resolve_rooms(
            room_names=changes.get("room_names"),
            room_ids=changes.get("room_ids"),
        )
        stay_changed = True
    if "check_in" in changes or "check_out" in changes:
        stay_changed = True

    new_status = changes.get("status", booking.status)
    if new_status not in Booking.Status.values:
        return {"success": False, "reason": f"Invalid status: {new_status!r}."}
    status_changed = new_status != old_status

    new_adults = int(changes["adults"]) if "adults" in changes else booking.adults
    new_children = int(changes["children"] or 0) if "children" in changes else booking.children
    if new_adults < 1:
        return {"success": False, "reason": "adults must be at least 1."}
    if new_children < 0:
        return {"success": False, "reason": "children cannot be negative."}
    if ("adults" in changes or "children" in changes or "room_ids" in changes or "room_names" in changes):
        max_capacity = sum(r.max_guests for r in new_rooms)
        if new_adults + new_children > max_capacity:
            return {
                "success": False,
                "reason": (
                    f"Guest count ({new_adults + new_children}) exceeds the selected rooms' "
                    f"combined capacity of {max_capacity} guests."
                ),
            }

    try:
        with transaction.atomic():
            if "guest_name" in changes:
                name = str(changes["guest_name"] or "").strip()
                if not name:
                    return {"success": False, "reason": "guest_name cannot be empty."}
                booking.guest_name = name
            if "contact_number" in changes:
                contact = str(changes["contact_number"] or "").strip()
                if not contact:
                    return {"success": False, "reason": "contact_number cannot be empty."}
                booking.contact_number = contact
            if "adults" in changes:
                booking.adults = new_adults
            if "children" in changes:
                booking.children = new_children
            for text_field in ("special_requests", "dining_preferences", "allergies"):
                if text_field in changes:
                    setattr(booking, text_field, str(changes[text_field] or "").strip())

            booking.check_in = new_check_in
            booking.check_out = new_check_out
            booking.status = new_status

            if stay_changed:
                booking.total_price = calculate_total_price(new_rooms, len(nights))

            if stay_changed or status_changed:
                booking.occupied_nights.all().delete()
                if new_status != Booking.Status.CANCELLED:
                    conflict_ids = set(
                        BookingRoomNight.objects.filter(
                            room_id__in=[r.id for r in new_rooms],
                            night__in=nights,
                        )
                        .exclude(booking=booking)
                        .values_list("room_id", flat=True)
                    )
                    if conflict_ids:
                        conflict_names = ", ".join(r.room_name for r in new_rooms if r.id in conflict_ids)
                        raise ValueError(f"Already booked for these dates: {conflict_names}.")

                    BookingRoomNight.objects.bulk_create(
                        [
                            BookingRoomNight(booking=booking, room=room, night=night)
                            for room in new_rooms
                            for night in nights
                        ]
                    )

            booking.save()
            if "room_ids" in changes or "room_names" in changes:
                booking.rooms.set(new_rooms)

            if status_changed and new_status == Booking.Status.CONFIRMED:
                notif_event = BookingNotification.EventType.BOOKING_CONFIRMED
            elif status_changed and new_status == Booking.Status.CANCELLED:
                notif_event = BookingNotification.EventType.BOOKING_CANCELLED
            else:
                notif_event = BookingNotification.EventType.BOOKING_UPDATED
            create_booking_notification(booking, notif_event, rooms=new_rooms)

    except IntegrityError:
        return {
            "success": False,
            "reason": "One or more of the rooms are already booked for these dates.",
        }

    bump_cache_version("bookings", "rooms")
    booking = Booking.objects.with_related().get(pk=booking.pk)
    return {"success": True, "booking_data": booking_to_dict(booking), "booking": booking}


def cancel_booking(booking_id: str) -> dict | None:
    if not booking_id:
        return None
    with transaction.atomic():
        booking = Booking.objects.with_related().filter(id=str(booking_id).strip().upper()).first()
        if not booking:
            return None
        was_cancelled = booking.status == Booking.Status.CANCELLED
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status", "updated_at"])
        booking.occupied_nights.all().delete()
        if not was_cancelled:
            create_booking_notification(booking, BookingNotification.EventType.BOOKING_CANCELLED)
    bump_cache_version("bookings", "rooms")
    return booking_to_dict(booking)


def delete_booking(booking_id: str) -> bool:
    with transaction.atomic():
        booking = Booking.objects.filter(id=str(booking_id).strip().upper()).first()
        if not booking:
            return False
        booking.delete()
    bump_cache_version("bookings", "rooms")
    return True


def get_booking_calendar(
    *,
    start_date: str | date | None = None,
    end_date: str | date | None = None,
    room_id: int | str | None = None,
    floor: str | None = None,
    status_filter: str | None = None,
    include_cancelled: bool = False,
) -> dict:
    """
    Build a complete hotel room & day occupancy calendar matrix in constant O(1) SQL queries.
    - `open` bookings represent pending / awaiting-confirmation reservations (`state="pending"`).
    - `confirmed` bookings represent confirmed reservations (`state="booked"`).
    """
    today = _today_kampala()
    start = _to_date(start_date) if start_date else today.replace(day=1)
    end = _to_date(end_date) if end_date else (start + timedelta(days=30))
    if end < start:
        raise ValueError("end_date must be on or after start_date.")
    total_days = (end - start).days + 1
    if total_days > 366:
        raise ValueError("Calendar range cannot exceed 366 days.")

    normalized_status = (status_filter or "").strip().lower()
    if normalized_status == "pending":
        normalized_status = Booking.Status.OPEN
    if normalized_status and normalized_status not in Booking.Status.values:
        raise ValueError(
            f"Invalid status '{status_filter}'. Allowed: open (or pending), confirmed, cancelled."
        )
    if normalized_status == Booking.Status.CANCELLED:
        include_cancelled = True

    clean_floor = (floor or "").strip().lower()
    if clean_floor and clean_floor not in Room.Floor.values:
        raise ValueError(f"Invalid floor '{floor}'. Allowed: ground_floor, first_floor.")

    clean_room_id: int | None = None
    if room_id not in (None, ""):
        try:
            clean_room_id = int(room_id)
        except (TypeError, ValueError):
            raise ValueError("room_id must be a valid integer.")

    cache_key = build_cache_key(
        ("bookings", "rooms"),
        "booking_calendar",
        today.isoformat(),
        start.isoformat(),
        end.isoformat(),
        clean_room_id,
        clean_floor,
        normalized_status,
        include_cancelled,
    )
    cached = cached_get(cache_key)
    if cached is not None:
        return cached

    rooms_qs = Room.objects.with_active_stats().filter(is_active=True).order_by("id")
    if clean_room_id is not None:
        rooms_qs = rooms_qs.filter(id=clean_room_id)
    if clean_floor:
        rooms_qs = rooms_qs.filter(floor=clean_floor)
    rooms = list(rooms_qs)
    room_ids_set = {r.id for r in rooms}

    bookings_qs = (
        Booking.objects.with_related()
        .filter(check_in__lte=end, check_out__gte=start)
        .order_by("check_in", "id")
    )
    if clean_room_id is not None:
        bookings_qs = bookings_qs.filter(rooms__id=clean_room_id).distinct()
    elif clean_floor:
        bookings_qs = bookings_qs.filter(rooms__floor=clean_floor).distinct()
    if normalized_status:
        bookings_qs = bookings_qs.filter(status=normalized_status)
    elif not include_cancelled:
        bookings_qs = bookings_qs.exclude(status=Booking.Status.CANCELLED)

    bookings = list(bookings_qs)
    date_list = [start + timedelta(days=i) for i in range(total_days)]

    # Index room-night occupancy and check-out events per (room_id, date)
    bookings_by_room: dict[int, list[dict]] = {r.id: [] for r in rooms}
    night_map: dict[tuple[int, date], Booking] = {}
    checkout_map: dict[tuple[int, date], list[str]] = {}

    confirmed_bookings_count = 0
    pending_bookings_count = 0
    cancelled_bookings_count = 0
    overlapping_bookings_total = 0

    for bk in bookings:
        bk_rooms = [r for r in bk.rooms.all() if r.id in room_ids_set]
        if not bk_rooms:
            continue

        # A booking overlaps the night window if [check_in, check_out) intersects [start, end]
        overlaps_nights = bk.check_in <= end and bk.check_out > start
        if overlaps_nights:
            overlapping_bookings_total += 1
            if bk.status == Booking.Status.CONFIRMED:
                confirmed_bookings_count += 1
            elif bk.status == Booking.Status.OPEN:
                pending_bookings_count += 1
            elif bk.status == Booking.Status.CANCELLED:
                cancelled_bookings_count += 1

        bk_summary = {
            "booking_id": bk.id,
            "guest_name": bk.guest_name,
            "contact_number": bk.contact_number,
            "check_in": bk.check_in.isoformat(),
            "check_out": bk.check_out.isoformat(),
            "nights": bk.nights_count,
            "adults": bk.adults,
            "children": bk.children,
            "status": bk.status,
            "is_pending": bk.status == Booking.Status.OPEN,
            "source": bk.source,
            "total_price": f"{bk.total_price:.2f}" if bk.total_price is not None else None,
        }

        for r in bk_rooms:
            if overlaps_nights:
                bookings_by_room[r.id].append(bk_summary)
            if bk.status != Booking.Status.CANCELLED:
                if start <= bk.check_out <= end:
                    checkout_map.setdefault((r.id, bk.check_out), []).append(bk.id)
                stay_start = max(bk.check_in, start)
                stay_end = min(bk.check_out - timedelta(days=1), end)
                cur = stay_start
                while cur <= stay_end:
                    night_map[(r.id, cur)] = bk
                    cur += timedelta(days=1)

    confirmed_room_nights = 0
    pending_room_nights = 0
    available_room_nights = 0
    paused_room_nights = 0

    day_buckets: dict[date, dict] = {
        d: {
            "date": d.isoformat(),
            "booked_rooms_count": 0,
            "pending_rooms_count": 0,
            "available_rooms_count": 0,
            "paused_rooms_count": 0,
            "check_ins_count": 0,
            "check_outs_count": 0,
            "entries": [],
        }
        for d in date_list
    }

    rooms_payload = []
    for r in rooms:
        room_days = []
        for d in date_list:
            occ = night_map.get((r.id, d))
            co_ids = checkout_map.get((r.id, d), [])
            is_check_out = len(co_ids) > 0
            if is_check_out:
                day_buckets[d]["check_outs_count"] += len(co_ids)

            if occ is not None:
                is_pending = occ.status == Booking.Status.OPEN
                state = "pending" if is_pending else "booked"
                is_check_in = occ.check_in == d
                if is_check_in:
                    day_buckets[d]["check_ins_count"] += 1
                if is_pending:
                    pending_room_nights += 1
                    day_buckets[d]["pending_rooms_count"] += 1
                else:
                    confirmed_room_nights += 1
                    day_buckets[d]["booked_rooms_count"] += 1

                day_buckets[d]["entries"].append({
                    "room_id": r.id,
                    "room_name": r.room_name,
                    "booking_id": occ.id,
                    "guest_name": occ.guest_name,
                    "status": occ.status,
                    "state": state,
                    "is_check_in": is_check_in,
                })
                room_days.append({
                    "date": d.isoformat(),
                    "state": state,
                    "booking_id": occ.id,
                    "guest_name": occ.guest_name,
                    "booking_status": occ.status,
                    "is_check_in": is_check_in,
                    "is_check_out": is_check_out,
                    "check_out_booking_id": co_ids[0] if co_ids else None,
                })
            else:
                if r.is_bookable:
                    state = "available"
                    available_room_nights += 1
                    day_buckets[d]["available_rooms_count"] += 1
                else:
                    state = "paused"
                    paused_room_nights += 1
                    day_buckets[d]["paused_rooms_count"] += 1

                room_days.append({
                    "date": d.isoformat(),
                    "state": state,
                    "booking_id": None,
                    "guest_name": None,
                    "booking_status": None,
                    "is_check_in": False,
                    "is_check_out": is_check_out,
                    "check_out_booking_id": co_ids[0] if co_ids else None,
                })

        rooms_payload.append({
            "room_id": r.id,
            "room_name": r.room_name,
            "floor": r.floor,
            "price_per_night": f"{r.price_per_night:.2f}" if r.price_per_night is not None else None,
            "max_guests": r.max_guests,
            "is_bookable": r.is_bookable,
            "availability_status": r.availability_status,
            "active_bookings_count": int(getattr(r, "active_bookings_count", 0) or 0),
            "is_occupied_today": bool(getattr(r, "is_occupied_today", False)),
            "images": list(r.images or []),
            "bookings": bookings_by_room[r.id],
            "days": room_days,
        })

    occupied_room_nights = confirmed_room_nights + pending_room_nights
    total_capacity_nights = len(rooms) * total_days
    occupancy_rate = (
        round(min((occupied_room_nights / total_capacity_nights) * 100, 100.0), 1)
        if total_capacity_nights
        else 0.0
    )

    open_rooms = sum(1 for r in rooms if r.is_bookable)
    paused_rooms = len(rooms) - open_rooms

    payload = {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "today": today.isoformat(),
        "total_days": total_days,
        "summary": {
            "total_rooms": len(rooms),
            "open_rooms": open_rooms,
            "paused_rooms": paused_rooms,
            "overlapping_bookings_total": overlapping_bookings_total,
            "confirmed_bookings": confirmed_bookings_count,
            "pending_bookings": pending_bookings_count,
            "cancelled_bookings": cancelled_bookings_count,
            "occupied_room_nights": occupied_room_nights,
            "confirmed_room_nights": confirmed_room_nights,
            "pending_room_nights": pending_room_nights,
            "available_room_nights": available_room_nights,
            "paused_room_nights": paused_room_nights,
            "occupancy_rate": occupancy_rate,
        },
        "rooms": rooms_payload,
        "days": [day_buckets[d] for d in date_list],
    }
    cached_set(cache_key, payload, timeout=60)
    return payload
