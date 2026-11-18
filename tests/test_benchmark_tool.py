"""Synthetic benchmark data and measured responses in an in-memory database."""
from unittest.mock import Mock

import pytest

from app import create_app
from app.extensions import db
from app.models import Cliente, OrdemServico, Peca, Transacao
from scripts import benchmark_performance as benchmark


@pytest.fixture
def app():
    app = create_app("development")
    app.config.update(TESTING=True)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_population_is_idempotent_and_orders_keep_customer_scope(app):
    organization, user = benchmark.ensure_base()
    assert benchmark.ensure_base()[0].id == organization.id
    benchmark.populate(organization, user, clients=2, parts=2, orders=501, transactions=501)
    benchmark.populate(organization, user, clients=2, parts=2, orders=501, transactions=501)
    assert Cliente.query.count() == 2
    assert Peca.query.count() == 2
    assert OrdemServico.query.count() == 501
    assert Transacao.query.count() == 501
    assert OrdemServico.query.filter_by(status="entregue").first().baixada_em is not None
    assert {order.cliente.organization_id for order in OrdemServico.query.all()} == {organization.id}
    assert Transacao.query.filter_by(tipo="despesa").first().os_id is None


def test_login_and_measure_real_authenticated_response(app):
    _, user = benchmark.ensure_base()
    client = app.test_client()
    benchmark.login_session(client, user)
    row = benchmark.measure(client, "/clientes", 2)
    assert row["status"] == 200
    assert row["bytes"] > 0
    assert 0 <= row["min_ms"] <= row["avg_ms"] <= row["max_ms"]


def test_main_reports_all_targets(app, monkeypatch, capsys):
    import sys
    monkeypatch.setattr(benchmark, "create_app", lambda *_: app)
    monkeypatch.setattr(sys, "argv", ["benchmark", "--clients", "1", "--parts", "1", "--orders", "1", "--transactions", "1", "--rounds", "1"])
    benchmark.main()
    rows = capsys.readouterr().out.splitlines()
    assert rows[0] == "path,status,avg_ms,p95_ms,min_ms,max_ms,bytes"
    assert len(rows) == 10
    assert all(",200," in row for row in rows[1:])


def test_benchmark_refuses_production_before_creating_app(monkeypatch):
    import sys
    monkeypatch.setattr(sys, "argv", ["benchmark"])
    monkeypatch.setenv("FLASK_ENV", "production")
    create = Mock()
    monkeypatch.setattr(benchmark, "create_app", create)
    with pytest.raises(SystemExit):
        benchmark.main()
    create.assert_not_called()
