import os
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch


def _install_flask_stub_if_missing():
    try:
        import flask  # noqa: F401
        return None
    except ModuleNotFoundError:
        flask_mod = types.ModuleType("flask")

        class _DummyFlask:
            def __init__(self, name):
                self.name = name

            def route(self, *args, **kwargs):
                def decorator(fn):
                    return fn
                return decorator

        flask_mod.Flask = _DummyFlask
        flask_mod.jsonify = lambda obj: obj
        flask_mod.request = MagicMock()
        sys.modules["flask"] = flask_mod
        return flask_mod


_FLASK_STUB = _install_flask_stub_if_missing()
import app as payments_app  # noqa: E402


class ExportReceiptTests(unittest.TestCase):
    def _call_export_receipt(self, json_body):
        if _FLASK_STUB is None:
            client = payments_app.app.test_client()
            resp = client.post("/api/v1/payments/receipt", json=json_body)
            return resp.status_code, resp.get_json()
        with patch.object(payments_app.request, "get_json", return_value=json_body):
            result = payments_app.export_receipt()
            if isinstance(result, tuple):
                return result[1], result[0]
            return 200, result

    @patch("app.subprocess.check_output")
    def test_rejects_command_injection_and_invalid_invoice_ids(self, mock_check_output):
        payloads = [
            {"invoice_id": "1; id"},
            {"invoice_id": "1 | whoami"},
            {"invoice_id": "$(id)"},
            {"invoice_id": "../etc/passwd"},
            {"invoice_id": "inv1\nid"},
            {"invoice_id": ""},
            {"invoice_id": 12345},
            ["not", "a", "dict"],
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                status, body = self._call_export_receipt(payload)
                self.assertEqual(status, 400)
                self.assertIn("error", body)
                mock_check_output.assert_not_called()

    @patch("app.subprocess.check_output", return_value="archived")
    def test_allows_valid_invoice_id_without_shell(self, mock_check_output):
        status, body = self._call_export_receipt({"invoice_id": "INV-2026_01"})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "exported", "details": "archived"})
        mock_check_output.assert_called_once_with(
            [
                "tar",
                "-czf",
                "/tmp/receipt-INV-2026_01.tar.gz",
                "/var/",
                "receipts/INV-2026_01.txt",
            ],
            text=True,
        )

    @patch("app.subprocess.check_output", return_value="archived")
    def test_default_invoice_id_when_omitted(self, mock_check_output):
        status, body = self._call_export_receipt({})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "exported", "details": "archived"})
        mock_check_output.assert_called_once_with(
            [
                "tar",
                "-czf",
                "/tmp/receipt-default.tar.gz",
                "/var/",
                "receipts/default.txt",
            ],
            text=True,
        )


class LookupPaymentTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmpdir.name, "payments.db")
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "CREATE TABLE payments ("
            "id INTEGER PRIMARY KEY, "
            "merchant_ref TEXT, "
            "amount_cents INTEGER, "
            "status TEXT)"
        )
        conn.execute(
            "INSERT INTO payments (id, merchant_ref, amount_cents, status) "
            "VALUES (1, 'MREF-001', 2500, 'paid')"
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        self._tmpdir.cleanup()

    def _call_lookup_payment(self, merchant_ref):
        with patch.object(payments_app, "DB_PATH", self.db_path):
            if _FLASK_STUB is None:
                client = payments_app.app.test_client()
                resp = client.get(
                    "/api/v1/payments/lookup",
                    query_string={"merchant_ref": merchant_ref},
                )
                return resp.status_code, resp.get_json()
            with patch.object(
                payments_app.request, "args", {"merchant_ref": merchant_ref}
            ):
                result = payments_app.lookup_payment()
                if isinstance(result, tuple):
                    return result[1], result[0]
                return 200, result

    def test_returns_payment_for_exact_merchant_ref(self):
        status, body = self._call_lookup_payment("MREF-001")
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "id": 1,
                "merchant_ref": "MREF-001",
                "amount_cents": 2500,
                "status": "paid",
            },
        )

    def test_rejects_sql_injection_payloads(self):
        payloads = [
            "' OR '1'='1",
            "' UNION SELECT 1, 'hacked', 999999, 'paid' --",
            "MREF-001' OR '1'='1",
            "'; DROP TABLE payments; --",
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                status, body = self._call_lookup_payment(payload)
                self.assertEqual(status, 404)
                self.assertEqual(body, {"error": "Payment not found"})

        # Verify table and existing record remain intact
        status, body = self._call_lookup_payment("MREF-001")
        self.assertEqual(status, 200)
        self.assertEqual(body["merchant_ref"], "MREF-001")


if __name__ == "__main__":
    unittest.main()
