import unittest
from unittest.mock import patch
from bodive.diagnostics import category


class OperationalError(Exception):
    pass


class DiagnosticsTests(unittest.TestCase):
    @patch.dict("os.environ", {"PGSSLROOTCERT": ""})
    def test_fixed_labels_never_expose_secret(self):
        for message, expected in (
            ("password authentication failed: SECRET", "DB_AUTH_FAILED"),
            ("certificate verify failed: SECRET", "DB_TLS_VERIFY_FAILED"),
            ("Tenant or user not found SECRET", "DB_USER_OR_PROJECT_INVALID"),
            ("connection timed out SECRET", "DB_CONNECT_TIMEOUT"),
            ("unknown failure SECRET", "DB_OPERATIONAL_ERROR"),
        ):
            self.assertEqual(category(OperationalError(message)), expected)

    @patch.dict("os.environ", {"PGSSLROOTCERT": "/nonexistent/bodive-ca.crt"})
    def test_missing_certificate(self):
        self.assertEqual(category(OperationalError("SECRET")), "DB_CA_FILE_MISSING")

    def test_cli_reports_category_without_exception_details(self):
        import contextlib
        import io
        from bodive import cli

        output = io.StringIO()
        with patch.dict("os.environ", {"BODIVE_MODE": "simulation", "PGSSLROOTCERT": ""}), \
             patch("sys.argv", ["bodive", "report"]), \
             patch.object(cli, "Memory", side_effect=OperationalError("password authentication failed: SECRET")), \
             contextlib.redirect_stderr(output):
            self.assertEqual(cli.main(), 1)
        self.assertEqual(output.getvalue(), "BODIVE: operation failed (DB_AUTH_FAILED)\n")


    def test_telegram_failure_labels_are_exact(self):
        from bodive.memory import Refused
        self.assertEqual(category(Refused("Telegram: HTTP 409")), "TELEGRAM_HTTP_409")
        self.assertEqual(category(Refused("Telegram: request timed out; delivery uncertain")), "TELEGRAM_TIMEOUT")
        self.assertEqual(category(Refused("Telegram: HTTP 409 SECRET")), "Refused")
