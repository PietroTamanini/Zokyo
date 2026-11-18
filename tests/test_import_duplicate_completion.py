"""Duplicados usam dados legíveis e preservam escopo mesmo com endereço cifrado."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import Cliente, OrdemServico, Organization
from app.services.external_database_importer import (
    ExternalFirebirdImporter,
    ExternalImportError,
    FirebirdCredentials,
    GenericExternalImporter,
)


@pytest.mark.parametrize("identity", ["cnpj", "phone", "address"])
def test_duplicate_identity_is_detected_inside_target_tenant(env, identity):
    app, _, _ = env
    reader = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    reader._organization_id = 1
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="other-dup"))
        values = dict(nome="Empresa duplicada", cnpj="04252011000110", telefone="11999999999", endereco="Rua Cifrada")
        other = Cliente(organization_id=2, **values)
        own = Cliente(organization_id=1, **values)
        if identity == "address":
            db.session.add(Cliente(organization_id=1, nome=values["nome"], endereco="Diferente"))
        db.session.add_all([other, own])
        db.session.commit()
        item = {"nome": values["nome"],
            **({"cnpj": values["cnpj"]} if identity == "cnpj" else
               {"telefone": values["telefone"]} if identity == "phone" else {"endereco": "rua cifrada"})}
        found, reason = reader._cliente_duplicate(item)
        assert found is not None and found.id == own.id
        assert reason
        assert Cliente.query.count() == (4 if identity == "address" else 3)


def test_similar_order_duplicate_and_missing_customer_contract(env):
    app, _, order_id = env
    reader = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    reader._organization_id = 1
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert reader._os_duplicate({}) == (None, "cliente ausente")
        duplicate, reason = reader._os_duplicate({"cliente": order.cliente, "data_entrada": order.data_entrada,
            "tipo_aparelho": order.tipo_aparelho, "defeito_alegado": order.defeito_alegado})
        assert duplicate.id == order_id and reason == "OS semelhante já existe"
        assert reader._os_duplicate({"cliente": order.cliente, "tipo_aparelho": "Diferente"}) == (None, None)


def test_item_grouping_and_missing_admin_prevent_writes(env, monkeypatch):
    app, _, _ = env
    reader = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    monkeypatch.setattr(reader, "_os_item_rows", lambda: [{"CODOS": 1, "TIPO": "P"}, {"CODOS": 1, "TIPO": "S"}])
    assert [row["TIPO"] for row in reader._items_by_os()["1"]] == ["P", "S"]
    with app.app_context():
        with pytest.raises(ExternalImportError, match="Usuário admin"):
            reader.commit()


@pytest.mark.parametrize("fallback", [False, True])
def test_firebird_uses_driver_default_library_without_external_connection(tmp_path, monkeypatch, fallback):
    import firebird.driver

    path = tmp_path / "synthetic.fdb"
    path.write_bytes(b"")
    monkeypatch.delenv("FIREBIRD_CLIENT_LIBRARY", raising=False)
    connection = Mock()
    connect = Mock(return_value=connection, side_effect=OSError("driver unavailable") if fallback else None)
    secondary = Mock(return_value=connection)
    monkeypatch.setitem(sys.modules, "fdb", SimpleNamespace(connect=connect))
    monkeypatch.setattr(firebird.driver, "connect", secondary)
    reader = ExternalFirebirdImporter(FirebirdCredentials(str(path)))
    assert reader._connect() is connection
    assert "fb_library_name" not in connect.call_args.kwargs
    assert secondary.call_count == int(fallback)


def test_generic_source_never_executes_legacy_raw_sql(tmp_path):
    path = tmp_path / "clientes.csv"
    path.write_text("id,nome\n1,Ana\n")
    reader = GenericExternalImporter(FirebirdCredentials(str(path), source_type="csv", charset="utf-8"))
    assert reader._connect() is None
    assert reader._rows("DROP TABLE clientes") == []
    assert reader._scalar("SELECT 1") == 0
    assert reader._scalar("SELECT * FROM UNKNOWN") == 0
    assert reader._items_by_os() == {}
    assert reader._cliente_rows()[0]["NOMECLI"] == "Ana"
    assert path.read_text() == "id,nome\n1,Ana\n"


def test_single_unnamed_export_is_inferred_from_columns(tmp_path):
    path = tmp_path / "exportacao.csv"
    path.write_text("id,nome,telefone\n1,Ana,47999999999\n")
    reader = GenericExternalImporter(FirebirdCredentials(str(path), source_type="csv", charset="utf-8"))
    assert reader._cliente_rows()[0]["NOMECLI"] == "Ana"
    assert reader._produto_rows() == []
    assert reader.inspect_schema()["detected_entities"]["clientes"] == ["CLIENTE"]


def test_legacy_financial_queries_and_admin_without_company(env, monkeypatch):
    app, _, _ = env
    reader = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    rows = Mock(return_value=[])
    monkeypatch.setattr(reader, "_rows", rows)
    assert reader._contapagar_rows() == []
    assert "FROM CONTAPAGAR" in rows.call_args.args[0]
    assert reader._contareceber_rows() == []
    assert "FROM CONTARECEBER" in rows.call_args.args[0]
    with app.app_context(), pytest.raises(ExternalImportError, match="Organização"):
        reader.commit(admin_user_id=99999)


def test_document_not_found_falls_back_to_existing_name_and_phone(env):
    app, _, _ = env
    reader = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    reader._organization_id = 1
    with app.app_context():
        client = Cliente.query.one()
        found, reason = reader._cliente_duplicate({"nome": client.nome, "telefone": client.telefone,
            "cpf": "52998224725", "cnpj": "11222333000181"})
        assert found.id == client.id and reason == "nome + telefone já existem"


def test_preview_limits_samples_and_keeps_new_customer_references_without_writing(env):
    app, _, _ = env
    reader = GenericExternalImporter(FirebirdCredentials("synthetic.csv", source_type="csv"))
    reader._organization_id = 1
    reader._tables_cache = {
        "clientes": [{"id": index, "nome": f"Novo cliente {index}"} for index in range(1, 13)],
        "produtos": [{"id": index, "nome": f"Nova peça {index}", "custo": 1, "preco": 2} for index in range(1, 13)],
        "os": [{"id": index, "cliente_id": index, "equipamento": "Notebook"} for index in range(1, 13)],
    }
    with app.app_context():
        result = reader.preview()
        assert result["counts"]["clientes"] == 12
        assert result["counts"]["produtos"] == 12
        assert result["counts"]["ordens_servico"] == 12
        assert all(len(result["examples"][key]) == 10 for key in ("clientes", "produtos", "ordens_servico"))
        assert all(row["cliente"] is None and row["cliente_previsto"] for row in result["examples"]["ordens_servico"])
        assert Cliente.query.count() == 1 and OrdemServico.query.count() == 1


def test_preview_existing_customer_with_new_order_is_not_false_duplicate(env):
    app, _, _ = env
    reader = GenericExternalImporter(FirebirdCredentials("synthetic.csv", source_type="csv"))
    reader._organization_id = 1
    with app.app_context():
        client = Cliente.query.one()
        reader._tables_cache = {
            "clientes": [{"id": 50, "nome": client.nome, "telefone": client.telefone}],
            "os": [{"id": 99, "cliente_id": 50, "equipamento": "Console"}],
        }
        result = reader.preview()
        assert result["examples"]["ordens_servico"][0]["cliente"] == client.id
        assert result["probable_duplicates"]["ordens_servico"] == []
        assert len(result["probable_duplicates"]["clientes"]) == 1
        assert OrdemServico.query.count() == 1
