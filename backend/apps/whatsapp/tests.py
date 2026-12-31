import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.whatsapp import tasks
from apps.whatsapp.models import WhatsAppMessage, WhatsAppUser
from apps.whatsapp.services import carousel, whatsapp_api

INPUT = {
    "name": "Ann",
    "check_in": "2030-01-01",
    "check_out": "2030-01-03",
    "adults": 2,
    "children": 0,
    "room_names": ["Mint"],
}
BOOKED = {
    "success": True,
    "booking_data": {
        "id": "9F2C41AB",
        "guest_name": "Ann",
        "contact_number": "123",
        "check_in": "2030-01-01",
        "check_out": "2030-01-03",
        "adults": 2,
        "children": 0,
        "room_names": ["Mint"],
        "total_price": "201.00",
        "status": "open",
    },
}
PAYLOAD = {
    "entry": [{
        "changes": [{
            "value": {
                "contacts": [{"profile": {"name": "Ann"}}],
                "messages": [{"id": "m1", "from": "123", "type": "text", "text": {"body": "yes"}}],
            }
        }]
    }]
}


class WhatsAppBotAndWebhookTests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )

    @override_settings(VERIFY_TOKEN="secret_verify_token")
    def test_webhook_verification_and_deduplication(self):
        ok = self.client.get(
            "/webhook?hub.mode=subscribe&hub.verify_token=secret_verify_token&hub.challenge=12345"
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.content.decode(), "12345")

        bad = self.client.get("/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=12345")
        self.assertEqual(bad.status_code, 403)

        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            r1 = self.client.post("/webhook", PAYLOAD, format="json")
            r2 = self.client.post("/webhook", PAYLOAD, format="json")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            mock_delay.assert_called_once()

        self.assertTrue(WhatsAppUser.objects.filter(wp_number="123").exists())

    def test_carousel_orders_pictures_and_enforces_limits(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(carousel, "PICTURES_DIR", Path(folder)), \
                override_settings(PUBLIC_BASE_URL="https://example.com/"):
            for name in ("b.webp", "a.JPG", "notes.txt"):
                (Path(folder) / name).touch()
            cards = carousel.villa_pictures_carousel_payload("123")["interactive"]["action"]["cards"]
            links = [c["header"]["image"]["link"] for c in cards]
            self.assertEqual(
                links,
                ["https://example.com/static/villa_pictures/a.JPG", "https://example.com/static/villa_pictures/b.webp"],
            )

    def test_create_booking_tool_saves_result_even_if_send_fails(self):
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="create_booking", input=INPUT)
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[block]))
        )
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "create_booking", return_value=BOOKED) as mock_create, \
                patch.object(tasks, "send_whatsapp_message", side_effect=OSError("offline")), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(PAYLOAD)

        mock_create.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        self.assertEqual(saved, BOOKED)

    def test_dashboard_stats_endpoint(self):
        self.client.force_authenticate(user=self.admin)
        resp = self.client.get("/api/v1/dashboard/stats/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("rooms_total", resp.data)
        self.assertIn("bookings_total", resp.data)
        self.assertIn("total_revenue", resp.data)
        self.assertIn("recent_bookings", resp.data)

    def test_whatsapp_inbox_config_history_autobot_and_send_errors(self):
        self.client.force_authenticate(user=self.admin)

        # Safe config endpoint never exposes tokens
        cfg = self.client.get("/api/v1/whatsapp/config/")
        self.assertEqual(cfg.status_code, status.HTTP_200_OK)
        self.assertEqual(cfg.data["business_number"], "+256 200 904000")
        self.assertNotIn("ACCESS_TOKEN", cfg.data)
        self.assertNotIn("ANTHROPIC_API_KEY", cfg.data)

        # Seed contact + messages
        from apps.whatsapp.services.repository import store_message, store_user

        store_user("Alice Guest", "256700123456")
        store_message("256700123456", "user", "Hello, do you have rooms?")

        contacts = self.client.get("/api/v1/whatsapp/contacts/")
        self.assertEqual(contacts.status_code, status.HTTP_200_OK)
        item = contacts.data["results"][0]
        self.assertEqual(item["last_message_preview"], "Hello, do you have rooms?")
        self.assertEqual(item["messages_count"], 1)
        self.assertEqual(item["unread_message_count"], 1)

        # GET messages marks unread as 0
        msgs = self.client.get("/api/v1/whatsapp/contacts/256700123456/messages/")
        self.assertEqual(msgs.status_code, status.HTTP_200_OK)
        self.assertEqual(len(msgs.data), 1)
        self.assertEqual(WhatsAppUser.objects.get(wp_number="256700123456").unread_message_count, 0)

        # Auto-bot toggle and 404 on unknown contact
        off = self.client.post("/api/v1/whatsapp/contacts/256700123456/auto-bot/", {"action": "off"}, format="json")
        self.assertEqual(off.status_code, status.HTTP_200_OK)
        self.assertFalse(off.data["auto_bot_reply"])
        self.assertEqual(
            self.client.get("/api/v1/whatsapp/contacts/000000/auto-bot/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Empty message rejected
        empty_send = self.client.post(
            "/api/v1/whatsapp/send/",
            {"wp_number": "256700123456", "message_type": "text", "message": ""},
            format="json",
        )
        self.assertEqual(empty_send.status_code, status.HTTP_400_BAD_REQUEST)

        # Failed Meta API call returns error and does not save fake admin message
        with patch(
            "apps.whatsapp.views.send_whatsapp_message",
            return_value={"success": False, "status_code": 502, "response": "Upstream error"},
        ):
            failed_send = self.client.post(
                "/api/v1/whatsapp/send/",
                {"wp_number": "256700123456", "message_type": "text", "message": "Hi"},
                format="json",
            )
            self.assertEqual(failed_send.status_code, 502)
            self.assertEqual(
                WhatsAppUser.objects.get(wp_number="256700123456").messages.count(),
                1,
            )

        # Clear history deletes messages & keeps unread at 0
        clr = self.client.delete("/api/v1/whatsapp/contacts/256700123456/messages/")
        self.assertEqual(clr.status_code, status.HTTP_200_OK)
        self.assertEqual(WhatsAppUser.objects.get(wp_number="256700123456").messages.count(), 0)

    def test_room_images_and_available_rooms_send_photos(self):
        from decimal import Decimal
        from apps.rooms.models import Room
        from apps.whatsapp.services.ai_agent import get_ai_instruction, get_ds_function_tools

        room1 = Room.objects.create(
            room_name="Aloe",
            floor="ground_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
            description="Garden suite.",
            images=["/media/room_images/aloe1.webp"],
        )
        room2 = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("150.00"),
            max_guests=2,
            description="Bright first-floor suite.",
            images=["/media/room_images/mint1.webp", "/media/room_images/mint2.webp"],
        )

        # Tool & prompt expose show_room_images
        tool_names = [t["name"] for t in get_ds_function_tools()]
        self.assertIn("show_room_images", tool_names)
        self.assertIn("show_room_images", get_ai_instruction())

        with override_settings(PUBLIC_BASE_URL="https://example.com"):
            # Single image -> image message payload
            p1 = carousel.room_images_payloads("123", room1)
            self.assertEqual(len(p1), 1)
            self.assertEqual(p1[0]["type"], "image")
            self.assertEqual(p1[0]["image"]["link"], "https://example.com/media/room_images/aloe1.webp")
            self.assertIn("*Aloe*", p1[0]["image"]["caption"])

            # Multiple images -> carousel payload
            p2 = carousel.room_images_payloads("123", room2)
            self.assertEqual(len(p2), 1)
            self.assertEqual(p2[0]["type"], "interactive")
            self.assertEqual(p2[0]["interactive"]["type"], "carousel")
            self.assertEqual(len(p2[0]["interactive"]["action"]["cards"]), 2)

            # Available rooms carousel payload
            avail_payload = carousel.available_rooms_image_payload(
                "123",
                [
                    {"room_name": "Aloe", "floor": "ground_floor", "images": room1.images, "max_guests": 2, "price_per_night": "120.00"},
                    {"room_name": "Mint", "floor": "first_floor", "images": room2.images, "max_guests": 2, "price_per_night": "150.00"},
                ],
                "2030-01-01",
                "2030-01-03",
            )
            self.assertEqual(avail_payload["type"], "interactive")
            self.assertEqual(len(avail_payload["interactive"]["action"]["cards"]), 2)

        # Test show_room_images execution inside process_webhook
        store = {}
        block = SimpleNamespace(type="tool_use", id="t2", name="show_room_images", input={"room_name": "Mint"})
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[block]))
        )
        sent = []
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "send_whatsapp_message", side_effect=lambda p, h, u: sent.append(p) or {"success": True}), \
                patch.object(tasks.process_ai_message, "delay"), \
                override_settings(PUBLIC_BASE_URL="https://example.com"):
            tasks.process_webhook.run(PAYLOAD)

        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["type"], "interactive")
        self.assertEqual(sent[0]["interactive"]["type"], "carousel")

    def test_dashboard_reports_and_csv_export(self):
        from datetime import date, timedelta
        from decimal import Decimal
        from apps.bookings.services import create_booking
        from apps.rooms.models import Room

        self.client.force_authenticate(user=self.admin)
        room = Room.objects.create(room_name="Sage", floor="ground_floor", price_per_night=Decimal("100.00"), max_guests=2)
        ci = date.today() + timedelta(days=2)
        co = date.today() + timedelta(days=5)
        res = create_booking(
            guest_name="Report Guest",
            contact_number="256700555666",
            check_in=ci,
            check_out=co,
            adults=2,
            room_ids=[room.id],
            source="manual",
            status="confirmed",
        )
        self.assertTrue(res["success"])

        report = self.client.get("/api/v1/dashboard/reports/?days=30")
        self.assertEqual(report.status_code, status.HTTP_200_OK)
        self.assertEqual(report.data["bookings_total"], 1)
        self.assertEqual(report.data["bookings_confirmed"], 1)
        self.assertEqual(str(report.data["total_revenue"]), "300.00")
        self.assertEqual(report.data["room_performance"][0]["room_name"], "Sage")

        csv_resp = self.client.get("/api/v1/dashboard/reports/export/?days=30")
        self.assertEqual(csv_resp.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_resp["Content-Type"])
        body = csv_resp.content.decode("utf-8")
        self.assertIn("Report Guest", body)
        self.assertIn("300.00", body)

    def test_send_template_message_normalization_validation_and_compat_route(self):
        cache.clear()
        self.client.force_authenticate(user=self.admin)

        # Invalid phone number returns clean 400 (no UnboundLocalError)
        bad_num = self.client.post(
            "/send_template_message",
            {
                "wp_number": "00-invalid",
                "template_name": "hello_world",
                "template_language": "en_US",
            },
            format="json",
        )
        self.assertEqual(bad_num.status_code, status.HTTP_400_BAD_REQUEST)

        sent_payloads = []
        with patch(
            "apps.whatsapp.views.send_whatsapp_message",
            side_effect=lambda p, h, u: sent_payloads.append(p) or {"success": True, "messages": [{"id": "wamid.1"}]},
        ):
            # 0-parameter template via /send_template_message compatibility route
            ok_zero = self.client.post(
                "/send_template_message",
                {
                    "wp_number": "+256 (700) 888-999",
                    "template_name": "hello_world",
                    "template_language": "en_US",
                    "template_parameters": [],
                },
                format="json",
            )
            self.assertEqual(ok_zero.status_code, status.HTTP_200_OK)
            self.assertEqual(ok_zero.data["wp_number"], "256700888999")
            self.assertNotIn("components", sent_payloads[0]["template"])

            # Parameterized template via /api/v1/whatsapp/send-template-message/
            ok_params = self.client.post(
                "/api/v1/whatsapp/send-template-message/",
                {
                    "wp_number": "+256 700 888 999",
                    "template_name": "intro_mark",
                    "template_language": "en",
                    "template_parameters": ["Timothy"],
                },
                format="json",
            )
            self.assertEqual(ok_params.status_code, status.HTTP_200_OK)
            self.assertEqual(
                sent_payloads[1]["template"]["components"][0]["parameters"],
                [{"type": "text", "text": "Timothy"}],
            )

        # Auto-created contact and stored both outbound template messages
        contact = WhatsAppUser.objects.get(wp_number="256700888999")
        self.assertFalse(contact.auto_bot_reply)
        self.assertEqual(contact.messages.count(), 2)

    def test_incoming_messages_unread_counts_mark_read_and_full_reset(self):
        cache.clear()
        self.client.force_authenticate(user=self.admin)

        # Multi-message webhook batch processes ALL inbound messages
        batched_payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "contacts": [{"wa_id": "256701112233", "profile": {"name": "Grace"}}],
                                "messages": [
                                    {"id": "wamid.b1", "from": "256701112233", "type": "text", "text": {"body": "Hi there"}},
                                    {"id": "wamid.b2", "from": "256701112233", "type": "text", "text": {"body": "Need 2 rooms"}},
                                ],
                            }
                        }
                    ]
                }
            ]
        }
        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            wh_resp = self.client.post("/webhook", batched_payload, format="json")
            self.assertEqual(wh_resp.status_code, 200)
            self.assertEqual(mock_delay.call_count, 2)

        # Second contact with 1 unread message
        from apps.whatsapp.services.repository import store_message, store_user

        store_user("David", "256709998877")
        store_message("256709998877", "user", "Is Mint free?")

        # /total_unread_messages and /api/v1/whatsapp/total-unread-messages/ return 3 unread across 2 contacts
        for path in ("/total_unread_messages", "/api/v1/whatsapp/total-unread-messages/"):
            unread = self.client.get(path)
            self.assertEqual(unread.status_code, status.HTTP_200_OK)
            self.assertEqual(unread.data["total_unread_messages"], 3)
            self.assertEqual(unread.data["contacts_with_unread"], 2)

        # Incoming messages feed uses select_related('user') (constant query count, no N+1)
        with CaptureQueriesContext(connection) as feed_queries:
            incoming = self.client.get("/api/v1/whatsapp/incoming-messages/?unread_only=true")
        self.assertEqual(incoming.status_code, status.HTTP_200_OK)
        self.assertEqual(incoming.data["count"], 3)
        self.assertLessEqual(len(feed_queries), 3)

        # Silent polling with ?mark_read=false preserves unread count
        peek = self.client.get("/api/v1/whatsapp/contacts/256701112233/messages/?mark_read=false")
        self.assertEqual(peek.status_code, status.HTTP_200_OK)
        self.assertEqual(len(peek.data), 2)
        self.assertEqual(WhatsAppUser.objects.get(wp_number="256701112233").unread_message_count, 2)

        # Explicit mark-read resets that contact's unread counter and invalidates cache
        mr = self.client.post("/api/v1/whatsapp/contacts/256701112233/mark-read/")
        self.assertEqual(mr.status_code, status.HTTP_200_OK)
        self.assertEqual(mr.data["unread_message_count"], 0)
        self.assertEqual(self.client.get("/total_unread_messages").data["total_unread_messages"], 1)

        # Full conversation reset clears messages, clears Redis AI context, resets unread=0, and re-enables auto_bot
        WhatsAppUser.objects.filter(wp_number="256709998877").update(auto_bot_reply=False)
        with patch("apps.whatsapp.services.repository.clear_redis_conversation", return_value=True) as mock_redis_clr:
            rst = self.client.post(
                "/api/v1/whatsapp/contacts/256709998877/reset/",
                {"clear_messages": True, "reset_auto_bot": True},
                format="json",
            )
            self.assertEqual(rst.status_code, status.HTTP_200_OK)
            mock_redis_clr.assert_called_once_with("256709998877")
            self.assertEqual(rst.data["unread_message_count"], 0)
            self.assertTrue(rst.data["auto_bot_reply"])
            self.assertEqual(rst.data["messages_deleted"], 1)
            self.assertEqual(self.client.get("/total_unread_messages").data["total_unread_messages"], 0)
            self.assertEqual(WhatsAppMessage.objects.filter(user__wp_number="256709998877").count(), 0)

    @override_settings(
        BOOKING_NOTIFY_NUMBER="+256 700 999 000",
        BOOKING_NOTIFY_TEMPLATE_NAME="dawa_booking_notification",
    )
    def test_whatsapp_booking_notification_and_nights_resolution(self):
        store = {}
        nights_input = {
            "name": "Ann",
            "check_in": "2030-01-01",
            "nights": 2,
            "adults": 2,
            "children": 0,
            "room_names": ["Mint"],
        }
        block = SimpleNamespace(type="tool_use", id="t1", name="create_booking", input=nights_input)
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[block]))
        )
        notify_payloads = []
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "create_booking", return_value=BOOKED) as mock_create, \
                patch.object(tasks, "send_whatsapp_message", return_value={"success": True}), \
                patch.object(
                    whatsapp_api,
                    "send_whatsapp_message",
                    side_effect=lambda p, h=None, u=None: notify_payloads.append(p) or {"success": True},
                ), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(PAYLOAD)

        # nights=2 resolved check_out="2030-01-03"
        self.assertEqual(mock_create.call_args.kwargs["check_out"], "2030-01-03")
        self.assertEqual(len(notify_payloads), 1)
        self.assertEqual(notify_payloads[0]["to"], "256700999000")
        self.assertEqual(notify_payloads[0]["template"]["name"], "dawa_booking_notification")
        self.assertEqual(
            [p["text"] for p in notify_payloads[0]["template"]["components"][0]["parameters"]],
            ["Ann", "123", "2030-01-01", "2030-01-03", "2", "0", "Mint"],
        )

    def test_redoc_swagger_and_openapi_schema_endpoints(self):
        redoc = self.client.get("/api/redoc/")
        swagger = self.client.get("/api/docs/")
        schema = self.client.get("/api/schema/")
        self.assertEqual(redoc.status_code, status.HTTP_200_OK)
        self.assertIn("redoc", redoc.content.decode("utf-8").lower())
        self.assertEqual(swagger.status_code, status.HTTP_200_OK)
        self.assertEqual(schema.status_code, status.HTTP_200_OK)
        body = schema.content.decode("utf-8")
        for expected_path in (
            "/api/v1/bookings/calendar/",
            "/api/v1/bookings/active-stays/",
            "/api/v1/bookings/notifications/",
            "/api/v1/whatsapp/incoming-messages/",
            "/api/v1/whatsapp/total-unread-messages/",
            "/send_template_message",
            "/total_unread_messages",
        ):
            self.assertIn(expected_path, body)

    def test_ai_special_instructions_point_10_and_whatsapp_message_polishing(self):
        from apps.whatsapp.services.ai_agent import get_ai_instruction, polish_whatsapp_text

        instruction = get_ai_instruction()
        self.assertIn("## Special instructions", instruction)
        for num in range(1, 11):
            self.assertIn(f"\n{num}. ", instruction)
        self.assertIn(
            "10. Make responses short, no need to tell detailed reply. Short answer is beautiful.",
            instruction,
        )

        # Markdown **bold** & # headings convert to WhatsApp *single-star* bold and cap <= 1550 chars
        raw_reply = "### Welcome to Dawa Village\n\n\n\nWe have **Lavender** and **Mint** open tonight."
        polished = polish_whatsapp_text(raw_reply)
        self.assertNotIn("**", polished)
        self.assertNotIn("###", polished)
        self.assertNotIn("\n\n\n", polished)
        self.assertIn("*Welcome to Dawa Village*", polished)
        self.assertIn("*Lavender*", polished)

        oversized = ("Sentence one about Dawa Village rooms. " * 60).strip()
        capped = polish_whatsapp_text(oversized)
        self.assertLessEqual(len(capped), 1550)

        # process_webhook polishes free-form LLM text replies before sending to WhatsApp
        store = {}
        text_block = SimpleNamespace(type="text", text="### Hello\n\nBook **Mint** today!")
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[text_block]))
        )
        sent_bodies = []
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(
                    tasks,
                    "send_whatsapp_message",
                    side_effect=lambda p, h, u: sent_bodies.append(p["text"]["body"]) or {"success": True},
                ), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(PAYLOAD)

        self.assertEqual(sent_bodies, ["*Hello*\n\nBook *Mint* today!"])

        # Deterministic booking & availability messages stay short and free of ** markdown
        for formatted in (
            whatsapp_api.get_booking_message(BOOKED),
            whatsapp_api.get_booking_info_message(BOOKED),
            whatsapp_api.get_update_message(BOOKED),
            whatsapp_api.get_cancellation_message(BOOKED),
            whatsapp_api.get_available_rooms_message(
                {
                    "success": True,
                    "check_in": "2030-01-01",
                    "check_out": "2030-01-03",
                    "rooms": [
                        {
                            "room_name": "Mint",
                            "floor": "first_floor",
                            "max_guests": 2,
                            "price_per_night": "150.00",
                        }
                    ],
                }
            ),
        ):
            self.assertNotIn("**", formatted)
            self.assertLessEqual(len(formatted), 1550)

    def test_auto_reply_reactivates_only_after_3600s_since_last_admin_message(self):
        from datetime import timedelta
        from django.utils import timezone

        def make_payload(msg_id: str, sender: str, text: str) -> dict:
            return {
                "entry": [{
                    "changes": [{
                        "value": {
                            "contacts": [{"wa_id": sender, "profile": {"name": "Guest"}}],
                            "messages": [{"id": msg_id, "from": sender, "type": "text", "text": {"body": text}}],
                        }
                    }]
                }]
            }

        # 1. Auto-bot OFF with NO admin message -> stays OFF
        u_no_admin = WhatsAppUser.objects.create(wp_number="256700001001", auto_bot_reply=False)
        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            resp = self.client.post("/webhook", make_payload("m_no_admin", u_no_admin.wp_number, "hello"), format="json")
            self.assertEqual(resp.status_code, 200)
            mock_delay.assert_not_called()
        u_no_admin.refresh_from_db()
        self.assertFalse(u_no_admin.auto_bot_reply)

        # 2. Auto-bot OFF with last admin message 3500s ago (< 3600s) -> stays OFF
        u_recent = WhatsAppUser.objects.create(wp_number="256700001002", auto_bot_reply=False)
        admin_recent = WhatsAppMessage.objects.create(user=u_recent, role="admin", content="I'll check for you")
        WhatsAppMessage.objects.filter(pk=admin_recent.pk).update(created_at=timezone.now() - timedelta(seconds=3500))
        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            resp = self.client.post("/webhook", make_payload("m_recent", u_recent.wp_number, "any update?"), format="json")
            self.assertEqual(resp.status_code, 200)
            mock_delay.assert_not_called()
        u_recent.refresh_from_db()
        self.assertFalse(u_recent.auto_bot_reply)

        # 3. Auto-bot OFF with last admin message 3605s ago (>= 3600s) -> turns ON and replies
        u_expired = WhatsAppUser.objects.create(wp_number="256700001003", auto_bot_reply=False)
        admin_old = WhatsAppMessage.objects.create(user=u_expired, role="admin", content="Earlier reply")
        WhatsAppMessage.objects.filter(pk=admin_old.pk).update(created_at=timezone.now() - timedelta(seconds=3605))
        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            resp = self.client.post("/webhook", make_payload("m_expired", u_expired.wp_number, "hi again"), format="json")
            self.assertEqual(resp.status_code, 200)
            mock_delay.assert_called_once()
        u_expired.refresh_from_db()
        self.assertTrue(u_expired.auto_bot_reply)

        # 4. Auto-bot OFF with one old admin message (>3600s) and one recent admin message (<3600s) -> stays OFF
        admin_newer = WhatsAppMessage.objects.create(user=u_expired, role="admin", content="Back again")
        WhatsAppUser.objects.filter(pk=u_expired.pk).update(auto_bot_reply=False)
        WhatsAppMessage.objects.filter(pk=admin_newer.pk).update(created_at=timezone.now() - timedelta(seconds=120))
        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            resp = self.client.post("/webhook", make_payload("m_mixed", u_expired.wp_number, "hello?"), format="json")
            self.assertEqual(resp.status_code, 200)
            mock_delay.assert_not_called()
        u_expired.refresh_from_db()
        self.assertFalse(u_expired.auto_bot_reply)

    @override_settings(
        BOOKING_NOTIFY_NUMBER="+8801301807991, +12568881990, +8801301807991, invalid-num",
        BOOKING_NOTIFY_TEMPLATE_NAME="dawa_booking_notification",
        ADMIN_CONNECT_NOTIFY_NUMBER="",
        ADMIN_CONNECT_NOTIFY_TEMPLATE_NAME="dawa_admin_connect_notification",
    )
    def test_multi_admin_booking_and_admin_connect_notifications(self):
        # 1. parse_whatsapp_numbers deduplicates and skips invalid entries
        self.assertEqual(
            whatsapp_api.parse_whatsapp_numbers("+8801301807991, +12568881990, +8801301807991, invalid"),
            ["8801301807991", "12568881990"],
        )

        # 2. create_booking notifies BOTH admins even if the first raises an exception
        store = {}
        booking_block = SimpleNamespace(
            type="tool_use",
            id="t_book",
            name="create_booking",
            input={
                "name": "Ann",
                "check_in": "2030-01-01",
                "nights": 2,
                "adults": 2,
                "children": 0,
                "room_names": ["Mint"],
            },
        )
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[booking_block]))
        )
        booking_sent = []

        def fake_booking_send(p, h=None, u=None):
            booking_sent.append(p)
            if p["to"] == "8801301807991":
                raise RuntimeError("transient error")
            return {"success": True}

        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "create_booking", return_value=BOOKED), \
                patch.object(tasks, "send_whatsapp_message", return_value={"success": True}), \
                patch.object(whatsapp_api, "send_whatsapp_message", side_effect=fake_booking_send), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(PAYLOAD)

        self.assertEqual([p["to"] for p in booking_sent], ["8801301807991", "12568881990"])
        self.assertEqual(booking_sent[1]["template"]["name"], "dawa_booking_notification")
        self.assertEqual(booking_sent[1]["template"]["language"]["code"], "en")

        # 3. transfer_to_human sends dawa_admin_connect_notification to BOTH admins with named params
        WhatsAppUser.objects.update_or_create(
            wp_number="123",
            defaults={"wp_name": "Stored Guest", "auto_bot_reply": True},
        )
        transfer_block = SimpleNamespace(type="tool_use", id="t_xfer", name="transfer_to_human", input={})
        fake_xfer_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[transfer_block]))
        )
        connect_sent = []
        payload_no_profile = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{"from": "123", "type": "text", "text": {"body": "Talk to admin"}}],
                    }
                }]
            }]
        }
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_xfer_client), \
                patch.object(tasks, "send_whatsapp_message", return_value={"success": True}), \
                patch.object(
                    whatsapp_api,
                    "send_whatsapp_message",
                    side_effect=lambda p, h=None, u=None: connect_sent.append(p) or {"success": True},
                ), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(payload_no_profile)

        self.assertEqual([p["to"] for p in connect_sent], ["8801301807991", "12568881990"])
        for p in connect_sent:
            self.assertEqual(p["template"]["name"], "dawa_admin_connect_notification")
            self.assertEqual(p["template"]["language"]["code"], "en")
            self.assertEqual(
                p["template"]["components"][0]["parameters"],
                [
                    {"type": "text", "parameter_name": "profile_name", "text": "Stored Guest"},
                    {"type": "text", "parameter_name": "whatsapp_number", "text": "123"},
                ],
            )
        self.assertFalse(WhatsAppUser.objects.get(wp_number="123").auto_bot_reply)

        # 4. Parameter-format error (#132012) retries once with positional params; #132001 does NOT retry
        fallback_calls = []

        def fake_mismatch(p, h=None, u=None):
            fallback_calls.append(p)
            if len(fallback_calls) == 1:
                return {"success": False, "status_code": 400, "response": '{"error":{"code":132012,"message":"Parameter format does not match"}}'}
            return {"success": True}

        with patch.object(whatsapp_api, "send_whatsapp_message", side_effect=fake_mismatch):
            res = whatsapp_api.send_dawa_admin_connect_notification("8801301807991", "Roni", "8801771551708")
        self.assertTrue(res["success"])
        self.assertEqual(len(fallback_calls), 2)
        self.assertNotIn("parameter_name", fallback_calls[1]["template"]["components"][0]["parameters"][0])
        self.assertEqual(
            [p["text"] for p in fallback_calls[1]["template"]["components"][0]["parameters"]],
            ["Roni", "8801771551708"],
        )

        not_found_calls = []
        with patch.object(
            whatsapp_api,
            "send_whatsapp_message",
            side_effect=lambda p, h=None, u=None: not_found_calls.append(p) or {"success": False, "status_code": 404, "response": '{"error":{"code":132001}}'},
        ):
            res_nf = whatsapp_api.send_dawa_admin_connect_notification("8801301807991", "Roni", "8801771551708")
        self.assertFalse(res_nf["success"])
        self.assertEqual(len(not_found_calls), 1)
