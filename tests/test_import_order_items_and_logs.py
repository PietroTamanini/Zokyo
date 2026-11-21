"""External items keep cents, tenant scope, and append-only private import logs."""
import json
import stat
from datetime import datetime, timezone

import pytest

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    Fornecedor,
    OrdemServico,
    Organization,
    OSHistorico,
    Peca,
    PurchaseRequest,
    PurchaseRequestLine,
    Transacao,
    Usuario,
    os_pecas,
)
from app.services import external_database_importer as module
from app.services.external_database_importer import (
    ExternalFirebirdImporter,
    ExternalImportError,
    FirebirdCredentials,
    GenericExternalImporter,
)


@pytest.fixture
def setup(tmp_path):
    app = create_app("development")
    app.config.update(TESTING=True)
    app.instance_path = str(tmp_path)
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="items-one"), Organization(id=2, nome="Two", slug="items-two")])
        admin = Usuario(organization_id=1, nome="Admin", email="items@example.test", nivel="admin")
        admin.set_senha("Test-password!123")
        db.session.add(admin)
        db.session.commit()
        user_id = admin.id
    yield app, user_id, tmp_path
    with app.app_context():
        db.session.remove()
        db.drop_all()


def reader(monkeypatch):
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    tables = ["CLIENTE", "PRODUTO", "OS_ORDEMSERVICO", "OS_PRODSERV", "CONTAPAGAR", "CONTARECEBER"]
    monkeypatch.setattr(instance, "preview", lambda: dict(schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}))
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [{"CODCLI": "1", "NOMECLI": "Imported client"}])
    monkeypatch.setattr(instance, "_produto_rows", lambda: [{"CODPROD": "2", "NOMEPROD": "Imported part", "CODIGO": "ITEM-2", "QUANTIDADE": 10, "PRECUSTO": 3, "PRECO": 6}])
    monkeypatch.setattr(instance, "_os_rows", lambda: [{"CODOS": "10", "NUMOS": 10, "CODCLI": "1", "DATA": datetime(2026, 1, 1), "OBS": "Original"}])
    monkeypatch.setattr(instance, "_items_by_os", lambda: {"10": [{"CODPROD": "2", "QUANTIDADE": 2, "VALORUNITARIO": "10.05", "VALORTOTAL": "20.10", "TIPO": "P"}, {"QUANTIDADE": 1, "VALORUNITARIO": "5.50", "TIPO": "S", "NOMEPROD": "Diagnostics"}]})
    monkeypatch.setattr(instance, "_contapagar_rows", lambda: [{"CODCP": 1, "VALOR": "12.34", "DATVENC": datetime(2026, 1, 1)}])
    monkeypatch.setattr(instance, "_contareceber_rows", lambda: [{"CODCR": 2, "VALOR": "20.10", "FLAGPAGO": "Y", "DATVENC": datetime(2026, 1, 2), "DATPAG": datetime(2026, 1, 3)}])
    return instance


def test_items_and_finances_commit_once_with_cent_precision(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert result["created"] == dict(clientes=1, fornecedores=0, produtos=1, ordens_servico=1, financeiro=2, vendas=0, compras=0, linhas_compra=0, itens_os=2, laudos_historicos=0)
        order = OrdemServico.query.one()
        assert float(order.valor_pecas) == 20.10
        assert float(order.valor_servico) == 5.50
        assert "Original\nServiço importado: Diagnostics" == order.observacoes
        association = db.session.execute(db.select(os_pecas)).one()
        assert association.quantidade == 2
        assert float(association.valor_unitario) == 10.05
        assert OSHistorico.query.one().organization_id == 1
        assert Transacao.query.count() == 2
        assert instance.commit(admin_user="Admin", admin_user_id=user_id)["created"]["ordens_servico"] == 0
        assert Cliente.query.count() == Peca.query.count() == OrdemServico.query.count() == 1
        assert Transacao.query.count() == 2


def test_part_only_order_preserves_amount_without_counting_it_as_labor(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    monkeypatch.setattr(instance, "_items_by_os", lambda: {
        "10": [{"CODPROD": "2", "QUANTIDADE": 2, "VALORUNITARIO": "10.05", "VALORTOTAL": "20.10", "TIPO": " P "}]
    })
    with app.app_context():
        instance.commit(admin_user="Admin", admin_user_id=user_id)
        order = OrdemServico.query.one()
        assert float(order.valor_pecas) == 20.10
        assert float(order.valor_servico) == 0
        assert db.session.execute(db.select(os_pecas)).one().quantidade == 2


def test_historical_reports_and_original_status_are_preserved_on_order(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["CLIENTE", "PRODUTO", "OS_ORDEMSERVICO", "OS_PRODSERV", "OS_LAUDO"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_os_rows", lambda: [{
        "CODOS": "10", "NUMOS": 10, "CODCLI": "1", "DATA": datetime(2026, 1, 1),
        "STATUS_NOME": "Orçamento aprovado", "SOLUCAO": "Reparo concluído",
    }])
    monkeypatch.setattr(instance, "_items_by_os", lambda: {})
    monkeypatch.setattr(instance, "_laudos_by_os", lambda: {
        "10": ["Laudo histórico CPlus — 02/01/2026\nDiagnóstico preservado"]
    })
    with app.app_context():
        instance.commit(admin_user="Admin", admin_user_id=user_id)
        order = OrdemServico.query.one()
        assert order.status == "em_reparo"
        assert "Reparo concluído" in order.solucao
        assert "sem verificação de assinatura" in order.solucao
        assert "Diagnóstico preservado" in order.solucao
        assert "Status original CPlus: Orçamento aprovado" in order.observacoes


def test_suppliers_are_imported_before_parts_and_linked_by_source_id(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["FORNECEDOR", "PRODUTO"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [])
    monkeypatch.setattr(instance, "_fornecedor_rows", lambda: [{
        "CODFORN": "9", "NOMEFORN": "Supplier", "TELEFONE": "47999990000",
    }])
    monkeypatch.setattr(instance, "_produto_rows", lambda: [{
        "CODPROD": "2", "CODFORN": "9", "NOMEPROD": "Imported part", "CODIGO": "ITEM-2",
        "QUANTIDADE": 10, "PRECUSTO": 3, "PRECO": 6,
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        supplier = Fornecedor.query.one()
        part = Peca.query.one()
        assert result["created"]["fornecedores"] == 1
        assert part.fornecedor_id == supplier.id


def test_sale_payments_import_as_revenue_and_link_to_source_order(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["CLIENTE", "PRODUTO", "OS_ORDEMSERVICO", "MOVENDA"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_sale_rows", lambda: [{
        "CODMOVENDA": "200", "CODOS": "10", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "55.00", "VALOR_RECEBIDO": "55.00", "FORMA_PAGAMENTO": "Dinheiro",
        "FLAGCANCELADA": "N",
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        sale = Transacao.query.filter(Transacao.descricao.like("Venda CPlus%")).one()
        order = OrdemServico.query.one()
        assert result["created"]["vendas"] == 1
        assert sale.os_id == order.id
        assert sale.tipo == "receita" and sale.categoria == "servico" and sale.status == "pago"
        assert float(sale.valor) == 55


def test_received_purchase_history_does_not_change_current_stock(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["FORNECEDOR", "PRODUTO", "MOVENTRADA", "MOVENTRADAPROD"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [])
    monkeypatch.setattr(instance, "_fornecedor_rows", lambda: [{"CODFORN": "9", "NOMEFORN": "Supplier"}])
    monkeypatch.setattr(instance, "_produto_rows", lambda: [{
        "CODPROD": "2", "CODFORN": "9", "NOMEPROD": "Imported part", "CODIGO": "ITEM-2",
        "QUANTIDADE": 10, "PRECUSTO": 3, "PRECO": 6,
    }])
    monkeypatch.setattr(instance, "_purchase_rows", lambda: [{
        "CODMOVENTR": "15", "CODFORN": "9", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "20.50", "FLAGCANCELADA": "N",
    }])
    monkeypatch.setattr(instance, "_purchase_item_rows", lambda: [{
        "CODMOVENTR": "15", "CODPROD": "2", "QUANTIDADE": "2", "VALORUNITARIO": "10.25",
        "VALORTOTAL": "20.50",
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        request = PurchaseRequest.query.one()
        line = PurchaseRequestLine.query.one()
        assert result["created"]["compras"] == 1
        assert result["created"]["linhas_compra"] == 1
        assert request.status == "received" and request.received_at == datetime(2026, 1, 4)
        assert line.quantity == 2 and float(line.unit_cost) == 10.25
        assert Peca.query.one().quantidade == 10


@pytest.mark.parametrize("quantity", ["0", "-1", "1.5", "NaN", "Infinity", str(2**31)])
def test_invalid_part_quantities_roll_back_all_rows(setup, monkeypatch, quantity):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    monkeypatch.setattr(instance, "_items_by_os", lambda: {"10": [{"CODPROD": "2", "QUANTIDADE": quantity, "VALORUNITARIO": "10", "TIPO": "P"}]})
    with app.app_context():
        with pytest.raises(ExternalImportError):
            instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert Cliente.query.count() == Peca.query.count() == OrdemServico.query.count() == 0


@pytest.mark.parametrize("generic", [False, True])
def test_logs_do_not_overwrite_and_have_private_permissions(setup, monkeypatch, generic):
    app, _, root = setup
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 8, 12, tzinfo=timezone.utc if tz else None)
    monkeypatch.setattr(module, "datetime", FrozenDatetime)
    cls = GenericExternalImporter if generic else ExternalFirebirdImporter
    instance = cls(FirebirdCredentials("source.csv", source_type="csv" if generic else "firebird"))
    instance._organization_id = 1
    with app.app_context():
        instance._write_log("Admin", {"clientes": 1}, {}, [], {})
        instance._write_log("Admin", {"clientes": 2}, {}, [], {})
    folder = root / "import_logs"
    files = list(folder.glob("external_import_*.json"))
    assert len(files) == 2
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert {stat.S_IMODE(path.stat().st_mode) for path in files} == {0o600}
    assert {json.loads(path.read_text())["created"]["clientes"] for path in files} == {1, 2}


def test_item_read_failure_cannot_be_silently_treated_as_no_items(monkeypatch):
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    def fail():
        raise OSError("source unavailable")
    monkeypatch.setattr(instance, "_os_item_rows", fail)
    with pytest.raises(ExternalImportError, match="itens"):
        instance._items_by_os()


@pytest.mark.parametrize("flag,expected", [(" Y ", "pago"), (" N ", "pendente")])
def test_fixed_width_paid_flags_are_normalized(flag, expected):
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    assert instance._map_financeiro({"FLAGPAGO": flag, "VALOR": "10"}, "receita")["status"] == expected


def test_partial_financial_payment_preserves_original_total_and_paid_amount():
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    item = instance._map_financeiro({
        "CODCP": 15, "VALOR": "100.00", "VALORPG": "25.00", "FLAGPAGO": "N",
        "DATPAG": datetime(2026, 1, 3),
    }, "despesa")
    assert item["valor"] == 100
    assert item["status"] == "pendente"
    assert item["data_pagamento"] == datetime(2026, 1, 3)
    assert "pago parcialmente: 25.00 de 100.00" in item["descricao"]


def test_zero_warranty_from_source_is_not_changed_to_ninety_days():
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    assert instance._map_os({"GARANTIA": 0}, {})["garantia_dias"] == 0


@pytest.mark.parametrize("changes", [{"QUANTIDADE": "invalid"}, {"VALORUNITARIO": "invalid"}, {"VALORUNITARIO": "-1"}, {"VALORUNITARIO": "Infinity"}, {"VALORTOTAL": "NaN"}, {"VALORTOTAL": "100000000"}])
def test_invalid_item_money_rolls_back_transaction(setup, monkeypatch, changes):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    item = {"CODPROD": "2", "QUANTIDADE": "1", "VALORUNITARIO": "10", "TIPO": "P"} | changes
    monkeypatch.setattr(instance, "_items_by_os", lambda: {"10": [item]})
    with app.app_context():
        with pytest.raises(ExternalImportError):
            instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert Cliente.query.count() == Peca.query.count() == OrdemServico.query.count() == 0


def test_accumulated_order_total_cannot_overflow_database_column(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    monkeypatch.setattr(instance, "_items_by_os", lambda: {"10": [{"QUANTIDADE": 1, "VALORUNITARIO": "60000000", "TIPO": "S"}, {"QUANTIDADE": 1, "VALORUNITARIO": "60000000", "TIPO": "S"}]})
    with app.app_context():
        with pytest.raises(ExternalImportError, match="Total da OS"):
            instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert Cliente.query.count() == Peca.query.count() == OrdemServico.query.count() == 0


def test_foreign_part_cannot_be_linked_even_if_duplicate_lookup_is_wrong(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    with app.app_context():
        foreign = Peca(organization_id=2, nome="Keep foreign part", quantidade=3)
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
        monkeypatch.setattr(instance, "_produto_duplicate", lambda *_: (foreign, "simulated wrong lookup"))
        with pytest.raises(ExternalImportError, match="outra organização"):
            instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert Cliente.query.count() == OrdemServico.query.count() == 0
        assert Peca.query.one().id == foreign_id
        assert Peca.query.one().organization_id == 2
        assert Peca.query.one().quantidade == 3
