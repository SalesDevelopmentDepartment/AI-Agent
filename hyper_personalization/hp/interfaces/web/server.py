from __future__ import annotations

import json
import mimetypes
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from hp.application.explain_service import to_builtin
from hp.interfaces.web.platform import Platform

STATIC = (Path(__file__).resolve().parent / "static").resolve()
LOCAL = frozenset({"127.0.0.1", "::1"})
WRITE_ROUTES = frozenset({"governance"})
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".woff2": "font/woff2"}


def resolve_static(rel: str) -> Path | None:
    p = (STATIC / rel).resolve()
    if STATIC not in p.parents or not p.is_file():
        return None
    return p


def make_handler(platform: Platform, editors: frozenset = frozenset()):
    fixed = frozenset(editors)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(to_builtin(obj), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _can_edit(self) -> bool:
            return self.client_address[0] in (LOCAL | fixed | platform.editors())

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def _api(self, method: str, path: str, query: dict) -> None:
            try:
                parts = [p for p in path.split("/") if p][1:]
                if parts == ["platform"]:
                    return self._json({**platform.info(), "viewer": {"can_edit": self._can_edit()}})
                if len(parts) == 2 and parts[0] == "sim" and platform.sim is not None:
                    return self._json(platform.sim.handle(method, parts[1], query))
                if parts[:1] == ["docs"] and method == "GET":
                    return self._json(platform.doc(parts[1:]))
                if len(parts) >= 3 and parts[0] == "engines":
                    app = platform.engine(parts[1])
                    if method == "POST" and "/".join(parts[2:]) in WRITE_ROUTES and not self._can_edit():
                        return self._json({"error": "Perubahan hanya dapat disimpan dari komputer server. Simulasi tetap dapat dijalankan."}, 403)
                    body = {**self._body(), "author": platform.author_for(self.client_address[0])} if method == "POST" else {}
                    return self._json(app.handle(method, "/".join(parts[2:]), query, body))
                raise FileNotFoundError(path)
            except FileNotFoundError as e:
                self._json({"error": f"Tidak ditemukan: {e}"}, 404)
            except (ValueError, KeyError) as e:
                self._json({"error": str(e)}, 400)
            except RuntimeError as e:
                self._json({"error": str(e)}, 409)
            except Exception as e:
                self._json({"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}, 500)

        def _static(self, path: str) -> None:
            rel = path.lstrip("/")
            p = resolve_static(rel[len("static/"):]) if rel.startswith("static/") else resolve_static("index.html")
            if p is None:
                return self._send(404, b"not found", "text/plain")
            ctype = TYPES.get(p.suffix) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            self._send(200, p.read_bytes(), f"{ctype}; charset=utf-8")

        def do_GET(self):
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                return self._api("GET", u.path, parse_qs(u.query))
            self._static(u.path)

        def do_POST(self):
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                return self._api("POST", u.path, parse_qs(u.query))
            self._json({"error": "route tidak dikenal"}, 404)

    return Handler


def serve(platform: Platform, host: str, port: int, editors: frozenset = frozenset()) -> None:
    platform.start()
    httpd = ThreadingHTTPServer((host, port), make_handler(platform, editors))
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"Platform berjalan di http://{shown}:{port}  (Ctrl+C untuk berhenti)")
    if host in ("0.0.0.0", "::"):
        print("Terbuka untuk jaringan lokal; perubahan governance hanya dari komputer ini" + (f" dan {', '.join(sorted(editors))}" if editors else ""))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
