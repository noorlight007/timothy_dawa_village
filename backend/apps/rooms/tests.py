import io
import tempfile
from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.bookings.models import Booking
from apps.bookings.services import create_booking
from apps.rooms.models import Room


def _make_png_file(name="suite.png"):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), color=(31, 78, 61)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class RoomTests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )
        self.client.force_authenticate(user=self.admin)

    def test_room_crud_and_availability_toggle(self):
        create_resp = self.client.post(
            "/api/v1/rooms/",
            {
                "room_name": "Basil",
                "floor": "ground_floor",
                "price_per_night": "140.00",
                "max_guests": 3,
                "description": "Garden-facing suite.",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        room_id = create_resp.data["id"]
        self.assertEqual(create_resp.data["availability_status"], "open")

        # Pause room availability
        pause_resp = self.client.patch(
            f"/api/v1/rooms/{room_id}/availability/",
            {"availability_status": "paused"},
            format="json",
        )
        self.assertEqual(pause_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(pause_resp.data["availability_status"], "paused")
        self.assertFalse(pause_resp.data["is_bookable"])

        # Filter paused rooms
        list_resp = self.client.get("/api/v1/rooms/?availability_status=paused")
        self.assertEqual(list_resp.data["count"], 1)
        self.assertEqual(list_resp.data["results"][0]["room_name"], "Basil")

        # Delete unbooked room
        del_resp = self.client.delete(f"/api/v1/rooms/{room_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_upload_image_and_delete_protection_on_active_booking(self):
        room = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("100.00"),
            max_guests=2,
        )
        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            upload_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"image": _make_png_file()},
                format="multipart",
            )
            self.assertEqual(upload_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(upload_resp.data["images"]), 1)

        ci = date.today() + timedelta(days=5)
        co = date.today() + timedelta(days=7)
        result = create_booking(
            guest_name="Ann",
            contact_number="256700000000",
            check_in=ci,
            check_out=co,
            adults=2,
            room_ids=[room.id],
        )
        self.assertTrue(result["success"])

        del_resp = self.client.delete(f"/api/v1/rooms/{room.id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_409_CONFLICT)

    def test_multi_image_upload_remove_and_validation_edge_cases(self):
        room = Room.objects.create(
            room_name="Thyme",
            floor="ground_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
        )
        # Duplicate name (case-insensitive)
        dup = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "thyme", "floor": "first_floor", "max_guests": 2},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Negative price & invalid max_guests
        neg_price = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "Sage", "floor": "ground_floor", "price_per_night": "-10.00", "max_guests": 2},
            format="json",
        )
        self.assertEqual(neg_price.status_code, status.HTTP_400_BAD_REQUEST)

        zero_guests = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "Sage", "floor": "ground_floor", "max_guests": 0},
            format="json",
        )
        self.assertEqual(zero_guests.status_code, status.HTTP_400_BAD_REQUEST)

        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            # Multiple images uploaded at once
            multi_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"images": [_make_png_file("one.png"), _make_png_file("two.png")]},
                format="multipart",
            )
            self.assertEqual(multi_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(multi_resp.data["images"]), 2)

            # Unsupported extension rejected
            bad_file = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
            bad_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"images": [bad_file]},
                format="multipart",
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

            # Remove one image cleanly
            first_url = multi_resp.data["images"][0]
            rem_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/remove-image/",
                {"image_url": first_url},
                format="json",
            )
            self.assertEqual(rem_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(rem_resp.data["images"]), 1)

            # Removing non-existent image returns 404
            missing_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/remove-image/",
                {"image_url": "/media/room_images/does-not-exist.png"},
                format="json",
            )
            self.assertEqual(missing_resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_room_stay_timeline_back_to_back_free_dates_home_dashboard_and_no_n_plus_one(self):
        cache.clear()
        today = timezone.localdate()

        lavender = Room.objects.create(
            room_name="Lavender",
            floor="first_floor",
            price_per_night=Decimal("150.00"),
            max_guests=3,
        )
        aloe = Room.objects.create(
            room_name="Aloe",
            floor="ground_floor",
            price_per_night=Decimal("110.00"),
            max_guests=2,
        )
        mint = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
        )
        ginger_paused = Room.objects.create(
            room_name="Ginger",
            floor="ground_floor",
            price_per_night=Decimal("100.00"),
            max_guests=2,
            is_bookable=False,
        )

        # 1) Lavender: In-house guest checked in 2 days ago, leaves in 2 days (total 4 nights)
        b_current = create_booking(
            guest_name="Current Guest",
            contact_number="256700100001",
            check_in=today - timedelta(days=2),
            check_out=today + timedelta(days=2),
            adults=2,
            room_ids=[lavender.id],
            status=Booking.Status.CONFIRMED,
            reject_past=False,
        )
        # Back-to-back pending booking right when Current Guest leaves: today+2 -> today+5
        b_back_to_back = create_booking(
            guest_name="BackToBack Guest",
            contact_number="256700100002",
            check_in=today + timedelta(days=2),
            check_out=today + timedelta(days=5),
            adults=2,
            room_ids=[lavender.id],
            status=Booking.Status.OPEN,
        )
        # Later booking after a 4-night free gap: today+9 -> today+11
        b_after_gap = create_booking(
            guest_name="Gap Guest",
            contact_number="256700100003",
            check_in=today + timedelta(days=9),
            check_out=today + timedelta(days=11),
            adults=1,
            room_ids=[lavender.id],
            status=Booking.Status.CONFIRMED,
        )
        self.assertTrue(b_current["success"] and b_back_to_back["success"] and b_after_gap["success"])

        # 2) Aloe: Guest checking out TODAY morning + upcoming guest in 3 days
        b_departing = create_booking(
            guest_name="Departing Today Guest",
            contact_number="256700100004",
            check_in=today - timedelta(days=3),
            check_out=today,
            adults=2,
            room_ids=[aloe.id],
            status=Booking.Status.CONFIRMED,
            reject_past=False,
        )
        b_aloe_future = create_booking(
            guest_name="Aloe Future Guest",
            contact_number="256700100005",
            check_in=today + timedelta(days=3),
            check_out=today + timedelta(days=6),
            adults=2,
            room_ids=[aloe.id],
            status=Booking.Status.CONFIRMED,
        )
        self.assertTrue(b_departing["success"] and b_aloe_future["success"])

        # Verify Rooms list endpoint timeline details
        rooms_resp = self.client.get("/api/v1/rooms/")
        self.assertEqual(rooms_resp.status_code, status.HTTP_200_OK)
        by_name = {r["room_name"]: r for r in rooms_resp.data["results"]}

        lav_data = by_name["Lavender"]
        self.assertEqual(lav_data["live_status"], "occupied")
        self.assertTrue(lav_data["is_occupied_today"])
        self.assertFalse(lav_data["is_free_today"])
        # Because today+2..today+5 is booked back-to-back, Lavender is truly free from today+5 until today+9 (4 nights)
        self.assertEqual(lav_data["available_from"], (today + timedelta(days=5)).isoformat())
        self.assertEqual(lav_data["free_until"], (today + timedelta(days=9)).isoformat())
        self.assertEqual(lav_data["free_nights_window"], 4)
        self.assertIsNotNone(lav_data["current_stay"])
        self.assertEqual(lav_data["current_stay"]["guest_name"], "Current Guest")
        self.assertEqual(lav_data["current_stay"]["booked_date"], today.isoformat())
        self.assertIsNotNone(lav_data["current_stay"]["booked_at"])
        self.assertEqual(lav_data["current_stay"]["check_in"], (today - timedelta(days=2)).isoformat())
        self.assertEqual(lav_data["current_stay"]["check_out"], (today + timedelta(days=2)).isoformat())
        self.assertEqual(lav_data["current_stay"]["total_nights"], 4)
        self.assertEqual(lav_data["current_stay"]["nights_stayed"], 2)
        self.assertEqual(lav_data["current_stay"]["stay_day_number"], 3)
        self.assertEqual(lav_data["current_stay"]["nights_remaining"], 2)
        self.assertEqual(lav_data["next_booking"]["guest_name"], "BackToBack Guest")
        self.assertEqual(lav_data["next_booking"]["starts_in_days"], 2)
        self.assertEqual(len(lav_data["upcoming_bookings"]), 3)

        aloe_data = by_name["Aloe"]
        self.assertEqual(aloe_data["live_status"], "available")
        self.assertFalse(aloe_data["is_occupied_today"])
        self.assertTrue(aloe_data["is_free_today"])
        self.assertEqual(aloe_data["available_from"], today.isoformat())
        self.assertEqual(aloe_data["free_until"], (today + timedelta(days=3)).isoformat())
        self.assertEqual(aloe_data["free_nights_window"], 3)
        self.assertEqual(aloe_data["checking_out_today"]["guest_name"], "Departing Today Guest")
        self.assertEqual(aloe_data["next_booking"]["guest_name"], "Aloe Future Guest")

        mint_data = by_name["Mint"]
        self.assertEqual(mint_data["live_status"], "available")
        self.assertTrue(mint_data["is_free_today"])
        self.assertEqual(mint_data["available_from"], today.isoformat())
        self.assertIsNone(mint_data["free_until"])
        self.assertIsNone(mint_data["free_nights_window"])

        ginger_data = by_name[ginger_paused.room_name]
        self.assertEqual(ginger_data["live_status"], "paused")
        self.assertFalse(ginger_data["is_free_today"])
        self.assertIsNone(ginger_data["available_from"])
        self.assertEqual(ginger_data["next_unoccupied_date"], today.isoformat())

        # Verify RoomFilter: live_status & available_on
        avail_only = self.client.get("/api/v1/rooms/?live_status=available")
        self.assertEqual({r["room_name"] for r in avail_only.data["results"]}, {"Aloe", "Mint"})

        free_on_day3 = self.client.get(f"/api/v1/rooms/?available_on={(today + timedelta(days=3)).isoformat()}")
        # On today+3: Lavender occupied (BackToBack), Aloe occupied (Aloe Future), Ginger paused -> only Mint free
        self.assertEqual([r["room_name"] for r in free_on_day3.data["results"]], ["Mint"])

        # Verify dedicated Room Availability Board endpoint with requested date range & cache hit
        board_url = (
            f"/api/v1/rooms/availability/?check_in={(today + timedelta(days=1)).isoformat()}"
            f"&nights=2"
        )
        board_resp = self.client.get(board_url)
        self.assertEqual(board_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(board_resp.data["requested_nights"], 2)
        self.assertEqual(board_resp.data["summary"]["rooms_occupied_today"], 1)
        self.assertEqual(board_resp.data["summary"]["rooms_available_today"], 2)
        self.assertEqual(board_resp.data["summary"]["rooms_checking_out_today"], 1)
        # For [today+1, today+3): Aloe (free until today+3) and Mint are available; Lavender has 2 conflicting bookings
        self.assertEqual(board_resp.data["summary"]["rooms_available_for_requested_dates"], 2)
        board_rooms = {r["room_name"]: r for r in board_resp.data["rooms"]}
        self.assertFalse(board_rooms["Lavender"]["is_available_for_requested_dates"])
        self.assertEqual(board_rooms["Lavender"]["unavailable_reason"], "date_conflict")
        self.assertEqual(len(board_rooms["Lavender"]["conflicting_bookings"]), 2)
        self.assertTrue(board_rooms["Aloe"]["is_available_for_requested_dates"])
        self.assertEqual(board_rooms["Ginger"]["unavailable_reason"], "paused")

        with CaptureQueriesContext(connection) as cached_board_ctx:
            cached_board = self.client.get(board_url)
        self.assertEqual(cached_board.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cached_board_ctx), 0)

        # Invalid availability board query params return 400
        self.assertEqual(
            self.client.get("/api/v1/rooms/availability/?live_status=invalid").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/rooms/availability/?check_in={today.isoformat()}&check_out={today.isoformat()}"
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Verify Home Dashboard endpoint (/api/v1/dashboard/stats/) includes room_availability board
        dash_resp = self.client.get("/api/v1/dashboard/stats/")
        self.assertEqual(dash_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(dash_resp.data["rooms_occupied_today"], 1)
        self.assertEqual(dash_resp.data["rooms_available_today"], 2)
        self.assertEqual(dash_resp.data["checking_out_today_count"], 1)
        self.assertEqual(len(dash_resp.data["room_availability"]), 4)
        dash_lav = next(r for r in dash_resp.data["room_availability"] if r["room_name"] == "Lavender")
        self.assertEqual(dash_lav["available_from"], (today + timedelta(days=5)).isoformat())
        self.assertEqual(dash_lav["current_stay"]["nights_stayed"], 2)

        # Verify zero N+1 queries on GET /api/v1/rooms/ as more rooms and bookings are added
        with CaptureQueriesContext(connection) as q_before:
            r1 = self.client.get("/api/v1/rooms/")
        self.assertEqual(r1.status_code, status.HTTP_200_OK)

        for idx in range(4):
            extra = Room.objects.create(
                room_name=f"SuiteExtra{idx}",
                floor="ground_floor",
                price_per_night=Decimal("95.00"),
                max_guests=2,
            )
            create_booking(
                guest_name=f"Extra Guest {idx}",
                contact_number=f"25670099000{idx}",
                check_in=today + timedelta(days=1 + idx),
                check_out=today + timedelta(days=3 + idx),
                adults=2,
                room_ids=[extra.id],
            )

        with CaptureQueriesContext(connection) as q_after:
            r2 = self.client.get("/api/v1/rooms/")
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data["count"], 8)
        self.assertEqual(len(q_before), len(q_after))
