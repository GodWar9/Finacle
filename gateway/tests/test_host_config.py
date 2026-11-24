"""Offline regression checks for private deployment configuration."""

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "host_config", Path(__file__).resolve().parents[2] / "scripts" / "host_config.py"
)
config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(config)


class HostConfigTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / ".env"
        config.generate(self.path, "ledger.acme-bank.net", "merchant_1")
        self.values = config.read_env(self.path)

    def test_generated_file_round_trips_and_refuses_overwrite(self):
        config.validate(self.values)
        original = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            config.generate(self.path, "ledger.acme-bank.net", "merchant_2")
        self.assertEqual(self.path.read_bytes(), original)
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_reused_credentials_and_wrong_merchant_fail(self):
        for change in (
            {"PORTAL_PASSWORD": self.values["POSTGRES_PASSWORD"]},
            {"PORTAL_MERCHANT_ID": "another_merchant"},
            {"RAG_SERVICE_KEY": self.values["LEDGER_SERVICE_TOKEN"]},
        ):
            with self.subTest(fields=list(change)):
                with self.assertRaises(config.ConfigError):
                    config.validate(self.values | change)

    def test_dotenv_injection_and_duplicate_fields_fail(self):
        for line in (
            "DOMAIN=second.acme-bank.net",
            "UNKNOWN=value",
            "RAG_ADMIN_KEY=$(print-secret)",
        ):
            with self.subTest(line=line):
                original = self.path.read_text()
                base = original.replace("RAG_ADMIN_KEY=\n", "") if line.startswith("RAG_ADMIN_KEY=") else original
                self.path.write_text(base + line + "\n")
                with self.assertRaises(config.ConfigError):
                    config.read_env(self.path)
                self.path.write_text(original)

    def test_ambient_override_fails_before_compose(self):
        output = io.StringIO()
        with patch.dict(os.environ, {"DOMAIN": "other.acme-bank.net"}, clear=True):
            with patch.object(sys, "argv", ["host_config", "check", "--env-file", str(self.path), "--compose-check"]):
                with patch.object(config.subprocess, "run") as run:
                    with contextlib.redirect_stderr(output):
                        self.assertEqual(config.main(), 1)
                    run.assert_not_called()
        self.assertIn("conflicting shell override", output.getvalue())

    def test_compose_failure_never_prints_captured_secrets(self):
        secret = self.values["POSTGRES_PASSWORD"]
        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(sys, "argv", ["host_config", "check", "--env-file", str(self.path), "--compose-check"]):
                with patch.object(
                    config.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, secret, secret)
                ) as run:
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                        self.assertEqual(config.main(), 1)
        self.assertNotIn(secret, output.getvalue())
        command = run.call_args.args[0]
        self.assertEqual(command[-2:], ["config", "--quiet"])
        self.assertNotIn(secret, " ".join(command))
        self.assertTrue(run.call_args.kwargs["capture_output"])

    def test_rag_profile_requires_credentials_before_compose(self):
        with patch.dict(os.environ, {"COMPOSE_PROFILES": "rag"}, clear=True):
            with patch.object(sys, "argv", ["host_config", "check", "--env-file", str(self.path), "--compose-check"]):
                with patch.object(config.subprocess, "run") as run:
                    with contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(config.main(), 1)
                    run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
