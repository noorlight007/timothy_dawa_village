"""No services needed: python -m unittest test_tasks"""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import tasks
import utils

INPUT = {"name": "Ann", "check_in": "2030-01-01", "check_out": "2030-01-03", "adults": 2, "children": 0, "room_names": ["Mint"]}
BOOKED = {"success": True, "booking_data": {
    "id": "9F2C41AB", "guest_name": "Ann", "contact_number": "123", "check_in": "2030-01-01", "check_out": "2030-01-03",
    "adults": 2, "children": 0, "room_names": ["Mint"], "total_price": "201.00"}}
PAYLOAD = {"entry": [{"changes": [{"value": {
    "contacts": [{"profile": {"name": "Ann"}}],
    "messages": [{"id": "m1", "from": "123", "type": "text", "text": {"body": "yes"}}]}}]}]}


class CreateBookingToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **create):
        """Run the webhook; return create_booking's arguments, the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="create_booking", input=INPUT)
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "store_user", return_value=SimpleNamespace(id=7)), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "create_booking", **create) as create_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks, "BOOKING_NOTIFY_NUMBER", "999"), \
                patch.object(utils, "send_whatsapp_message", side_effect=send_error) as self.notify, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return create_booking.call_args.kwargs, send.call_args.args[0]["text"]["body"], saved

    def test_booked(self):
        kwargs, text, saved = self.run_tool(return_value=BOOKED)
        self.assertEqual((kwargs["booked_by_user_id"], kwargs["guest_name"], kwargs["contact_number"]), (7, "Ann", "123"))
        self.assertIn("9F2C41AB", text)
        self.assertEqual(saved, BOOKED)
        self.notify.assert_called_once()
        payload = self.notify.call_args.args[0]
        self.assertEqual((payload["to"], payload["template"]["name"]), ("999", "dawa_new_room_booking"))
        self.assertEqual([p["text"] for p in payload["template"]["components"][0]["parameters"]],
                         ["Ann", "123", "2030-01-01", "2030-01-03", "2", "0", "Mint"])

    def test_rejected(self):
        _, text, saved = self.run_tool(return_value={"success": False, "reason": "Already booked: Mint."})
        self.assertIn("Already booked: Mint.", text)
        self.assertFalse(saved["success"])
        self.notify.assert_not_called()

    def test_crash_still_replies(self):
        _, text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("could not complete", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        self.assertEqual(self.run_tool(return_value=BOOKED, send_error=OSError("offline"))[2], BOOKED)


class CancelBookingToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **cancel):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="cancel_booking", input={"booking_id": "9F2C41AB"})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "cancel_booking", **cancel) as cancel_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        cancel_booking.assert_called_once_with("9F2C41AB")
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_cancelled(self):
        text, saved = self.run_tool(return_value=BOOKED["booking_data"])
        self.assertIn("has been cancelled", text)
        self.assertIn("9F2C41AB", text)
        self.assertEqual(saved, BOOKED)

    def test_not_found(self):
        text, saved = self.run_tool(return_value=None)
        self.assertIn("could not find", text)
        self.assertFalse(saved["success"])

    def test_crash_still_replies(self):
        text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("could not cancel", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        self.assertEqual(self.run_tool(return_value=BOOKED["booking_data"], send_error=OSError("offline"))[1], BOOKED)


class ShowBookingInfoToolTest(unittest.TestCase):
    BOOKING = {**BOOKED["booking_data"], "status": "confirmed", "special_requests": "", "dining_preferences": "Vegan", "allergies": ""}

    def run_tool(self, send_error=None, **get):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="show_booking_info", input={"booking_id": "9F2C41AB"})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "get_booking", **get) as get_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        get_booking.assert_called_once_with("9F2C41AB")
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_shown(self):
        text, saved = self.run_tool(return_value=self.BOOKING)
        for expected in ("9F2C41AB", "Confirmed", "Mint", "*Dining preferences:* Vegan", "201.00", "change anything"):
            self.assertIn(expected, text)
        self.assertNotIn("Allergies", text)
        self.assertEqual(saved, {"success": True, "booking_data": self.BOOKING})

    def test_cancelled_booking(self):
        text, _ = self.run_tool(return_value={**self.BOOKING, "status": "cancelled"})
        self.assertIn("*Status:* Cancelled", text)
        self.assertNotIn("change anything", text)

    def test_not_found(self):
        text, saved = self.run_tool(return_value=None)
        self.assertIn("could not find", text)
        self.assertFalse(saved["success"])

    def test_crash_still_replies(self):
        text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("could not get your booking", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        _, saved = self.run_tool(return_value=self.BOOKING, send_error=OSError("offline"))
        self.assertTrue(saved["success"])


class UpdateBookingToolTest(unittest.TestCase):
    BOOKING = ShowBookingInfoToolTest.BOOKING

    def run_tool(self, send_error=None, **update):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="update_booking",
                                input={"booking_id": "9F2C41AB", "adults": 2, "allergies": "", "check_in": None})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "update_booking", **update) as update_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        update_booking.assert_called_once_with("9F2C41AB", adults=2, allergies="")  # "" clears a field, null is skipped
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_updated(self):
        text, saved = self.run_tool(return_value=self.BOOKING)
        self.assertIn("has been updated", text)
        self.assertIn("9F2C41AB", text)
        self.assertEqual(saved, {"success": True, "booking_data": self.BOOKING})

    def test_rejected(self):
        for update, expected in (
            ({"return_value": None}, "Booking not found."),
            ({"return_value": {"success": False, "reason": "A cancelled booking cannot be updated."}}, "A cancelled booking"),
            ({"side_effect": ValueError("check_out must be after check_in.")}, "The check-out date must be after the check-in date."),
        ):
            with self.subTest(expected):
                text, saved = self.run_tool(**update)
                self.assertIn("could not update", text)
                self.assertIn(expected, text)
                self.assertFalse(saved["success"])

    def test_crash_still_replies(self):
        text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("Something went wrong", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        _, saved = self.run_tool(return_value=self.BOOKING, send_error=OSError("offline"))
        self.assertTrue(saved["success"])


class ShowAvailableRoomsToolTest(unittest.TestCase):
    MINT = {"id": 1, "room_name": "Mint", "floor": "first_floor", "description": "", "max_guests": 2, "price_per_night": "100.50"}
    ALOE = {"id": 2, "room_name": "Aloe", "floor": "ground_floor", "description": "", "max_guests": None, "price_per_night": None}

    def run_tool(self, send_error=None, **rooms):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="show_available_rooms",
                                input={"check_in": "2030-01-01", "check_out": "2030-01-03"})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "get_available_rooms", **rooms) as get_available_rooms, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        get_available_rooms.assert_called_once_with("2030-01-01", "2030-01-03")
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_tool_asks_for_dates(self):
        tool = next(t for t in tasks.get_ds_function_tools() if t["name"] == "show_available_rooms")
        self.assertEqual(tool["input_schema"]["required"], ["check_in", "check_out"])

    def test_shown(self):
        text, saved = self.run_tool(return_value=[self.MINT, self.ALOE])
        for expected in ("*Mint* (first floor)", "Price per night: 100.50", "Sleeps up to 2", "*Aloe* (ground floor)"):
            self.assertIn(expected, text)
        self.assertNotIn("None", text)
        self.assertEqual(saved["rooms"], [self.MINT, self.ALOE])

    def test_fully_booked(self):
        text, saved = self.run_tool(return_value=[])
        self.assertIn("no rooms are available from 2030-01-01 to 2030-01-03", text)
        self.assertTrue(saved["success"])

    def test_bad_dates(self):
        text, saved = self.run_tool(side_effect=ValueError("check_in cannot be in the past."))
        self.assertIn("The check-in date cannot be in the past.", text)
        self.assertFalse(saved["success"])

    def test_past_dates_rejected(self):
        with self.assertRaisesRegex(ValueError, "in the past"):  # raised before any database access
            tasks.get_available_rooms("2020-01-01", "2020-01-03")

    def test_crash_still_replies(self):
        text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("something went wrong", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        _, saved = self.run_tool(return_value=[self.MINT], send_error=OSError("offline"))
        self.assertTrue(saved["success"])


class TransferToHumanToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **turn_off):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="transfer_to_human", input={})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "turn_off_auto_bot", **turn_off) as turn_off_auto_bot, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        turn_off_auto_bot.assert_called_once_with("123")
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_transferred(self):
        text, saved = self.run_tool(return_value=SimpleNamespace(id=7))
        self.assertIn("transferring you to our team", text)
        self.assertEqual(saved, {"success": True})

    def test_not_transferred(self):
        for turn_off in ({"return_value": None}, {"side_effect": RuntimeError("db down")}):
            with self.subTest(turn_off):
                text, saved = self.run_tool(**turn_off)
                self.assertIn("could not transfer", text)
                self.assertNotIn("db down", text)
                self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        _, saved = self.run_tool(return_value=SimpleNamespace(id=7), send_error=OSError("offline"))
        self.assertTrue(saved["success"])


class ShowGalleryToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **carousel):
        """Run the webhook; return the WhatsApp payload and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="show_gallery", input={})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "villa_pictures_carousel_payload", **carousel) as payload, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        payload.assert_called_once_with("123")
        send.assert_called_once()
        return send.call_args.args[0], json.loads(store["123"]["messages"][-1]["content"][0]["content"])

    def test_shown(self):
        self.assertEqual(self.run_tool(return_value={"type": "interactive"}), ({"type": "interactive"}, {"success": True}))

    def test_no_pictures_still_replies(self):
        payload, saved = self.run_tool(side_effect=ValueError("Carousel requires at least 2 pictures."))
        self.assertIn("could not show the pictures", payload["text"]["body"])
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        self.assertTrue(self.run_tool(return_value={}, send_error=OSError("offline"))[1]["success"])


if __name__ == "__main__":
    unittest.main()
