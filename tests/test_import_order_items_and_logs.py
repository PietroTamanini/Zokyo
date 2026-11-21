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
        "10": [
            {"CODPROD": "2", "QUANTIDADE": 2, "VALORUNITARIO": "10.05", "VALORTOTAL": "20.10", "TIPO": " P "},
            {"CODPROD": "99", "QUANTIDADE": 1, "VALORUNITARIO": "7", "VALORTOTAL": "7", "TIPO": "P", "COMPLEMENTO": "Legacy part"},
            {"CODPROD": "100", "QUANTIDADE": 1, "VALORUNITARIO": "2", "VALORTOTAL": "2", "TIPO": "P"},
            {"CODPROD": "", "QUANTIDADE": 1, "VALORUNITARIO": "0", "VALORTOTAL": "0", "TIPO": "S"},
        ]
    })
    with app.app_context():
        instance.commit(admin_user="Admin", admin_user_id=user_id)
        order = OrdemServico.query.one()
        assert float(order.valor_pecas) == 29.10
        assert float(order.valor_servico) == 0
        assert "Legacy part" in order.observacoes
        assert "código 100" in order.observacoes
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
    }, {
        "CODMOVENDA": "200", "CODOS": "10", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "55.00", "VALOR_RECEBIDO": "55.00", "FORMA_PAGAMENTO": "Dinheiro",
        "FLAGCANCELADA": "N",
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        sale = Transacao.query.filter(Transacao.descricao.like("Venda CPlus%")).one()
        order = OrdemServico.query.one()
        assert result["created"]["vendas"] == 1
        assert result["skipped"]["vendas"] == 1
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
    }, {
        "CODMOVENTR": "15", "CODPROD": "2", "QUANTIDADE": "1", "VALORUNITARIO": "3.00",
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        request = PurchaseRequest.query.one()
        line = PurchaseRequestLine.query.one()
        assert result["created"]["compras"] == 1
        assert result["created"]["linhas_compra"] == 1
        assert request.status == "received" and request.received_at == datetime(2026, 1, 4)
        assert line.quantity == 3 and float(line.unit_cost) == 7.83
        assert Peca.query.one().quantidade == 10
        repeated = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert repeated["created"]["compras"] == 0
        assert repeated["skipped"]["compras"] == 1


def test_preview_reports_supplier_sales_and_purchase_quality(setup, monkeypatch):
    app, user_id, _ = setup
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    source_tables = {name: {} for name in ("FORNECEDOR", "MOVENDA", "MOVENTRADA", "MOVENTRADAPROD")}
    monkeypatch.setattr(importer, "inspect_schema", lambda: {"tables": source_tables})
    monkeypatch.setattr(importer, "test_connection", lambda: True)
    monkeypatch.setattr(importer, "_scalar", lambda _sql: 0)
    supplier_rows = [
        {"CODFORN": "9", "NOMEFORN": "Existing supplier", "TELEFONE": "47999999999"},
        {"CODFORN": "10", "NOMEFORN": "New supplier"},
        {"CODFORN": "11", "NOMEFORN": ""},
    ] + [{"CODFORN": str(index), "NOMEFORN": f"Supplier {index}"} for index in range(12, 21)]
    monkeypatch.setattr(importer, "_fornecedor_rows", lambda: supplier_rows)
    monkeypatch.setattr(importer, "_sale_rows", lambda: [
        {"CODMOVENDA": "1", "VALORTOTALNOTA": 0},
        {"CODMOVENDA": "2", "DATA": datetime(2026, 1, 1), "VALORTOTALNOTA": 10, "VALOR_RECEBIDO": 10},
        *[{"CODMOVENDA": str(index), "DATA": datetime(2026, 1, index), "VALORTOTALNOTA": 12, "VALOR_RECEBIDO": 3} for index in range(3, 13)],
    ])
    monkeypatch.setattr(importer, "_purchase_rows", lambda: [
        {"CODMOVENTR": "1", "CODFORN": "404", "DATA": datetime(2026, 1, 1), "VALORTOTALNOTA": 1},
        {"CODMOVENTR": "2", "CODFORN": "9", "DATA": datetime(2026, 1, 2), "VALORTOTALNOTA": 2},
        {"CODMOVENTR": "3", "CODFORN": "9", "DATA": datetime(2026, 1, 3), "VALORTOTALNOTA": 3},
        *[{"CODMOVENTR": str(index), "CODFORN": "9", "DATA": datetime(2026, 1, 4), "VALORTOTALNOTA": index} for index in range(4, 13)],
    ])
    monkeypatch.setattr(importer, "_purchase_items_by_id", lambda: {
        "3": [{"CODMOVENTR": "3", "CODPROD": "2", "QUANTIDADE": 1}],
        **{str(index): [{"CODMOVENTR": str(index), "CODPROD": "2", "QUANTIDADE": 1}] for index in range(4, 13)},
    })
    with app.app_context():
        supplier = Fornecedor(organization_id=1, nome="Existing supplier", telefone="47999999999")
        user = db.session.get(Usuario, user_id)
        duplicate_sale = Transacao(
            organization_id=1, tipo="receita", categoria="peca", descricao="Venda CPlus #2",
            valor=10, data_vencimento=datetime(2026, 1, 1), status="pago",
        )
        db.session.add_all([supplier, duplicate_sale])
        db.session.flush()
        db.session.add(PurchaseRequest(
            organization_id=1, supplier_id=supplier.id, requested_by_id=user.id,
            notes="Importado do CPlus (entrada #3)", created_at=datetime(2026, 1, 3),
        ))
        db.session.commit()
        preview = importer.preview()
        assert preview["invalid_records"]["vendas"] == [{"source_id": "1", "reason": "valor vazio ou zerado"}]
        assert preview["probable_duplicates"]["vendas"] == [{"source_id": "2", "reason": "venda já existe"}]
        assert preview["invalid_records"]["compras"] == [
            {"source_id": "1", "reason": "fornecedor externo ausente"},
            {"source_id": "1", "reason": "compra sem itens"},
            {"source_id": "2", "reason": "compra sem itens"},
        ]
        assert preview["probable_duplicates"]["compras"] == [{"source_id": "3", "reason": "entrada de compra já existe"}]
        assert preview["probable_duplicates"]["fornecedores"][0]["reason"] == "nome + telefone já existem"
        assert len(preview["examples"]["fornecedores"]) == 10
        assert len(preview["examples"]["vendas"]) == 10
        assert len(preview["examples"]["compras"]) == 10


def test_commit_skips_unlinked_purchase_and_unknown_purchase_part(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["FORNECEDOR", "PRODUTO", "MOVENTRADA", "MOVENTRADAPROD"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [])
    monkeypatch.setattr(instance, "_fornecedor_rows", lambda: [{"CODFORN": "9", "NOMEFORN": "Supplier"}])
    monkeypatch.setattr(instance, "_purchase_rows", lambda: [
        {"CODMOVENTR": "1", "CODFORN": "404", "DATA": datetime(2026, 1, 1), "VALORTOTALNOTA": 1},
        {"CODMOVENTR": "2", "CODFORN": "9", "DATA": datetime(2026, 1, 2), "VALORTOTALNOTA": 2},
        {"CODMOVENTR": "3", "CODFORN": "9", "DATA": datetime(2026, 1, 3), "VALORTOTALNOTA": 3},
    ])
    monkeypatch.setattr(instance, "_purchase_items_by_id", lambda: {
        "3": [{"CODMOVENTR": "3", "CODPROD": "404", "QUANTIDADE": 1, "VALORUNITARIO": 3}],
    })
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert result["created"]["compras"] == 1
        assert result["skipped"]["compras"] == 2
        assert result["skipped"]["linhas_compra"] == 1
        assert PurchaseRequestLine.query.count() == 0


def test_commit_skips_empty_and_duplicate_suppliers(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["FORNECEDOR"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [])
    monkeypatch.setattr(instance, "_fornecedor_rows", lambda: [
        {"CODFORN": "1", "NOMEFORN": ""},
        {"CODFORN": "2", "NOMEFORN": "Existing", "TELEFONE": "47999999999"},
    ])
    with app.app_context():
        db.session.add(Fornecedor(organization_id=1, nome="Existing", telefone="47999999999"))
        db.session.commit()
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert result["created"]["fornecedores"] == 0
        assert result["skipped"]["fornecedores"] == 2


def test_sale_import_refuses_cross_tenant_link(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["CLIENTE", "OS_ORDEMSERVICO", "MOVENDA"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    monkeypatch.setattr(instance, "_os_duplicate", lambda _item: (foreign_order, "foreign existing OS"))
    monkeypatch.setattr(instance, "_sale_rows", lambda: [{
        "CODMOVENDA": "200", "CODOS": "10", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "55.00", "VALOR_RECEBIDO": "55.00", "FLAGCANCELADA": "N",
    }])
    with app.app_context():
        foreign_client = Cliente(organization_id=2, nome="Foreign")
        db.session.add(foreign_client)
        db.session.flush()
        foreign_order = OrdemServico(
            organization_id=2, cliente_id=foreign_client.id, usuario_id=user_id,
            tipo_aparelho="Phone", defeito_alegado="Existing",
        )
        db.session.add(foreign_order)
        db.session.commit()
        with pytest.raises(ExternalImportError, match="outra organização"):
            instance.commit(admin_user="Admin", admin_user_id=user_id)


def test_purchase_import_rejects_invalid_item_and_aggregate(setup, monkeypatch):
    app, user_id, _ = setup
    for lines, error in [
        ([{"CODPROD": "2", "QUANTIDADE": 0, "VALORUNITARIO": 1}], "quantidade ou custo inválido"),
        ([{"CODPROD": "2", "QUANTIDADE": "NaN", "VALORUNITARIO": 1}], "deve ser inteira"),
        ([
            {"CODPROD": "2", "QUANTIDADE": 1, "VALORUNITARIO": 0, "VALORTOTAL": "60000000"},
            {"CODPROD": "2", "QUANTIDADE": 1, "VALORUNITARIO": 0, "VALORTOTAL": "60000000"},
        ], "agregada de compra histórica fora dos limites"),
    ]:
        instance = reader(monkeypatch)
        tables = ["FORNECEDOR", "PRODUTO", "MOVENTRADA", "MOVENTRADAPROD"]
        monkeypatch.setattr(instance, "preview", lambda: dict(
            schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
        ))
        monkeypatch.setattr(instance, "_cliente_rows", lambda: [])
        monkeypatch.setattr(instance, "_fornecedor_rows", lambda: [{"CODFORN": "9", "NOMEFORN": "Supplier"}])
        monkeypatch.setattr(instance, "_purchase_rows", lambda: [{
            "CODMOVENTR": "15", "CODFORN": "9", "DATA": datetime(2026, 1, 4), "VALORTOTALNOTA": 20,
        }])
        monkeypatch.setattr(instance, "_purchase_items_by_id", lambda: {"15": lines})
        monkeypatch.setattr(instance, "_produto_rows", lambda: [{
            "CODPROD": "2", "NOMEPROD": "Imported part", "CODIGO": "ITEM-2",
            "QUANTIDADE": 10, "PRECUSTO": 3, "PRECO": 6,
        }])
        with app.app_context():
            with pytest.raises(ExternalImportError, match=error):
                instance.commit(admin_user="Admin", admin_user_id=user_id)
            assert PurchaseRequest.query.count() == 0


def test_preview_includes_os_historical_report_blocks(setup, monkeypatch):
    app, _, _ = setup
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    tables = ["CLIENTE", "OS_ORDEMSERVICO", "OS_LAUDO"]
    monkeypatch.setattr(instance, "inspect_schema", lambda: {"tables": dict.fromkeys(tables, {})})
    monkeypatch.setattr(instance, "test_connection", lambda: True)
    monkeypatch.setattr(instance, "_scalar", lambda _sql: 1)
    monkeypatch.setattr(instance, "_cliente_rows", lambda: [{"CODCLI": "1", "NOMECLI": "Imported client"}])
    monkeypatch.setattr(instance, "_os_rows", lambda: [{
        "CODOS": "10", "NUMOS": 10, "CODCLI": "1", "DATA": datetime(2026, 1, 1),
    }])
    monkeypatch.setattr(instance, "_laudos_by_os", lambda: {"10": ["Laudo antigo"]})
    with app.app_context():
        preview = instance.preview()
        assert "Laudo antigo" in preview["examples"]["ordens_servico"][0]["solucao"]
        assert "sem verificação de assinatura" in preview["examples"]["ordens_servico"][0]["solucao"]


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


def test_importer_new_mapping_edge_cases_and_firebird_reads(monkeypatch):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb", charset="utf-8"))
    assert importer._map_fornecedor({"CODFORN": 4, "NOMEFORN": "Fornecedor", "CNPJ": "12.345.678/0001-95"})["cnpj"] == "12345678000195"
    assert importer._map_fornecedor({"CODFORN": 5, "NOMEFORN": "Inválido", "CNPJ": "123"})["cnpj"] is None
    assert importer._map_purchase({"CODMOVENTR": 8, "DATA": datetime(2026, 1, 1), "VALORTOTALNOTA": 0, "FLAGCANCELADA": "S", "OBS": "nota"})["status"] == "rejected"
    assert importer._map_sale({"CODMOVENDA": 8, "VALORTOTALNOTA": "10", "VALOR_RECEBIDO": "15", "FLAGCANCELADA": "Y"})["status"] == "cancelado"
    assert "recebido informado" in importer._map_sale({"CODMOVENDA": 9, "VALORTOTALNOTA": "10", "VALOR_RECEBIDO": "15"})["descricao"]
    assert importer._map_sale({"CODMOVENDA": 10, "VALORTOTALNOTA": 0})["valor"] == 0
    with pytest.raises(ExternalImportError, match="sem data"):
        importer._map_purchase({"CODMOVENTR": 11, "VALORTOTALNOTA": 1})
    with pytest.raises(ExternalImportError, match="negativo"):
        importer._map_purchase({"CODMOVENTR": 12, "DATA": datetime(2026, 1, 1), "VALORTOTALNOTA": -1})
    with pytest.raises(ExternalImportError, match="inválido"):
        importer._map_purchase({"CODMOVENTR": 13, "DATA": "invalid", "VALORTOTALNOTA": 1})

    importer.credentials.charset = "not-a-charset"
    monkeypatch.setattr(importer, "_laudo_rows", lambda: [{"CODOS": 1, "LAUDO": b"\xff"}])
    with pytest.raises(ExternalImportError, match="decodificado"):
        importer._laudos_by_os()
    monkeypatch.setattr(importer, "_laudo_rows", lambda: [{"CODOS": 1, "LAUDO": "   "}, {"CODOS": 2, "LAUDO": "texto"}])
    assert importer._laudos_by_os() == {"2": ["Laudo histórico CPlus\ntexto"]}
    monkeypatch.setattr(importer, "_laudo_rows", lambda: (_ for _ in ()).throw(RuntimeError("source error")))
    with pytest.raises(ExternalImportError, match="laudos históricos"):
        importer._laudos_by_os()
    monkeypatch.setattr(importer, "_purchase_item_rows", lambda: (_ for _ in ()).throw(RuntimeError("source error")))
    with pytest.raises(ExternalImportError, match="itens de compras históricas"):
        importer._purchase_items_by_id()


def test_supplier_duplicate_match_paths(setup):
    app, _, _ = setup
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    with app.app_context():
        by_cnpj = Fornecedor(organization_id=1, nome="Legal name", cnpj="12345678000195")
        by_phone = Fornecedor(organization_id=1, nome="Phone name", telefone="47999999999")
        by_name = Fornecedor(organization_id=1, nome="Name only")
        db.session.add_all([by_cnpj, by_phone, by_name])
        db.session.commit()
        assert importer._fornecedor_duplicate({"nome": "Other", "cnpj": "12345678000195"})[1] == "CNPJ já existe"
        assert importer._fornecedor_duplicate({"nome": "Phone name", "telefone": "47999999999"})[1] == "nome + telefone já existem"
        assert importer._fornecedor_duplicate({"nome": "Phone name", "telefone": "47999999999", "cnpj": "99999999999999"})[1] == "nome + telefone já existem"
        assert importer._fornecedor_duplicate({"nome": "name ONLY"})[1] == "nome já existe"
        assert importer._fornecedor_duplicate({"nome": "Not existing"}) == (None, None)
        assert importer._fornecedor_duplicate({"nome": ""}) == (None, None)


def test_new_firebird_source_queries_are_executed(monkeypatch):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    seen = []
    monkeypatch.setattr(importer, "_rows", lambda sql: seen.append(sql) or [])
    importer._fornecedor_rows()
    importer._laudo_rows()
    importer._sale_rows()
    importer._purchase_rows()
    importer._purchase_item_rows()
    assert all("SELECT" in sql for sql in seen)
    assert "OS_LAUDO" in seen[1] and "MOVENDA" in seen[2] and "MOVENTRADAPROD" in seen[4]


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
