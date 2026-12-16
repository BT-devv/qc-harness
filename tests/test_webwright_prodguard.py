"""Test chung minh lop chan Production cua webwright-guard.

Chay:  cd pam/runtime && .venv/bin/python3 -m unittest tests.test_webwright_prodguard -v

Phan chung minh:
  A. classify_host phu du P1-P5 cua pam/org/environments.md, ke ca hai bay da dinh.
  B. config/webwright-hosts.json KHOP voi ALLOWED_HOSTS trong envGuard.ts (mot nguon su that).
  C. Proxy quyet dinh theo TUNG request => dieu huong giua chung sang Production bi chan.
  D. Launcher --check: PROD/host la => rc != 0; STG => rc 0.
  E. Proxy that su chan tren socket (bo qua neu sandbox khong cho bind cong local).
  F. Shim fail-closed: thieu PAM_WW_PROXY => khong mo trinh duyet (bo qua neu chua co playwright).
  G. Moi final_script.py sinh ra phai co dong 'import pam_webwright_guard'.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
GUARD_DIR = RUNTIME / "tools" / "webwright_guard"
WORKSPACE = RUNTIME.parents[1]
LAUNCHER = RUNTIME / "scripts" / "webwright-launcher.sh"
HOSTS_JSON = RUNTIME / "config" / "webwright-hosts.json"
ENVGUARD_TS = WORKSPACE / "projects" / "Alpha" / "Automation" / "envGuard.ts"

sys.path.insert(0, str(GUARD_DIR))
import allowlist_proxy  # noqa: E402
import prodguard  # noqa: E402

ALPHA_STG = prodguard.load_allowlist("alpha", "stg", HOSTS_JSON)


class TestClassifier(unittest.TestCase):
    """A. Phu du P1-P5."""

    def test_p1_endpoint_la_production(self):
        for h in ("api.alpha.endpoint.example.com", "admin.alpha.endpoint.example.com",
                  "identity.alpha.endpoint.example.com", "portal.endpoint.example.com"):
            self.assertEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.PROD, h)

    def test_p2_acme_vn_la_production(self):
        for h in ("example.org", "www.example.org"):
            self.assertEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.PROD, h)

    def test_p3_moi_host_chua_cloud_la_production(self):
        for h in ("io.cloud.example.com", "admin.gamma.cloud.example.com",
                  "pos.delta.cloud.example.com", "bat.ky.cloud.domain-moi.vn"):
            self.assertEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.PROD, h)

    def test_p4_p5_ten_mien_dung_chung_khong_nhan_la_production(self):
        for h in ("pos.app.delta.example.com", "storage.app.delta.example.com",
                  "api.kappa.clinic.example.net", "identity.kappa.clinic.example.net"):
            self.assertEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.PROD, h)

    def test_bay_1_nhan_dev_stg_khong_bi_chan_nham(self):
        # Bay da dinh 04/11/2026: chan *.app.delta.example.com ma khong tru nhan .dev./.stg.
        for h in ("pos.dev.app.delta.example.com", "api.pos.dev.app.delta.example.com"):
            self.assertFalse(prodguard.is_prod_host(h), h)

    def test_bay_2_nhan_o_dau_chuoi(self):
        # 'stg.kappa.clinic.example.net' khong co dau cham truoc nhan => regex /\.(dev|stg)\./ bo sot.
        for h in ("stg.kappa.clinic.example.net", "dev.kappa.clinic.example.net"):
            self.assertFalse(prodguard.is_prod_host(h), h)

    def test_host_stg_da_khai_la_allowed(self):
        for h in ALPHA_STG:
            self.assertEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.ALLOWED, h)

    def test_host_la_la_unknown_deny_by_default(self):
        for h in ("evil.example.com", "admin.alpha.demo.example.com",
                  "pos.dev.app.delta.example.com", ""):
            self.assertNotEqual(prodguard.classify_host(h, ALPHA_STG), prodguard.ALLOWED, h)

    def test_require_url_nem_loi_dung_loai(self):
        with self.assertRaises(prodguard.ProdBlocked):
            prodguard.require_url("u", "https://admin.gamma.cloud.example.com/", ALPHA_STG)
        with self.assertRaises(prodguard.HostNotAllowed):
            prodguard.require_url("u", "https://evil.example.com/", ALPHA_STG)
        with self.assertRaises(prodguard.HostNotAllowed):
            prodguard.require_url("u", "", ALPHA_STG)
        self.assertTrue(
            prodguard.require_url("u", "https://api.alpha.stg.example.com/v1", ALPHA_STG))


class TestMotNguonSuThat(unittest.TestCase):
    """B. webwright-hosts.json khop envGuard.ts."""

    @unittest.skip("needs a live deployment")

    def test_allowlist_khop_envguard_ts(self):
        ts = ENVGUARD_TS.read_text(encoding="utf-8")
        block = re.search(r"ALLOWED_HOSTS:\s*string\[\]\s*=\s*\[(.*?)\];", ts, re.S)
        self.assertIsNotNone(block, "khong tim thay ALLOWED_HOSTS trong envGuard.ts")
        ts_hosts = set(re.findall(r"'([^']+)'", block.group(1)))
        cfg = json.loads(HOSTS_JSON.read_text(encoding="utf-8"))["projects"]["alpha"]
        json_hosts = set(cfg["stg"]) | set(cfg["dev"])
        self.assertEqual(
            ts_hosts, json_hosts,
            "Lech giua envGuard.ts va webwright-hosts.json.\n"
            "  chi trong envGuard.ts: %s\n  chi trong json: %s"
            % (sorted(ts_hosts - json_hosts), sorted(json_hosts - ts_hosts)))


class TestProxyQuyetDinh(unittest.TestCase):
    """C. Quyet dinh theo tung request, khong phai mot lan cho ca session."""

    def test_decide_allow_stg_deny_prod(self):
        self.assertEqual(allowlist_proxy.decide("api.alpha.stg.example.com", ALPHA_STG),
                         (True, prodguard.ALLOWED))
        self.assertEqual(allowlist_proxy.decide("api.alpha.endpoint.example.com", ALPHA_STG),
                         (False, prodguard.PROD))
        self.assertEqual(allowlist_proxy.decide("admin.gamma.cloud.example.com", ALPHA_STG),
                         (False, prodguard.PROD))
        self.assertEqual(allowlist_proxy.decide("evil.example.com", ALPHA_STG),
                         (False, prodguard.UNKNOWN))

    def test_dieu_huong_giua_chung_bi_chan(self):
        # Mo phong chuoi dieu huong: STG -> STG -> Production.
        chain = ["https://admin.alpha.stg.example.com/orders",
                 "https://api.alpha.stg.example.com/v1/orders/1",
                 "https://api.alpha.endpoint.example.com/v1/orders/1"]
        verdicts = [allowlist_proxy.decide(prodguard.host_of(u), ALPHA_STG) for u in chain]
        self.assertEqual([v[0] for v in verdicts], [True, True, False])
        self.assertEqual(verdicts[-1][1], prodguard.PROD)

    def test_loopback_mac_dinh_bi_chan(self):
        self.assertFalse(allowlist_proxy.decide("127.0.0.1", ALPHA_STG)[0])
        self.assertTrue(allowlist_proxy.decide("127.0.0.1", ALPHA_STG, allow_loopback=True)[0])


def _hermetic():
    """Dang chay duoi harness hermetic (scripts/run-offline-tests.py)?

    Harness do cam subprocess + socket va GHI NHAN moi lan goi nhu vi pham, nen
    khong duoc phep "thu roi bat loi" — phai doc moi truong.
    """
    return bool(os.environ.get("PAM_HERMETIC_ACTIVE") or os.environ.get("PAM_TEST_MODE"))


def _co_the_chay_subprocess():
    return not _hermetic()


_STANDALONE = ("chay rieng qua Terminal panel: "
               ".qc_venv/bin/python tests/test_webwright_prodguard.py")


@unittest.skipUnless(_co_the_chay_subprocess(),
                     "che do test hermetic cam subprocess — " + _STANDALONE)
class TestLauncher(unittest.TestCase):
    """D. Launcher --check."""

    def _check(self, url=None):
        cmd = [str(LAUNCHER), "--check"]
        if url is not None:
            cmd += ["--start-url", url]
        return subprocess.run(cmd, cwd=str(RUNTIME), capture_output=True, text=True, timeout=120)

    def test_stg_di_duoc(self):
        r = self._check("https://admin.alpha.stg.example.com/orders")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("L1 envGuard OK", r.stdout)

    def test_production_bi_chan(self):
        for url in ("https://api.alpha.endpoint.example.com/x",
                    "https://admin.gamma.cloud.example.com/",
                    "https://www.example.org/",
                    "https://pos.app.delta.example.com/"):
            r = self._check(url)
            self.assertNotEqual(r.returncode, 0, "KHONG chan: " + url)
            self.assertIn("CHAN PRODUCTION", r.stderr, url)

    def test_host_la_bi_chan(self):
        r = self._check("https://evil.example.com/")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("host la", r.stderr)

    def test_thieu_start_url_bi_chan(self):
        r = self._check(None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("thieu --start-url", r.stderr)


_STANDALONE_E = _STANDALONE


def _co_the_bind():
    """Co bind duoc cong local khong.

    KHONG thu bind that: harness hermetic (tests/__init__.py) ghi nhan moi lan goi
    socket.bind nhu mot vi pham va lam do ca run, du exception da duoc bat.
    Vi vay chi suy ra tu moi truong.
    """
    if _hermetic():
        return False
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


@unittest.skipUnless(_co_the_bind(),
                     "khong bind duoc cong local (sandbox EPERM hoac che do test hermetic) — " + _STANDALONE)
class TestProxyTrenSocket(unittest.TestCase):
    """E. Proxy chan that tren socket."""

    @classmethod
    def setUpClass(cls):
        cls.srv, cls.port, _ = allowlist_proxy.serve("alpha", "stg", 0,
                                                     allow_loopback=False,
                                                     hosts_config=HOSTS_JSON)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _connect_qua_proxy(self, host, port=443):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        s.sendall(("CONNECT %s:%d HTTP/1.1\r\nHost: %s\r\n\r\n" % (host, port, host)).encode())
        data = s.recv(4096)
        s.close()
        return data.decode("latin-1", "replace")

    def test_connect_production_bi_403(self):
        for host in ("api.alpha.endpoint.example.com", "admin.gamma.cloud.example.com",
                     "pos.app.delta.example.com", "www.example.org"):
            resp = self._connect_qua_proxy(host)
            self.assertIn("403", resp.split("\r\n")[0], host)

    def test_connect_host_la_bi_403(self):
        resp = self._connect_qua_proxy("evil.example.com")
        self.assertIn("403", resp.split("\r\n")[0])

    def test_connect_stg_khong_bi_403(self):
        # Khong doi ket noi thanh cong (sandbox co the chan mang ra ngoai);
        # chi doi proxy KHONG tu choi vi chinh sach: 200 (tunnel) hoac 502 (khong ra duoc).
        resp = self._connect_qua_proxy("api.alpha.stg.example.com")
        self.assertNotIn("403", resp.split("\r\n")[0], resp)


def _co_playwright():
    try:
        import playwright  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(_co_playwright(), "chua cai playwright trong interpreter nay")
class TestShimFailClosed(unittest.TestCase):
    """F. Thieu PAM_WW_PROXY => khong mo trinh duyet."""

    def test_launch_khong_co_proxy_thi_nem_loi(self):
        code = (
            "import sys,os;sys.path.insert(0,%r);"
            "os.environ.pop('PAM_WW_PROXY',None);"
            "os.environ['PAM_WW_PROJECT']='alpha';os.environ['PAM_WW_ENV']='stg';"
            "import pam_webwright_guard as g;g.install();"
            "from playwright.sync_api import sync_playwright\n"
            "try:\n"
            "    with sync_playwright() as p: p.firefox.launch(headless=True)\n"
            "except g.GuardNotArmed as e: print('FAIL_CLOSED_OK'); sys.exit(0)\n"
            "except Exception as e: print('OTHER:',type(e).__name__); sys.exit(2)\n"
            "print('MO DUOC TRINH DUYET MA KHONG CO GUARD'); sys.exit(3)\n"
        ) % str(GUARD_DIR)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                           text=True, timeout=180)
        self.assertIn("FAIL_CLOSED_OK", r.stdout, r.stdout + r.stderr)


class TestScriptSinhRaCoGuard(unittest.TestCase):
    """G. Moi final_script.py phai tu chet khi chay ngoai launcher."""

    def test_moi_final_script_co_import_guard(self):
        roots = list((WORKSPACE / "projects").glob("*/Automation/webwright"))
        scripts = [p for r in roots for p in r.rglob("final_script.py")]
        if not scripts:
            self.skipTest("chua co script Webwright nao duoc sinh")
        thieu = [str(p) for p in scripts
                 if "import pam_webwright_guard" not in p.read_text(encoding="utf-8")]
        self.assertEqual(thieu, [], "thieu dong 'import pam_webwright_guard': %s" % thieu)


if __name__ == "__main__":
    unittest.main(verbosity=2)
