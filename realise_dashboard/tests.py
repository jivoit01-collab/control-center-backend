from __future__ import annotations

import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .models import RealiseAccessProfile, RealiseMonthlyTarget


class RealiseDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(username="realise-admin", password="secret")
        self.viewer = User.objects.create_user(username="commodity-viewer", password="secret")
        self.control_center_user = User.objects.create_user(username="control-user", password="secret")
        RealiseAccessProfile.objects.create(
            user=self.admin,
            role=RealiseAccessProfile.ROLE_ADMIN,
            can_edit=True,
            display_name="Realise Admin",
        )
        RealiseAccessProfile.objects.create(
            user=self.viewer,
            role=RealiseAccessProfile.ROLE_VIEWER,
            type_filter=RealiseAccessProfile.TYPE_COMMODITY,
            can_edit=False,
            display_name="Commodity Viewer",
        )
        self.client = Client()

    def test_session_returns_control_center_user_context(self):
        self.client.force_login(self.admin)
        response = self.client.get("/api/realise/session")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["authenticated"])
        self.assertTrue(payload["user"]["can_edit"])

    def test_realise_allows_plain_control_center_user(self):
        self.client.force_login(self.control_center_user)
        response = self.client.get("/api/realise/session")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["authenticated"])
        self.assertEqual(payload["user"]["role"], RealiseAccessProfile.ROLE_VIEWER)
        self.assertFalse(payload["user"]["can_edit"])

    def test_targets_v2_requires_login(self):
        response = self.client.get("/api/realise/targets-v2?month=5&year=2026")

        self.assertEqual(response.status_code, 403)

    def test_viewer_cannot_save_targets(self):
        self.client.force_login(self.viewer)
        response = self.client.post(
            "/api/realise/save-targets-v2",
            data=json.dumps(
                {
                    "targets": [
                        {
                            "month": 5,
                            "year": 2026,
                            "product_name": "MUSTARD",
                            "product_type": "COMMODITY",
                            "tgt_ltrs": 100,
                            "tgt_rate": 120,
                        }
                    ]
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_save_monthly_targets(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            "/api/realise/save-targets-v2",
            data=json.dumps(
                {
                    "targets": [
                        {
                            "month": 5,
                            "year": 2026,
                            "product_name": "CANOLA",
                            "product_type": "PREMIUM",
                            "tgt_ltrs": 12345,
                            "tgt_rate": 210,
                        }
                    ]
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            RealiseMonthlyTarget.objects.filter(
                month=5,
                year=2026,
                product_name="CANOLA",
                product_type="PREMIUM",
            ).exists()
        )

    @patch("realise_dashboard.services.DatabaseQueryService.execute")
    def test_sales_data_groups_hana_rows(self, execute):
        execute.return_value = [
            {
                "U_TYPE": "COMMODITY",
                "U_Sub_Group": "MUSTARD",
                "ItemName": "Mustard Oil",
                "Liter": 10,
                "LineTotal": 1500,
                "DocDate": "2026-05-10",
                "State": "DL",
            },
            {
                "U_TYPE": "COMMODITY",
                "U_Sub_Group": "MUSTARD",
                "ItemName": "Mustard Oil",
                "Liter": 5,
                "LineTotal": 800,
                "DocDate": "2026-05-11",
                "State": "DL",
            },
        ]
        self.client.force_login(self.viewer)

        response = self.client.post(
            "/api/realise/sales-data",
            data=json.dumps({"start_date": "2026-05-01", "end_date": "2026-05-31"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["data"][0]["u_sub_group"], "MUSTARD")
        self.assertEqual(payload["data"][0]["litres"], 15)
