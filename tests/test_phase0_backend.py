import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("ADMIN_ACCESS_PASSWORD", "test-admin-pass-phase0")
os.environ.setdefault("INTERNAL_SYNC_KEY", "test-internal-sync-phase0")
os.environ.setdefault("TELEGRAM_WEBHOOK_SECRET", "test-tg-secret-phase0")

from fastapi.testclient import TestClient

import main as backend_main
import lark_api
import google_sheet_sync


class TestPhase0BackendSecurityAndLark(unittest.TestCase):
    def setUp(self):
        backend_main._RATE_BUCKETS.clear()
        self.client = TestClient(backend_main.app, raise_server_exceptions=False)

    def test_admin_endpoints_require_auth(self):
        for method, path in [
            ("GET", "/admin/orders"),
            ("GET", "/admin/logs"),
            ("GET", "/admin/visa-reminders-preview"),
            ("POST", "/admin/order/rec123/paid"),
            ("POST", "/admin/trigger-visa-reminders"),
        ]:
            res = self.client.request(method, path, json={} if method == "POST" else None)
            self.assertIn(res.status_code, (401, 403), f"{method} {path} returned {res.status_code}")

    def test_admin_logs_escapes_xss(self):
        fake_logs = [
            {
                "timestamp": "2026-12-22 10:00",
                "platform": "<img src=x onerror=alert(1)>",
                "user_id": "u1",
                "role": "User",
                "content": "<script>alert('xss')</script>",
            }
        ]
        with patch.object(backend_main, "get_recent_logs", return_value=fake_logs):
            res = self.client.get(
                "/admin/logs",
                headers={"Authorization": "Bearer test-admin-pass-phase0"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertNotIn("<script>alert('xss')</script>", res.text)
            self.assertIn("&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;", res.text)
            self.assertNotIn("<img src=x onerror=alert(1)>", res.text)

    def test_verify_code_rate_limits_after_5_failures(self):
        for _ in range(5):
            r = self.client.post("/api/verify_code", json={"code": "wrong-code"})
            self.assertEqual(r.status_code, 200)
            self.assertFalse(r.json()["success"])
        r_blocked = self.client.post("/api/verify_code", json={"code": "wrong-code"})
        self.assertEqual(r_blocked.status_code, 429)

    def test_chat_history_idor_protection(self):
        r_numeric = self.client.get("/chat/123456789/history")
        self.assertIn(r_numeric.status_code, (401, 403))

        r_admin = self.client.get(
            "/chat/123456789/history",
            headers={"Authorization": "Bearer test-admin-pass-phase0"},
        )
        self.assertEqual(r_admin.status_code, 200)

        r_widget = self.client.get("/chat/web_abcdef1234567890/history")
        self.assertEqual(r_widget.status_code, 200)

    def test_internal_crm_analytics_requires_header_key(self):
        r_no_key = self.client.get("/api/internal/crm-analytics")
        self.assertEqual(r_no_key.status_code, 403)

        r_query_only = self.client.get("/api/internal/crm-analytics?key=test-internal-sync-phase0")
        self.assertEqual(r_query_only.status_code, 403)

    def test_telegram_webhook_rejects_bad_secret(self):
        r_bad = self.client.post(
            "/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        )
        self.assertEqual(r_bad.status_code, 403)

    def test_public_visa_lead_writes_to_lark(self):
        mock_create = AsyncMock(return_value={"ok": True, "order_id": "221226-0001", "price": 4000000})
        with patch.object(backend_main, "create_order", mock_create):
            r = self.client.post(
                "/api/public/visa-lead",
                json={
                    "full_name": "Jane Doe",
                    "contact": "+84901234567",
                    "channel": "whatsapp",
                    "service_type": "visarun_nt_mocbai_single",
                    "route_or_speed": "Nha Trang -> Moc Bai",
                    "nationality": "UK",
                    "adults": 1,
                    "children_under_9": 1,
                    "travel_date": "2026-12-28",
                    "estimated_price_vnd": 4000000,
                    "language": "en",
                    "consent_data_processing": True,
                    "consent_service_contract": True,
                    "consent_version": "v1.0-2026-12",
                },
            )
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertTrue(body["ok"])
            self.assertEqual(body["order_id"], "221226-0001")
            self.assertTrue(body.get("consent_id", "").startswith("EC-"))
            self.assertEqual(len(body.get("consent_sha256", "")), 64)
            mock_create.assert_awaited_once()
            passed_order = mock_create.await_args.args[0]
            self.assertIn(body["consent_id"], passed_order.ghi_chu)
            # Clean up synthetic test audit row
            conn = backend_main.customer_memory.get_db_connection()
            with conn:
                conn.execute("DELETE FROM consent_audit_logs WHERE consent_id = ?", (body["consent_id"],))

    def test_public_visa_lead_rejects_missing_consent(self):
        r = self.client.post(
            "/api/public/visa-lead",
            json={
                "full_name": "Jane Doe",
                "contact": "+84901234567",
                "channel": "whatsapp",
                "service_type": "visarun_nt_mocbai_single",
                "consent_data_processing": True,
                "consent_service_contract": False,
            },
        )
        self.assertEqual(r.status_code, 400)

    def test_admin_contract_pdf_generation_with_electronic_audit_trail(self):
        # Unauthorized must fail
        r_unauth = self.client.post(
            "/admin/contracts/generate",
            json={
                "customer_name": "TEST USER",
                "passport_no": "X1234567",
                "nationality": "UK",
                "total_amount": 4000000,
            },
        )
        self.assertIn(r_unauth.status_code, (401, 403))

        audit = backend_main.customer_memory.record_consent_audit(
            order_id="TEST-EC-0001",
            full_name="TEST USER",
            contact="+84900000001",
            service_type="visarun_nt_mocbai_single",
            travel_date="2026-12-30",
            estimated_price_vnd=4000000,
            consent_data_processing=True,
            consent_service_contract=True,
            consent_version="v1.0-2026-12",
            ip_address="127.0.0.1",
            user_agent="pytest-agent",
        )
        r_ok = self.client.post(
            "/admin/contracts/generate",
            headers={"Authorization": "Bearer test-admin-pass-phase0"},
            json={
                "order_id": "TEST-EC-0001",
                "consent_id": audit["consent_id"],
                "contract_no": "T999",
                "customer_name": "TEST USER",
                "passport_no": "X1234567",
                "nationality": "Anh / British",
                "total_amount": 4000000,
                "state_fee": 662500,
                "transport_fee": 1290000,
            },
        )
        self.assertEqual(r_ok.status_code, 200)
        data = r_ok.json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["has_electronic_consent"])
        self.assertEqual(data["consent_id"], audit["consent_id"])
        pdf_path = Path(data["pdf_path"])
        try:
            self.assertTrue(pdf_path.exists())
            raw = pdf_path.read_bytes()
            self.assertTrue(raw.startswith(b"%PDF-"))
            # Extract text with pypdf if available in venv, else check pdf size > 5KB
            self.assertGreater(len(raw), 5000)
            try:
                from pypdf import PdfReader
                all_txt = "\n".join(pg.extract_text() or "" for pg in PdfReader(str(pdf_path)).pages)
                self.assertIn("ELECTRONIC EXECUTION CERTIFICATE", all_txt)
                self.assertIn("20/2023/QH15", all_txt)
                self.assertIn("48/2024/QH15", all_txt)
                self.assertIn(audit["consent_id"], all_txt)
            except ImportError:
                pass
        finally:
            if pdf_path.exists():
                pdf_path.unlink()
            conn = backend_main.customer_memory.get_db_connection()
            with conn:
                conn.execute("DELETE FROM consent_audit_logs WHERE consent_id = ?", (audit["consent_id"],))

    def test_lark_daily_harvest_report_matches_iso_created_at(self):
        fake_orders = [
            {"Order ID": "221226-0001", "Created At": "2026-12-22 09:30", "Status": "PAID", "Price (VND)": 1400000},
            {"Order ID": "211226-0001", "Created At": "2026-12-21 15:00", "Status": "PAID", "Price (VND)": 3400000},
            {"Order ID": "221226-0002", "Created At": "2026-12-22 11:00", "Status": "PENDING", "Price (VND)": 4000000},
        ]
        with patch.object(lark_api, "get_all_orders", AsyncMock(return_value=fake_orders)):
            report = asyncio.run(lark_api.get_daily_harvest_report("22/12/2026"))
            self.assertEqual(report["total_orders"], 2)
            self.assertEqual(report["paid_orders"], 1)
            self.assertEqual(report["pending_orders"], 1)
            self.assertEqual(report["total_revenue"], 1400000)

    def test_lark_pagination_and_4market_pricing(self):
        pages = [
            {"code": 0, "data": {"has_more": True, "page_token": "tok2", "items": [{"record_id": "r1", "fields": {"Status": "PAID"}}]}},
            {"code": 0, "data": {"has_more": False, "items": [{"record_id": "r2", "fields": {"Status": "PENDING"}}]}},
        ]
        call_idx = {"i": 0}

        class FakeResp:
            def __init__(self, payload):
                self._payload = payload
            def json(self):
                return self._payload

        class FakeClient:
            def __init__(self, *a, **kw):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *a):
                return False
            async def get(self, url, headers=None, params=None):
                p = pages[call_idx["i"]]
                call_idx["i"] += 1
                return FakeResp(p)

        with patch.object(lark_api, "get_tenant_access_token", AsyncMock(return_value="tok")), \
             patch.object(lark_api, "LARK_APP_TOKEN", "app123"), \
             patch.object(lark_api.httpx, "AsyncClient", FakeClient):
            orders = asyncio.run(lark_api.get_all_orders())
            self.assertEqual(len(orders), 2)
            self.assertEqual(orders[0]["_record_id"], "r1")
            self.assertEqual(orders[1]["_record_id"], "r2")

        self.assertEqual(lark_api.auto_price("Russia", "Nha Trang Moc Bai 90d single"), 3400000)
        self.assertEqual(lark_api.auto_price("UK", "Nha Trang Moc Bai 90d single"), 4000000)
        self.assertEqual(lark_api.auto_price("Saudi Arabia", "Nha Trang Moc Bai 90d single"), 5500000)
        self.assertEqual(lark_api.auto_price("South Korea", "Nha Trang Moc Bai 90d multi"), 6000000)

    def test_google_sheet_sync_sanitizes_formula_injection(self):
        self.assertEqual(google_sheet_sync._sanitize_cell("=SUM(A1:A2)"), "'=SUM(A1:A2)")
        self.assertEqual(google_sheet_sync._sanitize_cell("+1+1"), "'+1+1")
        self.assertEqual(google_sheet_sync._sanitize_cell("@IMPORTXML()"), "'@IMPORTXML()")
        self.assertEqual(google_sheet_sync._sanitize_cell("John Doe"), "John Doe")
        self.assertEqual(google_sheet_sync._sanitize_cell(1400000), 1400000)


if __name__ == "__main__":
    unittest.main()
