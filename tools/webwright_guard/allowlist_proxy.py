"""Proxy allowlist cho Webwright — lop chan Production o TANG MANG.

Vi sao proxy chu khong phai --host-resolver-rules:
  1. --host-resolver-rules la co cua CHROMIUM. Skill chinh thuc cua CUAWright
     (skills/cuawright-web/SKILL.md) chay Playwright FIREFOX, nen co nay khong ton tai.
  2. Ngay tren Chromium, pattern cua HostResolverRules chi ho tro wildcard o DAU
     (*.endpoint.example.com). Khong bieu dien duoc P3 "moi host chua .cloud."
     cung khong bieu dien duoc P4-P5 "app.delta.example.com tru khi co nhan .dev./.stg.".
  => Proxy la lop duy nhat bieu dien du P1-P5 cua pam/org/environments.md.

Dac tinh:
  - Deny-by-default: chi host trong allowlist moi di duoc.
  - Quyet dinh theo TUNG request, nen redirect/iframe/XHR/anh giua chung cung bi chan
    (khong phai chi kiem start-url mot lan).
  - Chi bind 127.0.0.1. Khong ghi noi dung request/response, chi ghi quyet dinh.
  - Log JSONL vao $PAM_WW_LOG (neu dat) de lam bang chung test.

Chay:
  python allowlist_proxy.py --project alpha --env stg [--port 0] [--allow-loopback]
In ra dong "PAM_WW_PROXY=http://127.0.0.1:<port>" roi phuc vu cho tay bi dung.
"""
import argparse
import json
import os
import select
import socket
import socketserver
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prodguard  # noqa: E402

LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}
_log_lock = threading.Lock()


def _log(event):
    event["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    line = json.dumps(event, ensure_ascii=False)
    path = os.environ.get("PAM_WW_LOG")
    with _log_lock:
        sys.stderr.write("[webwright-guard] " + line + "\n")
        sys.stderr.flush()
        if path:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")


def decide(host, allowlist, allow_loopback=False):
    """Tra ve (ok, kind). kind la PROD / UNKNOWN / ALLOWED / LOOPBACK."""
    h = (host or "").strip().lower()
    if allow_loopback and h in LOOPBACK:
        return True, "LOOPBACK"
    kind = prodguard.classify_host(h, allowlist)
    return kind == prodguard.ALLOWED, kind


class Handler(socketserver.StreamRequestHandler):
    timeout = 30
    allowlist = ()
    allow_loopback = False

    def _deny(self, host, kind, method):
        _log({"decision": "DENY", "kind": kind, "method": method, "host": host})
        body = ("Chan boi webwright-guard: host '%s' = %s.\n"
                "Production cam tuyet doi; host la phai khai truoc.\n" % (host, kind))
        body_b = body.encode("utf-8")
        self.wfile.write(
            b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain; charset=utf-8\r\n"
            b"Content-Length: " + str(len(body_b)).encode() + b"\r\nConnection: close\r\n\r\n" + body_b
        )

    def handle(self):
        try:
            first = self.rfile.readline(65536)
        except Exception:
            return
        if not first:
            return
        try:
            method, target, _ = first.decode("latin-1").split(None, 2)
        except ValueError:
            return
        if method.upper() == "CONNECT":
            host = target.rsplit(":", 1)[0].strip("[]")
            port = int(target.rsplit(":", 1)[1]) if ":" in target else 443
            self._connect(host, port)
        else:
            self._plain(method, target, first)

    # --- CONNECT (https) ---
    def _connect(self, host, port):
        while True:  # bo qua header con lai
            line = self.rfile.readline(65536)
            if not line or line in (b"\r\n", b"\n"):
                break
        ok, kind = decide(host, self.allowlist, self.allow_loopback)
        if not ok:
            self._deny(host, kind, "CONNECT")
            return
        try:
            upstream = socket.create_connection((host, port), timeout=20)
        except Exception as exc:
            _log({"decision": "ERROR", "host": host, "method": "CONNECT", "error": type(exc).__name__})
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
            return
        _log({"decision": "ALLOW", "kind": kind, "method": "CONNECT", "host": host})
        self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        self.wfile.flush()
        self._tunnel(self.connection, upstream)

    def _tunnel(self, a, b):
        socks = [a, b]
        try:
            while True:
                r, _, x = select.select(socks, [], socks, 30)
                if x or not r:
                    break
                for s in r:
                    other = b if s is a else a
                    data = s.recv(65536)
                    if not data:
                        return
                    other.sendall(data)
        except Exception:
            return
        finally:
            for s in (a, b):
                try:
                    s.close()
                except Exception:
                    pass

    # --- HTTP tuyet doi (GET http://host/...) ---
    def _plain(self, method, target, first_line):
        from urllib.parse import urlsplit
        parts = urlsplit(target)
        host = (parts.hostname or "").lower()
        port = parts.port or 80
        ok, kind = decide(host, self.allowlist, self.allow_loopback)
        if not ok:
            self._deny(host, kind, method.upper())
            return
        headers = []
        while True:
            line = self.rfile.readline(65536)
            if not line or line in (b"\r\n", b"\n"):
                break
            headers.append(line)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        try:
            upstream = socket.create_connection((host, port), timeout=20)
        except Exception as exc:
            _log({"decision": "ERROR", "host": host, "method": method.upper(), "error": type(exc).__name__})
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
            return
        _log({"decision": "ALLOW", "kind": kind, "method": method.upper(), "host": host})
        req = ("%s %s HTTP/1.1\r\n" % (method, path)).encode("latin-1")
        upstream.sendall(req + b"".join(h for h in headers if not h.lower().startswith(b"proxy-")) + b"\r\n")
        self._tunnel(self.connection, upstream)


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(project, env, port=0, allow_loopback=False, hosts_config=None):
    allowlist = prodguard.load_allowlist(project, env, hosts_config)
    handler = type("BoundHandler", (Handler,), {
        "allowlist": tuple(allowlist),
        "allow_loopback": allow_loopback,
    })
    srv = Server(("127.0.0.1", port), handler)
    return srv, srv.server_address[1], allowlist


def main(argv=None):
    ap = argparse.ArgumentParser(description="Proxy allowlist chan Production cho Webwright")
    ap.add_argument("--project", required=True)
    ap.add_argument("--env", required=True, choices=["dev", "stg"])
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--allow-loopback", action="store_true",
                    help="CHI dung cho test offline voi server gia tren 127.0.0.1")
    ap.add_argument("--hosts-config", default=None)
    args = ap.parse_args(argv)
    srv, port, allowlist = serve(args.project, args.env, args.port,
                                 args.allow_loopback, args.hosts_config)
    print("PAM_WW_PROXY=http://127.0.0.1:%d" % port, flush=True)
    print("allowlist(%s/%s)=%s" % (args.project, args.env, ",".join(allowlist)), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
