from __future__ import annotations

import http.client
import importlib.util
import io
import json
import runpy
import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import pytest

SERVER_PATH = Path(__file__).resolve().parents[1] / "respawn-tech" / "server.py"
SPEC = importlib.util.spec_from_file_location("respawn_site_server", SERVER_PATH)
server_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server_module)


@contextmanager
def running_site_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), server_module.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request(port, method, path, *, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        connection.close()


def test_static_site_allowlist_and_api_method_guard():
    with running_site_server() as port:
        status, _, _ = request(port, "GET", "/")
        assert status == 200
        assert request(port, "GET", "/api/public/os-consulta")[0] == 405
        assert request(port, "GET", "/server.py")[0] == 404
        assert request(port, "GET", "/css/")[0] == 404
        assert request(port, "HEAD", "/assets/js/os-consulta.js")[0] == 200


def test_static_site_rejects_directory_listing_and_external_symlink(tmp_path, monkeypatch):
    root = tmp_path / "site"
    assets = root / "assets"
    assets.mkdir(parents=True)
    outside = tmp_path / "private.txt"
    outside.write_text("private fixture", encoding="utf-8")
    (assets / "outside.txt").symlink_to(outside)
    monkeypatch.setattr(server_module, "ROOT", root)
    with running_site_server() as port:
        assert request(port, "GET", "/")[0] == 404
        assert request(port, "HEAD", "/assets/outside.txt")[0] == 404


def test_incomplete_request_is_rejected_before_forwarding(monkeypatch):
    handler = object.__new__(server_module.Handler)
    handler.path = server_module.ENDPOINT
    handler.headers = {"Content-Length": "3"}
    handler.rfile = io.BytesIO(b"{}")
    handler._json = Mock()
    upstream = Mock()
    monkeypatch.setattr(server_module, "urlopen", upstream)
    handler.do_POST()
    assert handler._json.call_args.args[0] == 400
    upstream.assert_not_called()


def test_oversized_upstream_response_returns_502(monkeypatch):
    upstream = Mock()
    upstream.__enter__ = Mock(return_value=upstream)
    upstream.__exit__ = Mock(return_value=False)
    upstream.read.return_value = b"x" * (server_module.MAX_RESPONSE_BYTES + 1)
    monkeypatch.setattr(server_module, "urlopen", Mock(return_value=upstream))
    body = b'{"numero":"12","documento":"52998224725"}'
    with running_site_server() as port:
        assert request(port, "POST", server_module.ENDPOINT, body=body)[0] == 502


@pytest.mark.parametrize(
    "path,body,headers",
    [
        ("/other", b"{}", {"Content-Length": "2"}),
        (server_module.ENDPOINT, b"", {"Content-Length": "not-a-number"}),
        (server_module.ENDPOINT, b"", {"Content-Length": "0"}),
        (server_module.ENDPOINT, b"", {"Content-Length": "4097"}),
        (server_module.ENDPOINT, b"{", {"Content-Length": "1"}),
        (server_module.ENDPOINT, b"[]", {"Content-Length": "2"}),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": 1, "documento": "52998224725"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "١", "documento": "52998224725"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "abc", "documento": "52998224725"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "1" * 21, "documento": "52998224725"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "1" * 11, "documento": "52998224725"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "1", "documento": "123"}).encode(),
            {},
        ),
        (
            server_module.ENDPOINT,
            json.dumps({"numero": "123", "documento": "12345678901x"}).encode(),
            {},
        ),
    ],
)
def test_post_rejects_invalid_route_length_and_payload(path, body, headers):
    with running_site_server() as port:
        status, payload, response_headers = request(port, "POST", path, body=body, headers=headers)
    assert status in (400, 404)
    assert response_headers["X-Content-Type-Options"] == "nosniff"
    assert json.loads(payload)["status"] is False


def test_post_forwards_synthetic_query_with_pinned_tenant_headers():
    upstream = Mock(status=200)
    upstream.read.return_value = b'{"status":true,"os":{"numero":"123"}}'
    upstream.__enter__ = Mock(return_value=upstream)
    upstream.__exit__ = Mock(return_value=False)
    body = json.dumps({"numero": "123", "documento": "52998224725"}).encode()
    with patch.object(server_module, "urlopen", return_value=upstream) as open_mock:
        with running_site_server() as port:
            status, payload, response_headers = request(
                port,
                "POST",
                server_module.ENDPOINT,
                body=body,
                headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
            )

    assert status == 200
    assert json.loads(payload)["os"]["numero"] == "123"
    assert response_headers["Cache-Control"] == "no-store"
    forwarded, = open_mock.call_args.args
    assert forwarded.get_header("Host") == "respawntech.tamanini.dev.br"
    assert forwarded.get_header("Origin") == server_module.SITE_ORIGIN
    assert open_mock.call_args.kwargs["timeout"] == 10


@pytest.mark.parametrize("panel_api", ["file:///etc/passwd", "https://", "http://[invalid"])
def test_proxy_rejects_non_http_or_malformed_panel_api(panel_api):
    body = json.dumps({"numero": "123", "documento": "52998224725"}).encode()
    with patch.object(server_module, "PANEL_API", panel_api), patch.object(server_module, "urlopen") as open_mock:
        with running_site_server() as port:
            status, payload, _ = request(
                port,
                "POST",
                server_module.ENDPOINT,
                body=body,
                headers={"Content-Length": str(len(body))},
            )
    assert status == 502
    assert json.loads(payload)["status"] is False
    open_mock.assert_not_called()


def test_post_accepts_cnpj_and_exact_maximum_request_length():
    upstream = Mock(status=200)
    upstream.read.return_value = b'{"status":true}'
    upstream.__enter__ = Mock(return_value=upstream)
    upstream.__exit__ = Mock(return_value=False)
    body = json.dumps({"numero": "123", "documento": "11222333000181"}).encode()
    body = body + (b" " * (4096 - len(body)))
    with patch.object(server_module, "urlopen", return_value=upstream):
        with running_site_server() as port:
            status, payload, _ = request(
                port,
                "POST",
                server_module.ENDPOINT,
                body=body,
                headers={"Content-Length": "4096"},
            )
    assert status == 200
    assert json.loads(payload)["status"] is True


@pytest.mark.parametrize("status,expected", [(404, 404), (503, 502)])
def test_upstream_http_errors_have_controlled_responses(status, expected):
    error = HTTPError(server_module.PANEL_API, status, "upstream", {}, io.BytesIO(b""))
    body = json.dumps({"numero": "123", "documento": "52998224725"}).encode()
    with patch.object(server_module, "urlopen", side_effect=error):
        with running_site_server() as port:
            response_status, payload, _ = request(
                port,
                "POST",
                server_module.ENDPOINT,
                body=body,
                headers={"Content-Length": str(len(body))},
            )
    assert response_status == expected
    assert json.loads(payload)["status"] is False


@pytest.mark.parametrize("failure", [URLError("offline"), TimeoutError("slow"), OSError("offline"), ValueError("bad JSON")])
def test_upstream_network_and_json_errors_return_502(failure):
    body = json.dumps({"numero": "123", "documento": "52998224725"}).encode()
    with patch.object(server_module, "urlopen", side_effect=failure):
        with running_site_server() as port:
            status, payload, _ = request(
                port,
                "POST",
                server_module.ENDPOINT,
                body=body,
                headers={"Content-Length": str(len(body))},
            )
    assert status == 502
    assert json.loads(payload)["status"] is False


def test_script_entrypoint_constructs_and_starts_http_server(monkeypatch):
    fake_server = Mock()
    monkeypatch.setenv("HOST", "127.0.0.1")
    monkeypatch.setenv("PORT", "6123")
    with patch("http.server.ThreadingHTTPServer", return_value=fake_server) as server_factory:
        runpy.run_path(str(SERVER_PATH), run_name="__main__")

    assert server_factory.call_args.args[0] == ("127.0.0.1", 6123)
    fake_server.serve_forever.assert_called_once()
