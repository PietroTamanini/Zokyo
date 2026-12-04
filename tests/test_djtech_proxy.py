"""Proxy request bounds and upstream failures without external HTTP calls."""
import importlib.util
import io
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def proxy():
    spec = importlib.util.spec_from_file_location("djtech_proxy", Path(__file__).resolve().parents[1] / "dj-tech/server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def handler(proxy, path="/api/public/os-consulta", headers=None):
    instance = object.__new__(proxy.Handler)
    instance.path = path
    instance.headers = headers or {}
    instance.rfile = io.BytesIO(b"{}")
    instance.wfile = io.BytesIO()
    for name in ("send_error", "send_response", "send_header", "end_headers"):
        setattr(instance, name, MagicMock())
    return instance


@pytest.mark.parametrize("path,status", [("/api/public/os-consulta", 204), ("/api/public/contact", 405)])
def test_options(proxy, path, status):
    instance = handler(proxy, path)
    instance.do_OPTIONS()
    (instance.send_response if status == 204 else instance.send_error).assert_called_once_with(status)


@pytest.mark.parametrize("length,status", [("invalid", 400), ("-1", 400), ("4097", 413)])
def test_rejects_invalid_body_length(proxy, monkeypatch, length, status):
    open_url = MagicMock()
    monkeypatch.setattr(proxy.urllib.request, "urlopen", open_url)
    instance = handler(proxy, headers={"Content-Length": length})
    instance.do_POST()
    instance.send_error.assert_called_once_with(status)
    open_url.assert_not_called()


def test_incomplete_body_is_not_forwarded(proxy, monkeypatch):
    open_url = MagicMock()
    monkeypatch.setattr(proxy.urllib.request, "urlopen", open_url)
    instance = handler(proxy, headers={"Content-Length": "3"})
    instance.do_POST()
    instance.send_error.assert_called_once_with(400)
    open_url.assert_not_called()


@pytest.mark.parametrize("path", ["/api/private", "/api/public/contact"])
def test_non_lookup_path_rejected(proxy, path):
    instance = handler(proxy, path)
    instance.do_POST()
    instance.send_error.assert_called_once_with(404)


@pytest.mark.parametrize("method", ["do_GET", "do_HEAD"])
def test_static_requests_hide_server_source(proxy, method):
    instance = handler(proxy, "/server.py")
    instance.directory = str(proxy.SITE_ROOT)
    getattr(instance, method)()
    instance.send_error.assert_called_once_with(404)


@pytest.mark.parametrize("failure", [None, "http", "network"])
def test_upstream_success_and_errors(proxy, monkeypatch, failure):
    open_url = MagicMock()
    headers = {"Content-Type": "application/json", "Connection": "close", "Transfer-Encoding": "chunked", "Content-Length": "999"}
    if failure == "http":
        open_url.side_effect = urllib.error.HTTPError("http://example.test", 422, "invalid", headers, io.BytesIO(b"error"))
    elif failure == "network":
        open_url.side_effect = urllib.error.URLError("offline")
    else:
        response = open_url.return_value.__enter__.return_value
        response.status = 201
        response.headers = headers
        response.read.return_value = b"ok"
    monkeypatch.setattr(proxy.urllib.request, "urlopen", open_url)
    instance = handler(proxy, headers={"Content-Length": "2", "Origin": "https://example.test"})
    instance.do_POST()
    if failure == "network":
        instance.send_error.assert_called_once_with(502)
    else:
        instance.send_response.assert_called_once_with(422 if failure else 201)
        assert instance.wfile.getvalue() == (b"error" if failure else b"ok")
        sent = dict(call.args for call in instance.send_header.call_args_list)
        assert "Connection" not in sent
        assert "Transfer-Encoding" not in sent
        assert sent["Content-Length"] == ("5" if failure else "2")
    assert open_url.call_args.kwargs["timeout"] == 10


def test_oversized_upstream_body_is_not_forwarded(proxy, monkeypatch):
    open_url = MagicMock()
    response = open_url.return_value.__enter__.return_value
    response.read.return_value = b"x" * (proxy.MAX_RESPONSE_BYTES + 1)
    monkeypatch.setattr(proxy.urllib.request, "urlopen", open_url)
    instance = handler(proxy, headers={"Content-Length": "2"})
    instance.do_POST()
    response.read.assert_called_once_with(proxy.MAX_RESPONSE_BYTES + 1)
    instance.send_error.assert_called_once_with(502)
    assert not instance.wfile.getvalue()
