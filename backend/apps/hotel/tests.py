from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.whatsapp.services.ai_agent import get_ai_instruction


class HotelProfileTests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )
        self.client.force_authenticate(user=self.admin)

    def test_get_and_update_hotel_profile_reflects_in_ai_instruction(self):
        get_resp = self.client.get("/api/v1/hotel/")
        self.assertEqual(get_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(get_resp.data["villa_name"], "Dawa Village")

        payload = {
            "villa_name": "Dawa Village Sanctuary",
            "address": "Plot 12, Komamboga Rd, Kampala",
            "google_location": "https://maps.example.com/dawa",
            "openstreetmap_location": "https://osm.example.com/dawa",
            "opening_hours": "Daily, 8:00 AM-8:00 PM",
            "about": "Luxury smart-home villa retreat in Kampala.",
            "social_links": ["https://instagram.com/dawavillage", "https://linkedin.com/company/dawa"],
        }
        patch_resp = self.client.patch("/api/v1/hotel/", payload, format="json")
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["social_links"], payload["social_links"])

        instruction = get_ai_instruction()
        self.assertIn("Dawa Village Sanctuary", instruction)
        self.assertIn("https://instagram.com/dawavillage", instruction)
        self.assertIn("Daily, 8:00 AM-8:00 PM", instruction)

    def test_reject_empty_social_link(self):
        resp = self.client.patch("/api/v1/hotel/", {"social_links": ["   "]}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
