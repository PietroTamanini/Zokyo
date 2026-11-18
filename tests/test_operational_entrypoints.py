"""Load reporting and worker startup contracts, using only local fakes."""
import importlib.util
import runpy
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from scripts import load_test


@pytest.mark.parametrize("failure", [False, True])
def test_load_request_records_transport_failure(monkeypatch, failure):
    request = MagicMock()
    if failure:
        request.side_effect = OSError("offline")
    else:
        request.return_value.__enter__.return_value.status = 204
    monkeypatch.setattr(load_test.urllib.request, "urlopen", request)
    monkeypatch.setattr(load_test.time, "perf_counter", MagicMock(side_effect=[1, 1.025]))
    status, elapsed = load_test.request_once("http://example.test", 2)
    assert status == (0 if failure else 204)
    assert elapsed == pytest.approx(25)


@pytest.mark.parametrize("count", [0, 4])
def test_load_aggregation_and_empty_run(monkeypatch, count):
    monkeypatch.setattr(load_test, "request_once", lambda *_: (503, 20))
    result = load_test.run_load("http://example.test", count, 2, 1)
    assert result["requests"] == count
    assert result["errors"] == count
    assert result["error_rate"] == 1
    assert result["p95_ms"] == (20 if count else 0)
    assert result["max_ms"] == (20 if count else 0)


@pytest.mark.parametrize("errors,p95,expected", [(0, 50, 0), (0.1, 50, 1), (0, 2000, 1)])
def test_load_command_thresholds(monkeypatch, capsys, errors, p95, expected):
    monkeypatch.setattr(sys, "argv", ["load_test"])
    monkeypatch.setattr(load_test, "run_load", lambda *_: dict(requests=200, errors=0, error_rate=errors, mean_ms=10, p95_ms=p95, max_ms=p95))
    assert load_test.main() == expected
    assert "requests=200" in capsys.readouterr().out


@pytest.mark.parametrize("argument", ["--requests", "--concurrency"])
def test_load_cli_rejects_unsafe_counts(monkeypatch, argument):
    monkeypatch.setattr(sys, "argv", ["load_test", argument, "0"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(load_test.__file__, run_name="__main__")
    assert error.value.code == 2


@pytest.mark.parametrize("fails", [False, True])
def test_gunicorn_worker_disposes_inherited_pool(monkeypatch, fails):
    from app import extensions
    spec = importlib.util.spec_from_file_location("gunicorn_config_test", Path(__file__).resolve().parents[1] / "gunicorn.conf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = MagicMock()
    if fails:
        engine.dispose.side_effect = RuntimeError("unavailable")
    monkeypatch.setattr(extensions, "db", SimpleNamespace(engine=engine))
    worker = SimpleNamespace(pid=42, app=SimpleNamespace(wsgi=lambda: SimpleNamespace(app_context=nullcontext)))
    server = SimpleNamespace(log=MagicMock())
    module.post_fork(server, worker)
    engine.dispose.assert_called_once()
    (server.log.warning if fails else server.log.info).assert_called_once()
