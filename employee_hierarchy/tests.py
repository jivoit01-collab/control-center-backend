from __future__ import annotations

import json
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase


class EmployeeHierarchyApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="admin", password="secret", is_staff=True)
        self.viewer = User.objects.create_user(username="JWPL0001", password="secret")
        self.client = Client()

    @patch("employee_hierarchy.views.EmployeeHierarchyService")
    def test_employee_list_uses_logged_in_user_scope(self, service_cls):
        service = service_cls.return_value
        service.employees.return_value = [
            {"employee_id": 1, "employee_code": "JWPL0001", "employee_name": "Test Employee"}
        ]
        self.client.force_login(self.viewer)

        response = self.client.get("/api/employee-hierarchy/employees/?search=test&page_size=5")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["employee_code"], "JWPL0001")
        service.employees.assert_called_once()

    @patch("employee_hierarchy.views.EmployeeHierarchyService")
    def test_tree_response_wraps_results(self, service_cls):
        service_cls.return_value.hierarchy_tree.return_value = [{"employee_id": 1, "sub_hods": []}]
        self.client.force_login(self.staff)

        response = self.client.get("/api/employee-hierarchy/tree/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["employee_id"], 1)

    @patch("employee_hierarchy.views.EmployeeHierarchyService")
    def test_non_staff_cannot_create_employee(self, service_cls):
        self.client.force_login(self.viewer)

        response = self.client.post(
            "/api/employee-hierarchy/employees/",
            data=json.dumps({"employee_code": "JWPL9999", "employee_name": "Blocked"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        service_cls.return_value.create_employee.assert_not_called()

    @patch("employee_hierarchy.views.EmployeeHierarchyService")
    def test_staff_can_create_employee(self, service_cls):
        service_cls.return_value.create_employee.return_value = {"success": True, "employee_id": 99}
        self.client.force_login(self.staff)

        response = self.client.post(
            "/api/employee-hierarchy/employees/",
            data=json.dumps(
                {
                    "employee_code": "JWPL9999",
                    "employee_name": "Created",
                    "role_type_id": 3,
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        service_cls.return_value.create_employee.assert_called_once()
