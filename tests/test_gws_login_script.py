"""Canh hop dong cua scripts/gws-login.sh.

Runner test la hermetic (chan subprocess) nen khong chay script o day;
kiem bang cach doc noi dung script + config.
"""
import json
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "gws-login.sh"
CONFIG = ROOT / "config" / "google-workspace-scopes.json"


class GwsLoginScriptTests(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text(encoding="utf-8")

    def test_script_exists_and_is_executable(self):
        self.assertTrue(SCRIPT.is_file(), "thieu scripts/gws-login.sh")
        self.assertTrue(os.access(SCRIPT, os.X_OK), "gws-login.sh phai executable")

    def test_reads_scopes_from_config_not_hardcoded(self):
        self.assertIn("google-workspace-scopes.json", self.text)
        # khong duoc hardcode danh sach scope trong script
        self.assertNotIn("chat.messages.create,", self.text,
                         "scope phai doc tu config, khong hardcode chuoi csv")

    def test_login_is_guarded_by_a_confirmation(self):
        """Lenh login phai nam SAU buoc doc tra loi cua owner."""
        self.assertIn("read -r ANSWER", self.text)
        guard = self.text.index("read -r ANSWER")
        runs = [m.start() for m in re.finditer(r'^\s*"\$\{GWS_BIN\}" auth login', self.text, re.M)]
        self.assertTrue(runs, "khong thay lenh login thuc su trong script")
        for pos in runs:
            self.assertGreater(pos, guard,
                               "co lenh login chay TRUOC buoc xac nhan -> khong duoc")

    def test_any_answer_other_than_y_aborts(self):
        self.assertRegex(self.text, r'if \[ "\$\{ANSWER\}" != "y" \]')
        self.assertIn("Da HUY", self.text)

    def test_has_read_only_modes(self):
        for mode in ("--check", "--print"):
            self.assertIn(mode, self.text)

    def test_print_mode_does_not_login(self):
        """Nhanh --print phai exit truoc khi tdi doan login."""
        i = self.text.index("--print)")
        j = self.text.index("read -r ANSWER")
        self.assertNotIn("auth login --scopes", self.text[i:j].replace("LOGIN_CMD", ""))

    def test_warns_that_login_replaces_the_scope_set(self):
        low = self.text.lower()
        self.assertIn("thay tap scope", low)

    def test_sets_project_and_file_keyring_backend(self):
        self.assertIn("GOOGLE_WORKSPACE_PROJECT_ID", self.text)
        self.assertIn("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", self.text)
        spec = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(spec["expected_keyring_backend"], "file")

    def test_strict_bash_flags(self):
        self.assertIn("set -euo pipefail", self.text)

    def test_script_holds_no_credential_value(self):
        for bad in ("ya29", "client_secret", "refresh" + "_token", "--full"):
            self.assertNotIn(bad, self.text)


if __name__ == "__main__":
    unittest.main()
