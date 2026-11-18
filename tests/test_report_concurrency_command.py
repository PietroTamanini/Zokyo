"""Command contract on SQLite; real row-locking concurrency remains in MariaDB CI."""
import runpy

import pytest

from app import create_app
from app.extensions import db
from app.models import Organization
from app.models.laudo import LaudoCounter
from scripts import test_laudo_concurrency as command


@pytest.fixture
def setup(monkeypatch):
    app = create_app("development")
    app.config.update(TESTING=True)
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Existing", slug="existing-report-test"))
        db.session.add(LaudoCounter(organization_id=1, ano=2099, proximo_numero=45))
        db.session.commit()
    monkeypatch.setattr(command, "create_app", lambda *_: app)
    monkeypatch.setattr(command, "WORKERS", 1)
    monkeypatch.setattr(command, "RESERVATIONS", 3)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.mark.parametrize("failure", [None, "duplicate", "provider"])
def test_command_preserves_existing_counters_and_cleans_own_records(setup, monkeypatch, capsys, failure):
    if failure == "duplicate":
        monkeypatch.setattr(command, "gerar_numero_laudo", lambda *_: ("LAU-2099-000001", 2099))
    elif failure == "provider":
        def fail(*_):
            raise RuntimeError("allocation failed")
        monkeypatch.setattr(command, "gerar_numero_laudo", fail)
    if failure:
        with pytest.raises(SystemExit if failure == "duplicate" else RuntimeError):
            command.main()
    else:
        command.main()
        assert "3 numeros unicos" in capsys.readouterr().out
    with setup.app_context():
        assert Organization.query.count() == 1
        assert LaudoCounter.query.one().proximo_numero == 45


@pytest.mark.parametrize("name,value", [("WORKERS", 0), ("WORKERS", 65), ("RESERVATIONS", 0), ("RESERVATIONS", 10001), ("TEST_YEAR", 1999), ("TEST_YEAR", 10000)])
def test_command_rejects_unsafe_parameters(setup, monkeypatch, name, value):
    monkeypatch.setattr(command, name, value)
    with pytest.raises(SystemExit, match="limites"):
        command.main()
    with setup.app_context():
        assert Organization.query.count() == 1
        assert LaudoCounter.query.one().proximo_numero == 45


def test_script_entrypoint_uses_disposable_organization(setup, monkeypatch):
    import app
    monkeypatch.setattr(app, "create_app", lambda *_: setup)
    monkeypatch.setenv("LAUDO_CONCURRENCY_WORKERS", "1")
    monkeypatch.setenv("LAUDO_CONCURRENCY_RESERVATIONS", "2")
    runpy.run_path(command.__file__, run_name="__main__")
    with setup.app_context():
        assert Organization.query.count() == 1
        assert LaudoCounter.query.one().proximo_numero == 45
