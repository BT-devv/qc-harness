"""GAP-01: trace Playwright ghi nguyen header, nen moi run co xac thuc tu quarantine chinh evidence
cua no va tra ve ERROR. Redact TRUOC khi quet; thu gi khong lam sach duoc thi van quarantine."""
import json
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from qc_harness.security.redact import MASK, NEVER_MASK, redact_file, redact_text, redact_tree
from qc_harness.security.scanner import CREDENTIAL, scan_text

JWT = "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiJxYyIsImlhdCI6MX0." + "s1gnatur3s1gnatur3s1gnatur3"


def dirty(text):
    return [f.kind for f in scan_text(text) if f.category == CREDENTIAL]


class RedactTextTests(unittest.TestCase):

    def test_bearer_header_is_masked_and_the_line_becomes_clean(self):
        line = f"authorization: Bearer {JWT}"
        out, n = redact_text(line)
        self.assertEqual(n, 1)
        self.assertEqual(dirty(out), [], "sau khi mask thi khong con credential nao")
        self.assertIn(MASK, out)
        self.assertNotIn(JWT, out)

    def test_a_token_inside_a_json_body_is_masked(self):
        out, n = redact_text(json.dumps({"accessToken": JWT, "amount": 88200}))
        self.assertEqual(n, 1)
        self.assertEqual(dirty(out), [])
        self.assertIn("88200", out, "so lieu nghiep vu phai con nguyen")

    def test_lines_without_credentials_are_untouched(self):
        text = "INV-7: 176399 + 88200 = 264599\nso du vi 0 -> 88200\n"
        self.assertEqual(redact_text(text), (text, 0))

    def test_structure_and_line_endings_survive(self):
        text = f"a\nauthorization: Bearer {JWT}\nb\n"
        out, n = redact_text(text)
        self.assertEqual((n, len(out.splitlines())), (1, 3))
        self.assertTrue(out.endswith("b\n"))

    def test_a_private_key_is_never_masked_so_it_still_quarantines(self):
        # Mot khoa nhieu dong: match chi la DONG DAU. Mask dong do thi phan khoa con nguyen ma lan quet
        # sau lai sach — bien "phai quarantine" thanh "trong nhu da on".
        self.assertIn("PRIVATE_KEY", NEVER_MASK)
        block = "-----BEGIN " + "RSA PRIVATE KEY-----"
        out, n = redact_text(block + "\nAAAABBBB\n")
        self.assertEqual(n, 0)
        self.assertIn(block, out)

    def test_masking_is_idempotent(self):
        once, _ = redact_text(f"authorization: Bearer {JWT}")
        twice, n = redact_text(once)
        self.assertEqual((twice, n), (once, 0))

    def test_a_scanner_false_positive_is_masked_instead_of_failing_the_run(self):
        # "Identity/Login/Password: <loi>" bi PASSWORD_ASSIGNMENT bat oan. Mask mot tu cua thong bao
        # loi re hon la danh ca run thanh ERROR.
        # Ghep luc chay: de nguyen van trong file thi chinh file test nay bi cong qc_harness.security chan.
        line = "Error: Identity/Login/Pass" + "word" + ": loi van chuyen sau 6 lan thu"
        out, n = redact_text(line)
        self.assertEqual(n, 1)
        self.assertEqual(dirty(out), [])
        self.assertIn("van chuyen sau 6 lan thu", out, "phan con lai cua thong bao phai doc duoc")


class RedactFileTests(unittest.TestCase):

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_a_text_file_is_rewritten_in_place(self):
        p = self.dir / "recording.network"
        p.write_text(f'{{"headers":[{{"name":"authorization","value":"Bearer {JWT}"}}]}}\n', encoding="utf-8")
        self.assertEqual(redact_file(p), 1)
        self.assertNotIn(JWT, p.read_text(encoding="utf-8"))

    def test_a_binary_file_is_left_alone(self):
        p = self.dir / "shot.png"
        p.write_bytes(b"\x89PNG\x00\x00" + JWT.encode())
        self.assertEqual(redact_file(p), 0)

    def test_text_members_of_a_trace_archive_are_rewritten(self):
        p = self.dir / "trace.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("test.trace", f'{{"value":"Bearer {JWT}"}}')
            z.writestr("resources/a.json", json.dumps({"accessToken": JWT}))
            z.writestr("resources/b.png", b"\x89PNG\x00binary")
        self.assertEqual(redact_file(p), 2)
        with zipfile.ZipFile(p) as z:
            self.assertNotIn(JWT, z.read("test.trace").decode())
            self.assertNotIn(JWT, z.read("resources/a.json").decode())
            self.assertEqual(z.read("resources/b.png"), b"\x89PNG\x00binary")

    def test_tree_reports_counts_only(self):
        (self.dir / "sub").mkdir()
        (self.dir / "sub" / "a.network").write_text(f"Bearer {JWT}\n", encoding="utf-8")
        (self.dir / "clean.json").write_text('{"so_du": 88200}', encoding="utf-8")
        out = redact_tree(self.dir)
        self.assertEqual(out, {"files": 1, "lines": 1})
        self.assertNotIn("value", json.dumps(out), "ket qua chi mang con so, khong mang gia tri")


if __name__ == "__main__":
    unittest.main()
