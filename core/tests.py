from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase


class ControlCenterAuthTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="operator",
            password="secret",
            first_name="Control",
            last_name="Operator",
        )
        self.client = Client()

    def test_session_is_anonymous_before_login(self):
        response = self.client.get("/api/auth/session/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["authenticated"])

    def test_login_creates_full_app_session(self):
        response = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"username": "operator", "password": "secret"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["authenticated"])
        self.assertEqual(payload["user"]["display_name"], "Control Operator")

        session_response = self.client.get("/api/auth/session/")
        self.assertTrue(session_response.json()["authenticated"])

    def test_logout_clears_session(self):
        self.client.force_login(self.user)

        response = self.client.post("/api/auth/logout/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["authenticated"])
        self.assertFalse(self.client.get("/api/auth/session/").json()["authenticated"])

    def test_application_api_requires_login(self):
        response = self.client.get("/api/database-connections/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "Control Center login required")
