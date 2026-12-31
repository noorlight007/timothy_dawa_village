from django.core.exceptions import ValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser


class AccountsAuthAndRBACTests(APITestCase):
    def setUp(self):
        self.owner = AdminUser.objects.create_owner(
            email="owner@dawavillage.com",
            password="OwnerPassword123!",
            name="Village Owner",
        )
        self.admin1 = AdminUser.objects.create_user(
            email="admin1@dawavillage.com",
            password="AdminPassword123!",
            name="Admin One",
            role=AdminUser.Role.ADMIN,
        )
        self.admin2 = AdminUser.objects.create_user(
            email="admin2@dawavillage.com",
            password="AdminPassword123!",
            name="Admin Two",
            role=AdminUser.Role.ADMIN,
        )

    def _login(self, email: str, password: str):
        resp = self.client.post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        return resp.data

    def test_only_one_owner_allowed_by_db_constraint(self):
        with self.assertRaises(ValidationError):
            AdminUser.objects.create_owner(
                email="owner2@dawavillage.com",
                password="OwnerPassword123!",
                name="Second Owner",
            )
        with self.assertRaises(IntegrityError):
            AdminUser.objects.create(
                email="owner3@dawavillage.com",
                name="Third Owner",
                role=AdminUser.Role.OWNER,
            )

    def test_login_refresh_and_logout_blacklist(self):
        tokens = self._login("OWNER@dawavillage.com", "OwnerPassword123!")
        self.assertEqual(tokens["user"]["role"], "owner")

        refresh_resp = self.client.post(
            "/api/v1/auth/refresh/",
            {"refresh": tokens["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        new_refresh = refresh_resp.data["refresh"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh_resp.data['access']}")
        logout_resp = self.client.post("/api/v1/auth/logout/", {"refresh": new_refresh}, format="json")
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        # Blacklisted token cannot be refreshed again
        reused = self.client.post("/api/v1/auth/refresh/", {"refresh": new_refresh}, format="json")
        self.assertEqual(reused.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_can_delete_admin_but_not_owner_and_cannot_edit_admin(self):
        tokens = self._login("owner@dawavillage.com", "OwnerPassword123!")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        # Owner cannot edit another admin via PUT or PATCH
        patch_resp = self.client.patch(
            f"/api/v1/admins/{self.admin1.id}/",
            {"name": "Hacked"},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        # Owner cannot delete self (the owner account)
        del_owner = self.client.delete(f"/api/v1/admins/{self.owner.id}/")
        self.assertEqual(del_owner.status_code, status.HTTP_400_BAD_REQUEST)

        # Owner CAN delete an admin
        del_admin = self.client.delete(f"/api/v1/admins/{self.admin1.id}/")
        self.assertEqual(del_admin.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(AdminUser.objects.filter(id=self.admin1.id).exists())

    def test_admin_can_add_admin_but_cannot_delete_or_edit_any_admin(self):
        tokens = self._login("admin1@dawavillage.com", "AdminPassword123!")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        create_resp = self.client.post(
            "/api/v1/admins/",
            {"name": "Admin Three", "email": "admin3@dawavillage.com", "password": "StrongPassword99!"},
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_resp.data["role"], "admin")

        # Admin cannot delete another admin or owner
        self.assertEqual(self.client.delete(f"/api/v1/admins/{self.admin2.id}/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete(f"/api/v1/admins/{self.owner.id}/").status_code, status.HTTP_403_FORBIDDEN)

        # Admin cannot edit another admin
        self.assertEqual(
            self.client.patch(f"/api/v1/admins/{self.admin2.id}/", {"name": "Nope"}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def test_self_update_name_email_and_password(self):
        tokens = self._login("admin1@dawavillage.com", "AdminPassword123!")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        # Changing password requires current_password
        bad_pw = self.client.patch(
            "/api/v1/auth/me/",
            {"password": "NewStrongPassword456!"},
            format="json",
        )
        self.assertEqual(bad_pw.status_code, status.HTTP_400_BAD_REQUEST)

        update_resp = self.client.patch(
            "/api/v1/auth/me/",
            {
                "name": "Updated Admin One",
                "email": "updated.admin1@dawavillage.com",
                "current_password": "AdminPassword123!",
                "password": "NewStrongPassword456!",
            },
            format="json",
        )
        self.assertEqual(update_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(update_resp.data["name"], "Updated Admin One")
        self.assertEqual(update_resp.data["email"], "updated.admin1@dawavillage.com")

        # Verify login works with new email & password
        self._login("updated.admin1@dawavillage.com", "NewStrongPassword456!")

    def test_duplicate_email_on_self_update_and_invalid_refresh_token(self):
        tokens = self._login("admin1@dawavillage.com", "AdminPassword123!")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        dup_email = self.client.patch(
            "/api/v1/auth/me/",
            {"email": "ADMIN2@dawavillage.com"},
            format="json",
        )
        self.assertEqual(dup_email.status_code, status.HTTP_400_BAD_REQUEST)

        bad_refresh = self.client.post(
            "/api/v1/auth/refresh/",
            {"refresh": "invalid.token.value"},
            format="json",
        )
        self.assertEqual(bad_refresh.status_code, status.HTTP_401_UNAUTHORIZED)
