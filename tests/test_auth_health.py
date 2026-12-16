import json
import subprocess
import unittest
from unittest.mock import patch, MagicMock
from qc_harness.status import get_auth_health, format_text_status, check_scopes, required_scopes, _storage_line
from qc_harness.google_chat import GoogleChat, Policy


class StorageLabelTests(unittest.TestCase):
    """Nhan Storage phai di theo truong `storage`, khong theo file plaintext co ton tai hay khong."""

    def test_encrypted_points_at_the_encrypted_file(self):
        line = _storage_line({"storage": "encrypted", "plain_credentials_exists": False})
        self.assertIn("Encrypted", line)
        self.assertIn("credentials.enc", line)
        self.assertNotIn("credentials.json", line)

    def test_encrypted_with_leftover_plaintext_still_names_the_enc_file(self):
        """Dung loi cu: storage=encrypted ma nhan lai chi vao credentials.json."""
        line = _storage_line({"storage": "encrypted", "plain_credentials_exists": True})
        self.assertIn("Encrypted", line)
        self.assertIn("credentials.enc", line)
        self.assertIn("CANH BAO", line)
        self.assertIn("plaintext", line)

    def test_plaintext_points_at_the_plain_file(self):
        line = _storage_line({"storage": "plaintext", "plain_credentials_exists": True})
        self.assertIn("Plaintext", line)
        self.assertIn("credentials.json", line)
        self.assertNotIn("credentials.enc", line)

    def test_unknown_storage_is_not_guessed(self):
        for value in (None, "", "none", "weird"):
            line = _storage_line({"storage": value})
            self.assertNotIn("credentials.enc", line)
            self.assertNotIn("credentials.json", line)

    def test_label_holds_no_credential_value(self):
        line = _storage_line({"storage": "encrypted", "plain_credentials_exists": True})
        for bad in ("ya29", "Bearer", "refresh" + "_token"):
            self.assertNotIn(bad, line)


class ScopeCheckTests(unittest.TestCase):
    """gws auth login THAY tap scope dang luu, nen phai co cho canh viec thieu scope."""

    def all_required(self):
        return list(required_scopes()["all"])

    def test_config_lists_every_scope_pam_needs(self):
        spec = required_scopes()
        self.assertTrue(spec["all"], "config/google-workspace-scopes.json phai liet ke scope")
        for group in ("chat_read", "chat_send", "drive"):
            self.assertIn(group, spec["groups"])
            self.assertTrue(spec["groups"][group]["scopes"])
            self.assertTrue(spec["groups"][group].get("breaks_if_missing"))

    def test_full_scope_set_is_ok(self):
        check = check_scopes(self.all_required() + ["openid"])
        self.assertTrue(check["ok"])
        self.assertEqual(check["missing"], [])

    def test_chat_only_login_is_reported_missing(self):
        """Tai hien su co 2026-11-03: login chi voi 3 scope Chat."""
        chat_only = [s for s in self.all_required() if "/chat." in s]
        check = check_scopes(chat_only)
        self.assertFalse(check["ok"])
        self.assertIn("drive", check["missing_by_group"])
        self.assertIn("https://www.googleapis.com/auth/drive", check["missing"])

    def test_missing_chat_scopes_is_reported(self):
        """Tai hien su co 29/10-02/11: login cho tich hop khac, cuon di scope Chat."""
        no_chat = [s for s in self.all_required() if "/chat." not in s]
        check = check_scopes(no_chat)
        self.assertFalse(check["ok"])
        self.assertIn("chat_read", check["missing_by_group"])
        self.assertIn("chat_send", check["missing_by_group"])

    def test_empty_scope_set_is_not_silently_ok(self):
        check = check_scopes([])
        self.assertFalse(check["ok"])
        self.assertEqual(len(check["missing"]), check["required_count"])

    def test_check_never_returns_a_token(self):
        check = check_scopes(self.all_required())
        blob = json.dumps(check)
        for word in ("ya29.", "refresh_token", "client_secret", "credentials.enc"):
            self.assertNotIn(word, blob)

    @patch("subprocess.run")
    def test_auth_health_surfaces_missing_scopes(self, mock_run):
        chat_only = [s for s in required_scopes()["all"] if "/chat." in s]
        mock_run.return_value = subprocess.CompletedProcess(
            args=["/opt/homebrew/bin/gws", "auth", "status"], returncode=0,
            stdout=json.dumps({"has_refresh_token": True, "token_valid": True,
                               "storage": "encrypted", "encryption_valid": True,
                               "keyring_backend": "file", "user": "u@example.com",
                               "scopes": chat_only}),
            stderr="")
        health = get_auth_health()
        self.assertTrue(health["authenticated"])
        self.assertFalse(health["scope_check"]["ok"])
        self.assertIn("drive", health["scope_check"]["missing_by_group"])


class AuthHealthTests(unittest.TestCase):
    @patch("subprocess.run")
    def test_auth_health_plaintext_file_backend(self, mock_run):
        mock_output = {
            "auth_method": "oauth2",
            "client_config_exists": True,
            "has_refresh_token": True,
            "keyring_backend": "file",
            "plain_credentials_exists": True,
            "storage": "plaintext",
            "token_valid": True,
            "user": "alex.nguyen@example.com"
        }
        mock_run.return_value = subprocess.CompletedProcess(
            args=["/opt/homebrew/bin/gws", "auth", "status"],
            returncode=0,
            stdout=json.dumps(mock_output),
            stderr=""
        )

        health = get_auth_health()
        self.assertTrue(health["authenticated"])
        self.assertEqual(health["user"], "alex.nguyen@example.com")
        self.assertEqual(health["storage"], "plaintext")
        self.assertEqual(health["keyring_backend"], "file")
        self.assertTrue(health["plain_credentials_exists"])

    @patch("subprocess.run")
    def test_auth_health_failure_when_no_credentials(self, mock_run):
        mock_output = {
            "auth_method": "oauth2",
            "has_refresh_token": False,
            "plain_credentials_exists": False,
            "encrypted_credentials_exists": False,
            "storage": "none"
        }
        mock_run.return_value = subprocess.CompletedProcess(
            args=["/opt/homebrew/bin/gws", "auth", "status"],
            returncode=0,
            stdout=json.dumps(mock_output),
            stderr=""
        )

        health = get_auth_health()
        self.assertFalse(health["authenticated"])

    def test_format_text_status_displays_auth_details(self):
        rep = {
            "timestamp": "2026-10-14T06:00:00Z",
            "scheduler": {
                "launchagent_loaded": True,
                "launchagent_installed": True,
                "launchagent_label": "com.example.pam.sync",
                "running_now": False,
                "next_expected_run": "2026-10-14T07:00:00Z",
                "schedule_interval_hours": 1
            },
            "sync_state": {
                "total_messages": 1000,
                "total_threads": 500,
                "checkpoints_count": 10,
                "min_watermark": "2026-10-14T00:00:00Z",
                "max_watermark": "2026-10-14T06:00:00Z",
                "backfill_all_count": 10,
                "backfill_pending_count": 0,
                "last_successful_run": "2026-10-14T06:00:00Z",
                "last_run": {}
            },
            "auth": {
                "authenticated": True,
                "user": "alex.nguyen@example.com",
                "storage": "plaintext",
                "keyring_backend": "file",
                "plain_credentials_exists": True
            }
        }
        output = format_text_status(rep)
        self.assertIn("AUTHENTICATED (alex.nguyen@example.com)", output)
        # Nhan khong con in cung "0600": gia tri do truoc day duoc in ma KHONG
        # he kiem quyen file thuc te. Nhan nay chi noi dung file dang dung.
        self.assertIn("Plaintext (credentials.json)", output)
        self.assertNotIn("0600", output)
        self.assertIn("file (Decoupled from GUI Keychain)", output)


if __name__ == "__main__":
    unittest.main()
