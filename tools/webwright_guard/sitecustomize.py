"""Nap guard tu dong khi Python khoi dong (CPython import sitecustomize tu sys.path).

Launcher dat PYTHONPATH=<thu muc nay>, nen moi script Playwright chay qua launcher
deu bi vong truoc khi dong code dau tien cua script duoc thuc thi.

Luu y: python -I / -E bo qua PYTHONPATH => shim KHONG nap. Launcher khong bao gio
dung hai co do, va in ro trang thai guard truoc khi chay.
"""
try:
    import pam_webwright_guard  # noqa: F401
except Exception as exc:  # khong lam chet interpreter cho viec khong lien quan
    import os
    import sys
    if os.environ.get("PAM_WW_PROXY"):
        sys.stderr.write("[WEBWRIGHT-GUARD] khong nap duoc guard: %r\n" % (exc,))
