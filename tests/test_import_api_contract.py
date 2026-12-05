"""Import preview/confirmation and external fields are typed and tenant scoped."""
import io
from datetime import datetime

import pytest
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import Organization, Transacao


@pytest.fixture
def setup(tmp_path):
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    app.instance_path = str(tmp_path)
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="import-api-one"), Organization(id=2, nome="Two", slug="import-api-two")])
        db.session.commit()
    client = platform_client(app, "import-api-csrf")
    yield app, client, tmp_path
    with app.app_context():
        db.session.remove()
        db.drop_all()


def api(client, endpoint, payload):
    return client.post("/api/importacao/bancos/" + endpoint, json=payload, headers={"X-CSRFToken": "import-api-csrf"})


def source(tmp_path):
    path = tmp_path / "financeiro.csv"
    path.write_text("id,tipo,status,descricao,valor,data_vencimento\n1,despesa,pago,Expense,10.50,2026-01-02\n2,receita,pendente,Income,20.50,2026-01-03\n")
    return {"organization_id": 1, "database_path": str(path), "database_type": "csv", "profile": "financeiro", "charset": "utf-8"}


def test_preview_commit_and_logs_preserve_financial_classification_and_dates(setup):
    app, client, tmp_path = setup
    payload = source(tmp_path)
    assert api(client, "test", payload).status_code == 200
    assert api(client, "schema", payload).status_code == 200
    assert api(client, "mapping", payload).status_code == 200
    preview = api(client, "preview", payload)
    assert preview.status_code == 200
    assert preview.json["counts"]["financeiro"] == 2
    assert api(client, "commit", payload | {"organization_id": 2, "confirm": True}).status_code == 400
    response = api(client, "commit", payload | {"confirm": True})
    assert response.status_code == 200, response.json
    assert response.json["created"]["financeiro"] == 2
    with app.app_context():
        rows = Transacao.query.order_by(Transacao.id).all()
        assert [(row.tipo, row.status, float(row.valor)) for row in rows] == [("despesa", "pago", 10.5), ("receita", "pendente", 20.5)]
        assert [row.data_vencimento for row in rows] == [datetime(2026, 1, 2), datetime(2026, 1, 3)]
        assert {row.organization_id for row in rows} == {1}
    with client.session_transaction() as session:
        assert "external_import_preview" not in session
    logs = client.get("/api/importacao/bancos/logs?organization_id=1")
    assert logs.status_code == 200
    assert logs.json["logs"][0]["payload"]["source_type"] == "csv"
    assert client.get("/api/importacao/bancos/logs?organization_id=2").json["logs"] == []


@pytest.mark.parametrize("confirmation", ["false", "true", 0, 1, {}, [], False, None])
def test_commit_requires_boolean_true_not_truthy_values(setup, confirmation):
    app, client, tmp_path = setup
    payload = source(tmp_path)
    assert api(client, "preview", payload).status_code == 200
    assert api(client, "commit", payload | {"confirm": confirmation}).status_code == 400
    with app.app_context():
        assert Transacao.query.count() == 0


@pytest.mark.parametrize("field", ["database_path", "user", "password", "charset", "database_type", "host", "database", "profile", "delimiter", "sheet"])
@pytest.mark.parametrize("endpoint", ["test", "preview", "commit"])
def test_wrong_credential_field_type_is_rejected_without_import(setup, field, endpoint):
    app, client, tmp_path = setup
    response = api(client, endpoint, source(tmp_path) | {field: ["unexpected"]})
    assert response.status_code == 400
    assert response.json["success"] is False
    with app.app_context():
        assert Transacao.query.count() == 0


@pytest.mark.parametrize("port", ["invalid", -1, 65536, True, 1.5])
def test_invalid_ports_are_rejected_before_opening_source(setup, port):
    _, client, tmp_path = setup
    assert api(client, "test", source(tmp_path) | {"port": port}).status_code == 400


@pytest.mark.parametrize("organization", [True, 1.5, [], "invalid", 10**100])
def test_invalid_organization_identifier_cannot_choose_destination(setup, organization):
    _, client, tmp_path = setup
    assert api(client, "test", source(tmp_path) | {"organization_id": organization}).status_code == 400


def test_upload_validates_suffix_and_missing_file(setup):
    _, client, _ = setup
    url = "/api/importacao/bancos/upload"
    headers = {"X-CSRFToken": "import-api-csrf"}
    assert client.post(url, data={"organization_id": "1"}, headers=headers).status_code == 400
    assert client.post(url, data={"organization_id": "1", "file": (io.BytesIO(), "empty.csv")}, headers=headers).status_code == 400
    assert client.post(url, data={"organization_id": "1", "file": (io.BytesIO(b"no"), "bad.exe")}, headers=headers).status_code == 400
    for name in ("bad.zip", "bad.xlsx", "bad.sqlite"):
        assert client.post(url, data={"organization_id": "1", "file": (io.BytesIO(b"no"), name)}, headers=headers).status_code == 400
    response = client.post(url, data={"organization_id": "1", "file": (io.BytesIO(b"id,nome\n1,Name"), "clients.csv")}, headers=headers)
    assert response.status_code == 200
    assert response.json["filename"] == "clients.csv"
    fallback = client.post(url, data={"organization_id": "1", "file": (io.BytesIO(b"header"), "漢.csv")}, headers=headers)
    assert fallback.status_code == 200 and fallback.json["filename"] == "import.csv"


@pytest.mark.parametrize("created", [False, True])
def test_upload_cleans_failed_write(setup, monkeypatch, created):
    from pathlib import Path

    from werkzeug.datastructures import FileStorage

    from app.routes import importacao

    app, client, _ = setup

    def disk_failure(*args, **kwargs):
        raise OSError("fixture disk failure")

    if created:
        monkeypatch.setattr(FileStorage, "save", disk_failure)
    else:
        from types import SimpleNamespace

        monkeypatch.setattr(importacao, "os", SimpleNamespace(
            O_WRONLY=0, O_CREAT=0, O_EXCL=0, open=disk_failure,
        ))
    response = client.post(
        "/api/importacao/bancos/upload",
        data={"organization_id": "1", "file": (io.BytesIO(b"header"), "clients.csv")},
        headers={"X-CSRFToken": "import-api-csrf"},
    )
    assert response.status_code == 500
    assert not list((Path(app.instance_path) / "import_uploads").iterdir())


@pytest.mark.parametrize("change", [{"charset": "nonexistent-encoding"}, {"delimiter": "||"}, {"delimiter": "\n"}, {"delimiter": "\u0000"}])
def test_invalid_csv_configuration_is_controlled(setup, change):
    app, client, tmp_path = setup
    response = api(client, "test", source(tmp_path) | change)
    assert response.status_code == 400
    assert response.json["success"] is False
    with app.app_context():
        assert Transacao.query.count() == 0
