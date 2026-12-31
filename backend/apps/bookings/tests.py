from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import connection, connections
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.bookings.models import Booking, BookingNotification
from apps.bookings.services import cancel_booking, create_booking, get_available_rooms, update_booking
from apps.rooms.models import Room

DAY = date.today() + timedelta(days=30)


def day(offset: int) -> str:
    return (DAY + timedelta(days=offset)).isoformat()


class BookingServiceAndConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.mint = Room.objects.create(room_name="Mint", floor="first_floor", price_per_night=Decimal("100.50"))
        self.aloe = Room.objects.create(room_name="Aloe", floor="ground_floor", price_per_night=Decimal("80.00"))
        self.paused = Room.objects.create(room_name="Ginger", floor="ground_floor", is_bookable=False)

    def _try_book(self, start=0, end=2, rooms=("Mint",), **extra):
        try:
            return create_booking(
                guest_name="Ann",
                contact_number="256700111222",
                check_in=day(start),
                check_out=day(end),
                adults=2,
                room_names=list(rooms),
                **extra,
            )
        finally:
            connections.close_all()

    def test_simultaneous_bookings_only_one_wins(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: self._try_book(), range(6)))
        self.assertEqual(sum(1 for r in results if r["success"]), 1)
        self.assertEqual(Booking.objects.count(), 1)

    def test_overlap_rejected_back_to_back_allowed_and_cancel_frees(self):
        res1 = self._try_book(0, 2, rooms=["mint", "Aloe"])
        self.assertTrue(res1["success"])
        self.assertEqual(res1["booking_data"]["total_price"], "361.00")

        overlap = self._try_book(1, 3, rooms=["Mint"])
        self.assertFalse(overlap["success"])
        self.assertIn("Mint", overlap["reason"])

        back_to_back = self._try_book(2, 4, rooms=["Mint"])
        self.assertTrue(back_to_back["success"])

        free_names = [r["room_name"] for r in get_available_rooms(day(0), day(2))]
        self.assertEqual(free_names, [])

        cancel_booking(res1["booking_data"]["id"])
        free_after = [r["room_name"] for r in get_available_rooms(day(0), day(2))]
        self.assertEqual(free_after, ["Mint", "Aloe"])

        updated = update_booking(back_to_back["booking_data"]["id"], check_in=day(1))
        self.assertTrue(updated["success"])
        self.assertEqual(updated["booking_data"]["total_price"], "301.50")


class BookingAPITests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )
        self.client.force_authenticate(user=self.admin)
        self.room = Room.objects.create(
            room_name="Lavender",
            floor="first_floor",
            price_per_night=Decimal("150.00"),
            max_guests=3,
        )

    def test_manual_booking_crud_and_available_rooms(self):
        avail = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(avail.status_code, status.HTTP_200_OK)
        self.assertEqual(len(avail.data), 1)

        create_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "John Doe",
                "contact_number": "256700999888",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 2,
                "children": 1,
                "room_ids": [self.room.id],
                "special_requests": "Late check-in",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        booking_id = create_resp.data["id"]
        self.assertEqual(create_resp.data["source"], "manual")
        self.assertEqual(create_resp.data["total_price"], "300.00")

        # Update status to confirmed & extend stay
        patch_resp = self.client.patch(
            f"/api/v1/bookings/{booking_id}/",
            {"status": "confirmed", "check_out": day(3)},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["status"], "confirmed")
        self.assertEqual(patch_resp.data["total_price"], "450.00")

        # No longer available during booked dates
        avail_after = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(len(avail_after.data), 0)

        # Delete frees room
        del_resp = self.client.delete(f"/api/v1/bookings/{booking_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        avail_freed = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(len(avail_freed.data), 1)

    def test_booking_validation_edge_cases(self):
        # Past check-in rejected
        past_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Past Guest",
                "contact_number": "256700000001",
                "check_in": (date.today() - timedelta(days=2)).isoformat(),
                "check_out": date.today().isoformat(),
                "adults": 1,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(past_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Same-day check-out <= check-in rejected
        bad_dates = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Same Day",
                "contact_number": "256700000002",
                "check_in": day(0),
                "check_out": day(0),
                "adults": 1,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(bad_dates.status_code, status.HTTP_400_BAD_REQUEST)

        # Exceeding combined room max_guests capacity rejected
        over_cap = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Big Group",
                "contact_number": "256700000003",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 5,
                "children": 2,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(over_cap.status_code, status.HTTP_400_BAD_REQUEST)

        # Paused room cannot be booked
        paused_room = Room.objects.create(room_name="PausedSuite", floor="ground_floor", is_bookable=False)
        paused_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Waiter",
                "contact_number": "256700000004",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 1,
                "room_ids": [paused_room.id],
            },
            format="json",
        )
        self.assertEqual(paused_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Cancel is idempotent
        ok = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Idemp Guest",
                "contact_number": "256700000005",
                "check_in": day(5),
                "check_out": day(7),
                "adults": 2,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        bid = ok.data["id"]
        c1 = self.client.post(f"/api/v1/bookings/{bid}/cancel/")
        c2 = self.client.post(f"/api/v1/bookings/{bid}/cancel/")
        self.assertEqual(c1.status_code, status.HTTP_200_OK)
        self.assertEqual(c2.status_code, status.HTTP_200_OK)
        self.assertEqual(c2.data["status"], "cancelled")

    def test_calendar_occupancy_pending_confirmed_paused_and_validation(self):
        cache.clear()
        aloe = Room.objects.create(
            room_name="Aloe",
            floor="ground_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
        )
        paused = Room.objects.create(
            room_name="Ginger",
            floor="ground_floor",
            price_per_night=Decimal("110.00"),
            is_bookable=False,
        )

        # Confirmed booking on Lavender: day(0)..day(2) (2 nights: day(0), day(1); check-out day(2))
        b1 = create_booking(
            guest_name="Confirmed Guest",
            contact_number="256700111000",
            check_in=day(0),
            check_out=day(2),
            adults=2,
            room_ids=[self.room.id],
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.MANUAL,
        )
        self.assertTrue(b1["success"])

        # Back-to-back pending (`open`) booking on Lavender: day(2)..day(4)
        b2 = create_booking(
            guest_name="Pending Guest",
            contact_number="256700222000",
            check_in=day(2),
            check_out=day(4),
            adults=2,
            room_ids=[self.room.id, aloe.id],
            status=Booking.Status.OPEN,
            source=Booking.Source.WHATSAPP,
        )
        self.assertTrue(b2["success"])

        cal_url = f"/api/v1/bookings/calendar/?start_date={day(0)}&end_date={day(4)}"
        resp = self.client.get(cal_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["total_days"], 5)
        self.assertEqual(resp.data["summary"]["total_rooms"], 3)
        self.assertEqual(resp.data["summary"]["open_rooms"], 2)
        self.assertEqual(resp.data["summary"]["paused_rooms"], 1)
        self.assertEqual(resp.data["summary"]["confirmed_bookings"], 1)
        self.assertEqual(resp.data["summary"]["pending_bookings"], 1)
        self.assertEqual(resp.data["summary"]["confirmed_room_nights"], 2)
        self.assertEqual(resp.data["summary"]["pending_room_nights"], 4)  # 2 rooms * 2 nights

        by_room = {r["room_name"]: r for r in resp.data["rooms"]}
        lav_days = {d["date"]: d for d in by_room["Lavender"]["days"]}
        self.assertEqual(lav_days[day(0)]["state"], "booked")
        self.assertTrue(lav_days[day(0)]["is_check_in"])
        # On day(2), b1 checks out AND b2 (pending) checks in!
        self.assertEqual(lav_days[day(2)]["state"], "pending")
        self.assertTrue(lav_days[day(2)]["is_check_in"])
        self.assertTrue(lav_days[day(2)]["is_check_out"])
        self.assertEqual(lav_days[day(2)]["check_out_booking_id"], b1["booking"].id)
        self.assertEqual(lav_days[day(4)]["state"], "available")
        self.assertTrue(lav_days[day(4)]["is_check_out"])

        # Paused room reports state='paused'
        ginger_days = by_room[paused.room_name]["days"]
        self.assertTrue(all(d["state"] == "paused" for d in ginger_days))

        # Second identical calendar call hits cache (0 DB queries after auth)
        with CaptureQueriesContext(connection) as cached_ctx:
            cached_resp = self.client.get(cal_url)
        self.assertEqual(cached_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cached_ctx), 0)

        # Filtering by status=pending (alias for open) only includes pending booking
        pending_only = self.client.get(f"{cal_url}&status=pending")
        self.assertEqual(pending_only.status_code, status.HTTP_200_OK)
        self.assertEqual(pending_only.data["summary"]["confirmed_bookings"], 0)
        self.assertEqual(pending_only.data["summary"]["pending_bookings"], 1)

        # Validation edge cases
        self.assertEqual(
            self.client.get(f"/api/v1/bookings/calendar/?start_date={day(5)}&end_date={day(2)}").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/bookings/calendar/?start_date={day(0)}&end_date={day(400)}").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get("/api/v1/bookings/calendar/?status=unknown").status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_active_stays_and_room_occupancy_today(self):
        cache.clear()
        today = timezone.localdate()
        aloe = Room.objects.create(room_name="Aloe", floor="ground_floor", price_per_night=Decimal("100.00"))

        # Currently in-house stay (checked in yesterday, checks out tomorrow)
        in_house = create_booking(
            guest_name="InHouse Guest",
            contact_number="256700333111",
            check_in=today - timedelta(days=1),
            check_out=today + timedelta(days=1),
            adults=2,
            room_ids=[self.room.id],
            status=Booking.Status.CONFIRMED,
            reject_past=False,
        )
        self.assertTrue(in_house["success"])

        # Checking out today (checked in 2 days ago, check_out == today)
        departing = create_booking(
            guest_name="Departing Guest",
            contact_number="256700333222",
            check_in=today - timedelta(days=2),
            check_out=today,
            adults=1,
            room_ids=[aloe.id],
            status=Booking.Status.CONFIRMED,
            reject_past=False,
        )
        self.assertTrue(departing["success"])

        # Upcoming pending stay on Aloe
        upcoming_pending = create_booking(
            guest_name="Future Guest",
            contact_number="256700333444",
            check_in=today + timedelta(days=3),
            check_out=today + timedelta(days=5),
            adults=2,
            room_ids=[aloe.id],
            status=Booking.Status.OPEN,
        )
        self.assertTrue(upcoming_pending["success"])

        stays_resp = self.client.get("/api/v1/bookings/active-stays/")
        self.assertEqual(stays_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(stays_resp.data["in_house_count"], 1)
        self.assertEqual(stays_resp.data["checking_out_today_count"], 1)
        self.assertEqual(stays_resp.data["upcoming_count"], 1)
        self.assertEqual(stays_resp.data["pending_confirmation_count"], 1)

        rooms_resp = self.client.get("/api/v1/rooms/")
        self.assertEqual(rooms_resp.status_code, status.HTTP_200_OK)
        rooms_by_name = {r["room_name"]: r for r in rooms_resp.data["results"]}
        self.assertTrue(rooms_by_name["Lavender"]["is_occupied_today"])
        self.assertEqual(rooms_by_name["Lavender"]["active_bookings_count"], 1)
        self.assertFalse(rooms_by_name["Aloe"]["is_occupied_today"])
        self.assertEqual(rooms_by_name["Aloe"]["active_bookings_count"], 1)

    def test_booking_notifications_lifecycle_and_no_n_plus_one_on_bookings_list(self):
        cache.clear()
        extra_room = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("130.00"),
            max_guests=2,
        )

        # Create 2 bookings -> 2 booking_created notifications
        b1 = create_booking(
            guest_name="Guest One",
            contact_number="256700444001",
            check_in=day(1),
            check_out=day(3),
            adults=2,
            room_ids=[self.room.id, extra_room.id],
        )
        b2 = create_booking(
            guest_name="Guest Two",
            contact_number="256700444002",
            check_in=day(4),
            check_out=day(6),
            adults=2,
            room_ids=[self.room.id, extra_room.id],
        )
        self.assertTrue(b1["success"] and b2["success"])

        unread_resp = self.client.get("/api/v1/bookings/notifications/unread-count/")
        self.assertEqual(unread_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(unread_resp.data["unread_count"], 2)

        # Confirming b1 adds booking_confirmed notification
        self.client.patch(f"/api/v1/bookings/{b1['booking'].id}/", {"status": "confirmed"}, format="json")
        # Cancelling b1 twice adds only ONE booking_cancelled notification
        self.client.post(f"/api/v1/bookings/{b1['booking'].id}/cancel/")
        self.client.post(f"/api/v1/bookings/{b1['booking'].id}/cancel/")

        self.assertEqual(BookingNotification.objects.count(), 4)
        notifs_list = self.client.get("/api/v1/bookings/notifications/?is_read=false")
        self.assertEqual(notifs_list.status_code, status.HTTP_200_OK)
        self.assertEqual(notifs_list.data["count"], 4)

        first_notif_id = notifs_list.data["results"][0]["id"]
        mark_one = self.client.post(f"/api/v1/bookings/notifications/{first_notif_id}/mark-read/")
        self.assertEqual(mark_one.status_code, status.HTTP_200_OK)
        self.assertTrue(mark_one.data["is_read"])

        mark_all = self.client.post("/api/v1/bookings/notifications/mark-all-read/")
        self.assertEqual(mark_all.status_code, status.HTTP_200_OK)
        self.assertEqual(mark_all.data["marked_read"], 3)
        self.assertEqual(
            self.client.get("/api/v1/bookings/notifications/unread-count/").data["unread_count"],
            0,
        )

        # Verify zero N+1 queries on GET /api/v1/bookings/ as booking count grows
        with CaptureQueriesContext(connection) as q_small:
            r_small = self.client.get("/api/v1/bookings/")
        self.assertEqual(r_small.status_code, status.HTTP_200_OK)

        for idx in range(6):
            res = create_booking(
                guest_name=f"Batch Guest {idx}",
                contact_number=f"25670055500{idx}",
                check_in=day(10 + idx * 2),
                check_out=day(11 + idx * 2),
                adults=2,
                room_ids=[self.room.id, extra_room.id],
            )
            self.assertTrue(res["success"])

        with CaptureQueriesContext(connection) as q_large:
            r_large = self.client.get("/api/v1/bookings/")
        self.assertEqual(r_large.status_code, status.HTTP_200_OK)
        self.assertEqual(r_large.data["count"], 8)
        self.assertEqual(len(q_small), len(q_large))
