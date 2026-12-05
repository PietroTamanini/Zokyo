import os
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PANEL_API = os.environ.get("PANEL_API", "http://127.0.0.1:8000").rstrip("/")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5500"))
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_REQUEST_BYTES = 4 * 1024
SITE_ROOT = Path(__file__).resolve().parent
OS_LOOKUP_PATH = "/api/public/os-consulta"


class Handler(SimpleHTTPRequestHandler):
    timeout = 10

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_ROOT), **kwargs)

    def log_request(self, code="-", size="-"):
        method = self.command if self.command in {"GET", "HEAD", "POST", "OPTIONS"} else "OTHER"
        super().log_message("method=%s status=%s bytes=%s", method, code, size)

    def log_error(self, format, *args):
        # The standard server includes raw request text in some parser errors.
        # log_request records the resulting HTTP status.
        pass

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if getattr(self, "path", "").startswith("/api/public/"):
            self.send_header("Cache-Control", "no-store, private")
        super().end_headers()

    def send_head(self):
        target = Path(self.translate_path(self.path)).resolve()
        if target.is_relative_to(SITE_ROOT):
            relative = target.relative_to(SITE_ROOT)
            if relative.as_posix() in {".", "index.html", "os", "os/index.html", "robots.txt", "sitemap.xml"} or (
                len(relative.parts) > 1
                and relative.parts[0] in {"assets", "css", "img", "js"}
                and not any(part.startswith(".") for part in relative.parts)
                and target.is_file()
            ):
                return super().send_head()
        self.send_error(404)
        return None

    def do_OPTIONS(self):
        if self.path == OS_LOOKUP_PATH:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin", "*"))
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.end_headers()
            return
        self.send_error(405)

    def do_POST(self):
        if self.path != OS_LOOKUP_PATH:
            self.send_error(404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            self.send_error(400)
            return
        if length < 0:
            self.send_error(400)
            return
        if length > MAX_REQUEST_BYTES:
            self.send_error(413)
            return
        body = self.rfile.read(length)
        if len(body) != length:
            self.send_error(400)
            return
        request = urllib.request.Request(
            PANEL_API + OS_LOOKUP_PATH,
            data=body,
            headers={
                "Content-Type": self.headers.get("Content-Type", "application/json"),
                "Origin": self.headers.get("Origin", "http://127.0.0.1:5500"),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
                status, headers = response.status, response.headers
        except urllib.error.HTTPError as error:
            with error:
                try:
                    body = error.read(MAX_RESPONSE_BYTES + 1)
                except OSError:
                    self.send_error(502)
                    return
                status, headers = error.code, error.headers
        except OSError:
            self.send_error(502)
            return
        if len(body) > MAX_RESPONSE_BYTES:
            self.send_error(502)
            return
        self._copy_response(status, headers, body)

    def _copy_response(self, status, headers, body):
        self.send_response(status)
        for key, value in headers.items():
            if key.lower() in {
                "connection", "content-length", "transfer-encoding", "x-content-type-options",
                "cache-control", "expires", "surrogate-control", "cdn-cache-control", "cloudflare-cdn-cache-control",
            }:
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
