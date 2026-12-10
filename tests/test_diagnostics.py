"""Regression tests for diagnostics.py command injection fix."""

import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _import_diagnostics():
    try:
        import diagnostics  # noqa: F401
        return diagnostics
    except ModuleNotFoundError:
        flask_stub = types.ModuleType("flask")

        class _Blueprint:
            def __init__(self, name, import_name):
                self.name = name
                self.import_name = import_name

            def route(self, rule, **options):
                def decorator(fn):
                    return fn
                return decorator

        flask_stub.Blueprint = _Blueprint
        flask_stub.jsonify = lambda payload: payload
        flask_stub.request = types.SimpleNamespace(args={})
        with patch.dict(sys.modules, {"flask": flask_stub}):
            import diagnostics
            return diagnostics


class TestPingGateway(unittest.TestCase):
    def setUp(self):
        self.diagnostics = _import_diagnostics()

    def test_rejects_command_injection_payload(self):
        mock_req = types.SimpleNamespace(args={"host": "127.0.0.1; id"})
        with patch.object(self.diagnostics, "request", mock_req), \
             patch.object(self.diagnostics, "jsonify", side_effect=lambda x: x), \
             patch.object(self.diagnostics.subprocess, "check_output") as mock_co:
            resp, status = self.diagnostics.ping_gateway()
            self.assertEqual(status, 400)
            self.assertIn("error", resp)
            mock_co.assert_not_called()

    def test_rejects_option_injection_and_whitespace(self):
        for bad_host in ["-c", "127.0.0.1\nid", "host name", ""]:
            mock_req = types.SimpleNamespace(args={"host": bad_host})
            with patch.object(self.diagnostics, "request", mock_req), \
                 patch.object(self.diagnostics, "jsonify", side_effect=lambda x: x), \
                 patch.object(self.diagnostics.subprocess, "check_output") as mock_co:
                resp, status = self.diagnostics.ping_gateway()
                self.assertEqual(status, 400, f"Expected 400 for {bad_host!r}")
                mock_co.assert_not_called()

    def test_allows_valid_hostname_and_uses_arg_list_without_shell(self):
        mock_req = types.SimpleNamespace(args={"host": "payments-gateway.internal"})
        with patch.object(self.diagnostics, "request", mock_req), \
             patch.object(self.diagnostics, "jsonify", side_effect=lambda x: x), \
             patch.object(self.diagnostics.subprocess, "check_output", return_value="ok") as mock_co:
            resp = self.diagnostics.ping_gateway()
            self.assertEqual(resp, {"host": "payments-gateway.internal", "result": "ok"})
            mock_co.assert_called_once_with(
                ["ping", "-c", "1", "payments-gateway.internal"],
                text=True,
            )

    def test_allows_valid_ip_address(self):
        mock_req = types.SimpleNamespace(args={"host": "127.0.0.1"})
        with patch.object(self.diagnostics, "request", mock_req), \
             patch.object(self.diagnostics, "jsonify", side_effect=lambda x: x), \
             patch.object(self.diagnostics.subprocess, "check_output", return_value="ok") as mock_co:
            resp = self.diagnostics.ping_gateway()
            self.assertEqual(resp, {"host": "127.0.0.1", "result": "ok"})
            mock_co.assert_called_once_with(
                ["ping", "-c", "1", "127.0.0.1"],
                text=True,
            )


if __name__ == "__main__":
    unittest.main()
