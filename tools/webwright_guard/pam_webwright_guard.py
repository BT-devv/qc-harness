"""Shim fail-closed cho Playwright — lop 3 cua webwright-guard.

Script do agent sinh ra KHONG can biet gi ve guard. Shim nay duoc nap tu dong
(sitecustomize.py canh ben, launcher dat PYTHONPATH) va vong lai Playwright:

  1. launch() / launch_persistent_context() bi EP proxy = $PAM_WW_PROXY.
     Khong co bien do => nem loi, khong mo trinh duyet (fail-closed).
  2. new_context() / new_page() gan route('**/*') chan moi request toi host
     khong thuoc allowlist — cho thong bao tieng Viet ro rang thay vi loi mang.
  3. Voi chromium them --proxy-server + --host-resolver-rules (lop phu; Firefox
     khong co co nay, xem allowlist_proxy.py).

Han che da biet: chay script truc tiep bang `python final_script.py` MA KHONG qua
launcher thi shim khong duoc nap. Vi vay moi script sinh ra bat buoc mo dau bang
    import pam_webwright_guard  # bat buoc — chay qua scripts/webwright-launcher.sh
de script tu chet (ImportError) khi chay ngoai launcher. Test
tests/test_webwright_prodguard.py kiem dong nay tren moi final_script.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prodguard  # noqa: E402

_ENV_PROXY = "PAM_WW_PROXY"
_ENV_PROJECT = "PAM_WW_PROJECT"
_ENV_ENV = "PAM_WW_ENV"
_ENV_LOOPBACK = "PAM_WW_ALLOW_LOOPBACK"
_installed = False


class GuardNotArmed(RuntimeError):
    """Thieu cau hinh guard — khong mo trinh duyet."""


def _allowlist():
    project = os.environ.get(_ENV_PROJECT)
    env = os.environ.get(_ENV_ENV)
    if not project or not env:
        raise GuardNotArmed(
            "[WEBWRIGHT-GUARD] Thieu %s / %s. Chay qua scripts/webwright-launcher.sh."
            % (_ENV_PROJECT, _ENV_ENV)
        )
    return prodguard.load_allowlist(project, env)


def _proxy():
    server = os.environ.get(_ENV_PROXY)
    if not server:
        raise GuardNotArmed(
            "[WEBWRIGHT-GUARD] Thieu %s — proxy chan Production chua chay.\n"
            "  Khong mo trinh duyet. Chay qua scripts/webwright-launcher.sh." % _ENV_PROXY
        )
    return {"server": server}


def _blocked(url, allowlist):
    host = prodguard.host_of(url)
    if os.environ.get(_ENV_LOOPBACK) == "1" and host in ("127.0.0.1", "localhost", "::1"):
        return None
    kind = prodguard.classify_host(host, allowlist)
    return None if kind == prodguard.ALLOWED else kind


def _force(kwargs, browser_name):
    kwargs = dict(kwargs)
    kwargs["proxy"] = _proxy()
    if browser_name == "chromium":
        args = list(kwargs.get("args") or [])
        args = [a for a in args if not a.startswith(("--proxy-server", "--host-resolver-rules", "--proxy-bypass-list"))]
        args.append("--proxy-server=" + kwargs["proxy"]["server"])
        # Lop phu, chi Chromium: chan phan giai ten cho cac pattern suffix bieu dien duoc.
        args.append("--host-resolver-rules=MAP *.endpoint.example.com ~NOTFOUND,"
                    "MAP example.org ~NOTFOUND,MAP *.example.org ~NOTFOUND,"
                    "MAP *.app.delta.example.com ~NOTFOUND,MAP *.kappa.clinic.example.net ~NOTFOUND")
        kwargs["args"] = args
    if browser_name == "firefox":
        prefs = dict(kwargs.get("firefox_user_prefs") or {})
        prefs.setdefault("network.dns.disablePrefetch", True)
        prefs.setdefault("network.prefetch-next", False)
        prefs.setdefault("network.captive-portal-service.enabled", False)
        prefs.setdefault("toolkit.telemetry.enabled", False)
        prefs.setdefault("app.update.enabled", False)
        prefs.setdefault("network.proxy.allow_hijacking_localhost", True)
        kwargs["firefox_user_prefs"] = prefs
    return kwargs


def install():
    """Vong Playwright. Goi nhieu lan cung an toan."""
    global _installed
    if _installed:
        return True
    try:
        from playwright import sync_api, async_api
    except Exception:
        return False

    allowlist = _allowlist()

    # ---- sync ----
    def wrap_sync_launch(orig):
        def launch(self, **kwargs):
            browser = orig(self, **_force(kwargs, self.name))
            return browser
        return launch

    def wrap_sync_context(orig):
        def new_context(self, **kwargs):
            ctx = orig(self, **kwargs)
            _arm_sync(ctx, allowlist)
            return ctx
        return new_context

    def wrap_sync_page(orig):
        def new_page(self, **kwargs):
            page = orig(self, **kwargs)
            try:
                _arm_sync(page.context, allowlist)
            except Exception:
                pass
            return page
        return new_page

    sync_api.BrowserType.launch = wrap_sync_launch(sync_api.BrowserType.launch)
    sync_api.BrowserType.launch_persistent_context = wrap_sync_launch(
        sync_api.BrowserType.launch_persistent_context)
    sync_api.Browser.new_context = wrap_sync_context(sync_api.Browser.new_context)
    sync_api.Browser.new_page = wrap_sync_page(sync_api.Browser.new_page)

    # ---- async ----
    def wrap_async_launch(orig):
        async def launch(self, **kwargs):
            return await orig(self, **_force(kwargs, self.name))
        return launch

    def wrap_async_context(orig):
        async def new_context(self, **kwargs):
            ctx = await orig(self, **kwargs)
            await _arm_async(ctx, allowlist)
            return ctx
        return new_context

    def wrap_async_page(orig):
        async def new_page(self, **kwargs):
            page = await orig(self, **kwargs)
            try:
                await _arm_async(page.context, allowlist)
            except Exception:
                pass
            return page
        return new_page

    async_api.BrowserType.launch = wrap_async_launch(async_api.BrowserType.launch)
    async_api.BrowserType.launch_persistent_context = wrap_async_launch(
        async_api.BrowserType.launch_persistent_context)
    async_api.Browser.new_context = wrap_async_context(async_api.Browser.new_context)
    async_api.Browser.new_page = wrap_async_page(async_api.Browser.new_page)

    _installed = True
    return True


def _arm_sync(context, allowlist):
    if getattr(context, "_pam_ww_armed", False):
        return
    def handler(route, request):
        kind = _blocked(request.url, allowlist)
        if kind:
            sys.stderr.write("[WEBWRIGHT-GUARD] CHAN %s (%s): %s\n"
                             % (prodguard.host_of(request.url), kind, request.url))
            route.abort("blockedbyclient")
        else:
            route.continue_()
    context.route("**/*", handler)
    try:
        context._pam_ww_armed = True
    except Exception:
        pass


async def _arm_async(context, allowlist):
    if getattr(context, "_pam_ww_armed", False):
        return
    async def handler(route, request):
        kind = _blocked(request.url, allowlist)
        if kind:
            sys.stderr.write("[WEBWRIGHT-GUARD] CHAN %s (%s): %s\n"
                             % (prodguard.host_of(request.url), kind, request.url))
            await route.abort("blockedbyclient")
        else:
            await route.continue_()
    await context.route("**/*", handler)
    try:
        context._pam_ww_armed = True
    except Exception:
        pass


if os.environ.get("PAM_WW_GUARD_AUTOINSTALL", "1") == "1":
    install()
