"""Preserva a natureza financeira declarada pela tabela ou pelo lançamento."""
import sqlite3

import pytest

from app import create_app
from app.extensions import db
from app.models import Organization, Transacao, Usuario
from app.services.external_database_importer import ExternalImportError, FirebirdCredentials, GenericExternalImporter


def source(tmp_path, tables):
    path = tmp_path / "finance.sqlite"
    with sqlite3.connect(path) as connection:
        for name, kind in tables:
            connection.execute(f'CREATE TABLE "{name}" (id INTEGER, descricao TEXT, valor TEXT, tipo TEXT)')
            connection.execute(f'INSERT INTO "{name}" VALUES (1, ?, ?, ?)', (name, "12.50", kind))
    return GenericExternalImporter(FirebirdCredentials(database_path=str(path), source_type="sqlite"))


@pytest.mark.parametrize("name", ["contas_pagar", "Contas Pagar"])
def test_payable_table_without_type_is_an_expense(tmp_path, name):
    reader = source(tmp_path, [(name, None)])
    assert [row["CODCP"] for row in reader._contapagar_rows()] == [1]
    assert reader._contareceber_rows() == []


@pytest.mark.parametrize("name", ["contas_receber", "Contas Receber"])
def test_receivable_table_without_type_is_income(tmp_path, name):
    reader = source(tmp_path, [(name, None)])
    assert reader._contapagar_rows() == []
    assert [row["CODCP"] for row in reader._contareceber_rows()] == [1]


@pytest.mark.parametrize("kind", ["despeza", "refund", "0", "??"])
def test_unknown_explicit_type_requires_review_instead_of_income(tmp_path, kind):
    reader = source(tmp_path, [("financeiro", kind)])
    with pytest.raises(ExternalImportError, match="Tipo financeiro"):
        reader._contareceber_rows()


@pytest.mark.parametrize("kind", [0, False, 1, {"tipo": "despesa"}])
def test_non_text_financial_type_cannot_become_implicit_income(kind):
    reader = GenericExternalImporter(FirebirdCredentials(database_path="unused.csv", source_type="csv"))
    reader._tables_cache = {"financeiro": [{"id": 1, "tipo": kind, "valor": 10}]}
    with pytest.raises(ExternalImportError, match="Tipo financeiro"):
        reader._contareceber_rows()


@pytest.mark.parametrize("kind", ["receita", "income", "receber", "receivable", "revenue", " RECEITA "])
def test_explicit_income_type_is_preserved_in_payable_named_table(tmp_path, kind):
    reader = source(tmp_path, [("contas_pagar", kind)])
    assert reader._contapagar_rows() == []
    assert len(reader._contareceber_rows()) == 1


def test_invalid_type_aborts_before_any_financial_write(tmp_path):
    from test_portal import make_app, seed

    reader = source(tmp_path, [("contas_pagar", None), ("financeiro", "despeza")])
    app = make_app()
    app.instance_path = str(tmp_path / "instance")
    admin_id, _ = seed(app)
    with app.app_context():
        db.session.add(Transacao(organization_id=1, tipo="receita", valor=777, descricao="Preservada"))
        db.session.commit()
        try:
            with pytest.raises(ExternalImportError, match="Tipo financeiro"):
                reader.commit(admin_user_id=admin_id)
            assert Transacao.query.count() == 1
            assert Transacao.query.one().valor == 777
            assert not (tmp_path / "instance/import_logs").exists()
        finally:
            db.session.remove()
            db.drop_all()


def test_mixed_tables_preview_commit_and_retry_preserve_tenant(tmp_path):
    reader = source(tmp_path, [("contas_pagar", None), ("contas_receber", None)])
    app = create_app("development")
    app.config.update(TESTING=True)
    app.instance_path = str(tmp_path / "instance")
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="Outra", slug="outra-fin"),
                            Organization(id=2, nome="Destino", slug="destino-fin")])
        admin = Usuario(organization_id=2, nome="Importador", email="finance-import@example.test", nivel="admin")
        admin.set_senha("Test-password!123")
        preserved = Transacao(organization_id=1, tipo="despesa", valor=999, descricao="Preservada", status="pendente")
        db.session.add_all([admin, preserved])
        db.session.commit()
        try:
            preview = reader.preview()
            assert preview["counts"]["financeiro"] == 2
            assert [(row["tipo"], row["valor"]) for row in preview["examples"]["financeiro"]] == [
                ("despesa", 12.5), ("receita", 12.5)]
            assert Transacao.query.count() == 1  # Prévia não grava lançamentos.
            result = reader.commit(admin_user_id=admin.id)
            assert result["created"]["financeiro"] == 2
            imported = Transacao.query.filter_by(organization_id=2).order_by(Transacao.id).all()
            assert [(row.tipo, row.valor) for row in imported] == [("despesa", 12.5), ("receita", 12.5)]
            repeated = reader.commit(admin_user_id=admin.id)
            assert repeated["created"]["financeiro"] == 0
            assert repeated["skipped"]["financeiro"] == 2
            assert Transacao.query.count() == 3
            assert db.session.get(Transacao, preserved.id).valor == 999
        finally:
            db.session.remove()
            db.drop_all()


@pytest.mark.parametrize("name", ["contas_pagar", "contas_receber"])
def test_preview_reports_invalid_amounts_and_limits_samples_without_losing_counts(tmp_path, name):
    from test_portal import make_app, seed

    reader = source(tmp_path, [(name, None)])
    with sqlite3.connect(reader.credentials.database_path) as connection:
        connection.executemany(f'INSERT INTO "{name}" VALUES (?, ?, ?, NULL)',
            [(index, f"Lançamento {index}", "5") for index in range(2, 13)] +
            [(13, "Zero", "0"), (14, "Negativo", "-1")])
    app = make_app()
    seed(app)
    with app.app_context():
        try:
            result = reader.preview()
            assert result["counts"]["financeiro"] == 14
            assert len(result["examples"]["financeiro"]) == 10
            assert [item["source_id"] for item in result["invalid_records"]["financeiro"]] == ["13", "14"]
            assert Transacao.query.count() == 0
        finally:
            db.session.remove()
            db.drop_all()
