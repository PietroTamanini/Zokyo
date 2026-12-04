"""External items keep cents, tenant scope, and append-only private import logs."""
import json
import stat
from datetime import datetime, timezone
from types import SimpleNamespace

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
    payable = {"CODCP": 1, "VALOR": "12.34", "DATVENC": datetime(2026, 1, 1)}
    receivable = {"CODCR": 1, "VALOR": "20.10", "VALORPG": "5.00", "DATVENC": datetime(2026, 1, 2)}
    monkeypatch.setattr(instance, "_contapagar_rows", lambda: [payable])
    monkeypatch.setattr(instance, "_contareceber_rows", lambda: [receivable])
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
        payable["ORIGEM"] = "Descrição corrigida"
        receivable["VALORPG"] = "10.00"
        repeated = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert repeated["created"]["ordens_servico"] == 0
        assert repeated["created"]["financeiro"] == 0 and repeated["skipped"]["financeiro"] == 2
        assert Cliente.query.count() == Peca.query.count() == OrdemServico.query.count() == 1
        assert Transacao.query.count() == 2
        assert "pago parcialmente: 5.00" in Transacao.query.filter_by(tipo="receita").one().descricao


def test_generic_finance_still_compares_content_when_exports_reuse_ids(setup):
    app, user_id, _ = setup
    importer = GenericExternalImporter(FirebirdCredentials("generic.csv", source_type="csv"))
    importer._organization_id = 1
    first = importer._map_financeiro({"CODCR": 1, "VALOR": 12, "ORIGEM": "Primeira receita"}, "receita")
    other = importer._map_financeiro({"CODCR": 1, "VALOR": 20, "ORIGEM": "Outra receita"}, "receita")
    sale = importer._map_sale({"CODMOVENDA": 1, "VALORTOTALNOTA": 12})
    other_sale = importer._map_sale({"CODMOVENDA": 1, "VALORTOTALNOTA": 20})
    purchase = importer._map_purchase({"CODMOVENTR": 1, "DATA": "2026-05-01", "OBS": "Primeira compra"})
    other_purchase = importer._map_purchase({"CODMOVENTR": 1, "DATA": "2026-05-01", "OBS": "Outra compra"})
    with app.app_context():
        supplier = Fornecedor(organization_id=1, nome="Fornecedor existente")
        db.session.add(supplier)
        db.session.flush()
        db.session.add_all([
            Transacao(organization_id=1, **{k: v for k, v in first.items() if k != "source_id"}),
            Transacao(organization_id=1, tipo="receita", descricao=sale["descricao"], valor=12),
            PurchaseRequest(organization_id=1, supplier_id=supplier.id, requested_by_id=user_id,
                            notes=purchase["notes"]),
        ])
        db.session.commit()
        assert importer._transacao_duplicate(first) is not None
        assert importer._transacao_duplicate(other) is None
        assert importer._sale_duplicate(sale) is not None
        assert importer._sale_duplicate(other_sale) is None
        assert importer._purchase_duplicate(purchase) is not None
        assert importer._purchase_duplicate(other_purchase) is None
        assert importer._fornecedor_duplicate({}) == (None, None)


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


def test_missing_cplus_parts_preserve_history_without_stock_links(setup, monkeypatch):
    app, user_id, _ = setup
    importer = reader(monkeypatch)
    monkeypatch.setattr(importer, "_items_by_os", lambda: {"10": [
        {"CODPROD": "missing-1", "TIPO": "P", "QUANTIDADE": 2, "VALORUNITARIO": "12.50",
         "COMPLEMENTO": "Peça antiga"},
        {"CODPROD": "missing-2", "TIPO": "P", "QUANTIDADE": 1, "VALORUNITARIO": "5.50"},
        {"TIPO": "S", "QUANTIDADE": 1, "VALORUNITARIO": "4.25"},
    ]})
    with app.app_context():
        result = importer.commit(admin_user="Admin", admin_user_id=user_id)
        order = OrdemServico.query.one()
        assert float(order.valor_pecas) == 30.50
        assert float(order.valor_servico) == 4.25
        assert "(código missing-1): Peça antiga" in order.observacoes
        assert "(código missing-2)" in order.observacoes
        assert result["skipped"]["itens_os"] == 2
        assert db.session.execute(db.select(os_pecas)).first() is None
        assert Peca.query.one().quantidade == 10


def test_cplus_order_rejects_total_above_storage_limit(setup, monkeypatch):
    app, user_id, _ = setup
    importer = reader(monkeypatch)
    line = {"TIPO": "S", "QUANTIDADE": 1, "VALORUNITARIO": "50000000.00"}
    monkeypatch.setattr(importer, "_items_by_os", lambda: {"10": [line, line]})
    with app.app_context():
        with pytest.raises(ExternalImportError, match="Total da OS fora do limite"):
            importer.commit(admin_user_id=user_id)
        assert OrdemServico.query.count() == Peca.query.count() == Cliente.query.count() == 0


def test_historical_reports_and_original_status_are_preserved_on_order(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["CLIENTE", "PRODUTO", "OS_ORDEMSERVICO", "OS_PRODSERV", "OS_LAUDO"]
    monkeypatch.delattr(instance, "preview")
    monkeypatch.setattr(instance, "inspect_schema", lambda: {"tables": dict.fromkeys(tables, {})})
    monkeypatch.setattr(instance, "test_connection", lambda: {"success": True})
    monkeypatch.setattr(instance, "_scalar", lambda sql: 3 if "OS_LAUDO" in sql else 1)
    monkeypatch.setattr(instance, "_os_rows", lambda: [
        {"CODOS": "10", "NUMOS": 10, "CODCLI": "1", "DATA": datetime(2026, 1, 1),
         "STATUS_NOME": "Orçamento aprovado", "SOLUCAO": "Reparo concluído"},
        {"CODOS": "11", "NUMOS": 11, "CODCLI": "missing", "STATUS_CODIGO": "99"},
    ])
    monkeypatch.setattr(instance, "_items_by_os", lambda: {})
    reports = [
        {"CODOS": "10", "LAUDO": "Diagnóstico preservado".encode("cp1252"),
         "DATA": datetime(2026, 1, 2, 14, 30), "TECNICO_NOME": "Técnico de origem"},
        {"CODOS": "10", "LAUDO": "  "},
        {"CODOS": "10", "LAUDO": "Complemento do diagnóstico"},
    ]
    def source_rows(sql):
        assert "FROM OS_LAUDO l" in sql
        return reports

    monkeypatch.setattr(instance, "_rows", source_rows)
    with app.app_context():
        instance._organization_id = 1
        preview = instance.preview()
        assert preview["counts"]["laudos_historicos"] == 2
        assert preview["counts"]["laudos_vazios"] == 1
        assert [row["source_id"] for row in preview["invalid_records"]["ordens_servico"]] == ["11"]
        first, missing = preview["examples"]["ordens_servico"]
        assert first["cliente_previsto"] == "Imported client"
        assert "Diagnóstico preservado" in first["solucao"]
        assert "Orçamento aprovado" in first["observacoes"]
        assert "código 99 sem rótulo" in missing["observacoes"]
        assert OrdemServico.query.count() == 0

        instance.commit(admin_user="Admin", admin_user_id=user_id)
        order = OrdemServico.query.one()
        assert order.status == "em_reparo"
        assert "Reparo concluído" in order.solucao
        assert "sem verificação de assinatura" in order.solucao
        assert "Diagnóstico preservado" in order.solucao
        assert "02/01/2026 14:30" in order.solucao
        assert "Técnico de origem" in order.solucao
        assert "Complemento do diagnóstico" in order.solucao
        assert order.solucao.count("Laudo histórico CPlus") == 2
        assert "Status original CPlus: Orçamento aprovado" in order.observacoes
        repeated = instance.preview()
        assert [row["zokyo_id"] for row in repeated["probable_duplicates"]["ordens_servico"]] == [order.id]


@pytest.mark.parametrize("charset", ["unknown-encoding", "UTF8"])
def test_cplus_reports_reject_undecodable_input(monkeypatch, charset):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb", charset=charset))
    monkeypatch.setattr(importer, "_laudo_rows", lambda: [{"CODOS": "1", "LAUDO": b"\xff"}])

    with pytest.raises(ExternalImportError, match="decodificado"):
        importer._laudos_by_os()


def test_cplus_reports_wrap_source_read_failure(monkeypatch):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    def fail():
        raise RuntimeError("source unavailable")

    monkeypatch.setattr(importer, "_laudo_rows", fail)
    with pytest.raises(ExternalImportError, match="ler os laudos"):
        importer._laudos_by_os()


def test_suppliers_are_imported_before_parts_and_linked_by_source_id(setup, monkeypatch):
    app, user_id, _ = setup
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    tables = ["FORNECEDOR", "PRODUTO"]
    monkeypatch.setattr(instance, "inspect_schema", lambda: {"tables": dict.fromkeys(tables, {})})
    monkeypatch.setattr(instance, "test_connection", lambda: {"success": True})
    supplier_rows = [
        {"CODFORN": "1", "NOMEFORN": "Supplier", "TELEFONE": "47999990000", "CNPJ": "04252011000110"},
        {"CODFORN": "9", "NOMEFORN": "Nome da origem", "CNPJ": "04252011000110"},
        {"CODFORN": "10", "NOMEFORN": "Supplier", "TELEFONE": "47999990000", "CNPJ": "00000000000000"},
        {"CODFORN": "11", "NOMEFORN": "SUPPLIER"},
        {"CODFORN": "12", "NOMEFORN": ""},
    ]

    def source_rows(sql):
        assert "FROM FORNECEDOR" in sql
        return supplier_rows

    monkeypatch.setattr(instance, "_rows", source_rows)
    monkeypatch.setattr(instance, "_scalar", lambda sql: len(supplier_rows) if "FORNECEDOR" in sql else 1)
    monkeypatch.setattr(instance, "_produto_rows", lambda: [{
        "CODPROD": "2", "CODFORN": "9", "NOMEPROD": "Imported part", "CODIGO": "ITEM-2",
        "QUANTIDADE": 10, "PRECUSTO": 3, "PRECO": 6,
    }])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        supplier = Fornecedor.query.one()
        part = Peca.query.one()
        assert result["created"]["fornecedores"] == 1
        assert result["skipped"]["fornecedores"] == 4
        assert part.fornecedor_id == supplier.id

        supplier_rows.extend(
            {"CODFORN": str(number), "NOMEFORN": f"Outro fornecedor {number}"}
            for number in range(100, 111)
        )
        preview = instance.preview()
        assert [item["source_id"] for item in preview["invalid_records"]["fornecedores"]] == ["12"]
        duplicates = {item["source_id"]: item for item in preview["probable_duplicates"]["fornecedores"]}
        assert set(duplicates) == {"1", "9", "10", "11"}
        assert all(item["zokyo_id"] == supplier.id for item in duplicates.values())
        assert len(preview["examples"]["fornecedores"]) == 10
        assert "CNPJ" in duplicates["9"]["reason"] and "telefone" in duplicates["10"]["reason"]
        assert next(item for item in preview["examples"]["fornecedores"] if item["source_id"] == "10")["cnpj"] is None


def test_cplus_preview_lists_invalid_sales_and_purchases_without_hiding_valid_rows(setup, monkeypatch):
    app, user_id, _ = setup
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    tables = ["MOVENDA", "MOVENTRADA", "MOVENTRADAPROD"]
    monkeypatch.setattr(importer, "inspect_schema", lambda: {"tables": dict.fromkeys(tables, {})})
    monkeypatch.setattr(importer, "test_connection", lambda: {"success": True})
    monkeypatch.setattr(importer, "_scalar", lambda _sql: 2)
    monkeypatch.setattr(importer, "_fornecedor_rows", lambda: [{"CODFORN": "9"}])
    sales = [
        {"CODMOVENDA": "1", "VALORTOTALNOTA": 0},
        {"CODMOVENDA": "2", "VALORTOTALNOTA": 50},
        {"CODMOVENDA": "bad-value", "VALORTOTALNOTA": "invalid"},
    ]
    purchases = [
        {"CODMOVENTR": "3", "CODFORN": "9", "VALORTOTALNOTA": 50},
        {"CODMOVENTR": "4", "CODFORN": "9", "VALORTOTALNOTA": 50, "DATA": "2026-05-01"},
        {"CODMOVENTR": "5", "CODFORN": "unknown", "VALORTOTALNOTA": 50, "DATA": "2026-05-01"},
    ]

    def source_rows(sql):
        if "FROM MOVENDA m" in sql:
            return sales
        if "FROM MOVENTRADA m" in sql:
            return purchases
        assert "FROM MOVENTRADAPROD i" in sql
        return [{"CODMOVENTR": "4"}]

    monkeypatch.setattr(importer, "_rows", source_rows)

    with app.app_context():
        importer._organization_id = 1
        preview = importer.preview()
        assert [item["source_id"] for item in preview["invalid_records"]["vendas"]] == ["1", "bad-value"]
        invalid_purchases = preview["invalid_records"]["compras"]
        assert [item["source_id"] for item in invalid_purchases] == ["3", "5", "5"]
        assert {item["reason"] for item in invalid_purchases if item["source_id"] == "5"} == {
            "fornecedor externo ausente", "compra sem itens",
        }
        assert [item["source_id"] for item in preview["examples"]["vendas"]] == ["2"]
        assert [item["source_id"] for item in preview["examples"]["compras"]] == ["4", "5"]
        with pytest.raises(ExternalImportError, match="sem data"):
            importer.commit(admin_user_id=user_id)
        assert Transacao.query.count() == PurchaseRequest.query.count() == 0

        supplier = Fornecedor(organization_id=1, nome="Fornecedor existente")
        db.session.add(supplier)
        db.session.flush()
        db.session.add_all([
            Transacao(organization_id=1, descricao="Venda CPlus #2", tipo="receita", status="pago", valor=50),
            PurchaseRequest(organization_id=1, supplier_id=supplier.id, requested_by_id=user_id,
                            notes="Importado do CPlus (entrada #4): observação antiga"),
        ])
        db.session.commit()
        sales.extend({"CODMOVENDA": str(number), "VALORTOTALNOTA": 50} for number in range(100, 111))
        purchases.extend(
            {"CODMOVENTR": str(number), "CODFORN": "9", "VALORTOTALNOTA": 50, "DATA": "2026-05-01"}
            for number in range(100, 111)
        )
        preview = importer.preview()
        assert [item["source_id"] for item in preview["probable_duplicates"]["vendas"]] == ["2"]
        assert [item["source_id"] for item in preview["probable_duplicates"]["compras"]] == ["4"]
        assert len(preview["examples"]["vendas"]) == len(preview["examples"]["compras"]) == 10


def test_cplus_sale_refuses_order_from_another_organization(setup, monkeypatch):
    app, user_id, _ = setup
    importer = reader(monkeypatch)
    tables = ["CLIENTE", "OS_ORDEMSERVICO", "MOVENDA"]
    monkeypatch.setattr(importer, "preview", lambda: {"schema": {"tables": dict.fromkeys(tables, {})}})
    monkeypatch.setattr(importer, "_os_duplicate", lambda _item: (SimpleNamespace(organization_id=2), "mock lookup"))
    monkeypatch.setattr(importer, "_sale_rows", lambda: [{"CODMOVENDA": "2", "CODOS": "10", "VALORTOTALNOTA": 50}])
    with app.app_context():
        with pytest.raises(ExternalImportError, match="OS de outra organização"):
            importer.commit(admin_user_id=user_id)
        assert Transacao.query.count() == Cliente.query.count() == 0


def test_sale_payments_import_as_revenue_and_link_to_source_order(setup, monkeypatch):
    app, user_id, _ = setup
    instance = reader(monkeypatch)
    tables = ["CLIENTE", "PRODUTO", "OS_ORDEMSERVICO", "MOVENDA"]
    monkeypatch.setattr(instance, "preview", lambda: dict(
        schema={"tables": dict.fromkeys(tables, {})}, selected_tables=tables, counts={}
    ))
    sales_source = [{
        "CODMOVENDA": "200", "CODOS": "10", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "55.00", "VALOR_RECEBIDO": "55.00", "FORMA_PAGAMENTO": "Dinheiro",
        "FLAGCANCELADA": "N",
    }]
    monkeypatch.setattr(instance, "_sale_rows", lambda: sales_source)
    sales_source.extend([dict(sales_source[0]), {"CODMOVENDA": "201", "VALORTOTALNOTA": 0}])
    with app.app_context():
        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        sale = Transacao.query.filter(Transacao.descricao.like("Venda CPlus%")).one()
        order = OrdemServico.query.one()
        assert result["created"]["vendas"] == 1
        assert result["skipped"]["vendas"] == 2
        assert sale.os_id == order.id
        assert sale.tipo == "receita" and sale.categoria == "servico" and sale.status == "pago"
        assert float(sale.valor) == 55

        del sales_source[1:]
        sales_source[0]["VALOR_RECEBIDO"] = "50.00"
        sales_source.append(dict(sales_source[0], CODMOVENDA="2000"))
        repeated = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert repeated["skipped"]["vendas"] == repeated["created"]["vendas"] == 1
        assert Transacao.query.filter(Transacao.descricao.like("Venda CPlus%")).count() == 2
        assert sale.descricao == "Venda CPlus #200" and sale.status == "pago"


@pytest.mark.parametrize(("received", "cancelled", "status", "description", "has_payment"), [
    (0, "N", "pendente", "Venda CPlus #42", False),
    (25, "N", "pendente", "[recebido parcialmente: 25.00 de 50.00]", True),
    (65, "N", "pago", "[recebido informado: 65.00; total da venda: 50.00]", True),
    (50, "S", "cancelado", "Venda CPlus #42", False),
])
def test_cplus_sale_preserves_original_total_and_payment_state(received, cancelled, status, description, has_payment):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    sale = importer._map_sale({
        "CODMOVENDA": "42", "DATA": "2026-05-01", "VALORTOTALNOTA": 50,
        "VALOR_RECEBIDO": received, "FLAGCANCELADA": cancelled,
    })

    assert sale["status"] == status
    assert sale["valor"] == 50
    assert description in sale["descricao"]
    assert (sale["data_pagamento"] is not None) is has_payment


@pytest.mark.parametrize(("date", "amount", "error"), [
    ("data-invalida", 50, "Data ou valor"),
    ("2026-05-01", "valor-invalido", "Data ou valor"),
    ("2026-05-01", -1, "negativo"),
    (None, 50, "sem data"),
])
def test_cplus_purchase_rejects_invalid_historical_data(date, amount, error):
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    with pytest.raises(ExternalImportError, match=error):
        importer._map_purchase({"CODMOVENTR": "42", "DATA": date, "VALORTOTALNOTA": amount})


def test_cplus_purchase_keeps_cancelled_status_and_source_note():
    importer = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    purchase = importer._map_purchase({
        "CODMOVENTR": "42", "CODFORN": "7", "DATA": "2026-05-01",
        "VALORTOTALNOTA": 50, "FLAGCANCELADA": "S", "OBS": "Cancelada na origem",
    })

    assert purchase["status"] == "rejected"
    assert purchase["valor"] == 50
    assert purchase["source_supplier_id"] == "7"
    assert purchase["notes"].endswith(": Cancelada na origem")


@pytest.mark.parametrize(("quantity", "error"), [
    ("2", None),
    ("0", "quantidade ou custo"),
    ("1.5", "Quantidade de origem"),
    (str(2**31 - 1), "quantidade agregada"),
])
def test_purchase_history_is_atomic_and_does_not_apply_stock_movements(setup, monkeypatch, quantity, error):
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
    purchase_source = {
        "CODMOVENTR": "15", "CODFORN": "9", "DATA": datetime(2026, 1, 4),
        "VALORTOTALNOTA": "28.50", "FLAGCANCELADA": "N", "OBS": "Observação original",
    }
    purchase_without_supplier = dict(purchase_source, CODMOVENTR="16", CODFORN="unmapped")
    monkeypatch.setattr(instance, "_purchase_rows", lambda: [purchase_source, purchase_without_supplier])
    monkeypatch.setattr(instance, "_purchase_item_rows", lambda: [
        {"CODMOVENTR": "15", "CODPROD": "2", "QUANTIDADE": quantity,
         "VALORUNITARIO": "10.25", "VALORTOTAL": "20.50"},
        {"CODMOVENTR": "15", "CODPROD": "2", "QUANTIDADE": "1", "VALORUNITARIO": "8.00"},
        {"CODMOVENTR": "15", "CODPROD": "unmapped", "QUANTIDADE": "1", "VALORUNITARIO": "8.00"},
        {"CODMOVENTR": "16", "CODPROD": "2", "QUANTIDADE": "1", "VALORUNITARIO": "8.00"},
    ])
    with app.app_context():
        if error:
            with pytest.raises(ExternalImportError, match=error):
                instance.commit(admin_user="Admin", admin_user_id=user_id)
            assert PurchaseRequest.query.count() == PurchaseRequestLine.query.count() == 0
            assert Fornecedor.query.count() == Peca.query.count() == 0
            return

        result = instance.commit(admin_user="Admin", admin_user_id=user_id)
        request = PurchaseRequest.query.one()
        line = PurchaseRequestLine.query.one()
        assert result["created"]["compras"] == 1
        assert result["created"]["linhas_compra"] == 1
        assert result["skipped"]["compras"] == 1
        assert result["skipped"]["linhas_compra"] == 2
        assert request.status == "received" and request.received_at == datetime(2026, 1, 4)
        assert line.quantity == 3 and float(line.unit_cost) == 9.50
        purchase_source["OBS"] = "Observação corrigida na origem"
        repeated = instance.commit(admin_user="Admin", admin_user_id=user_id)
        assert repeated["skipped"]["compras"] == 2
        assert repeated["skipped"]["linhas_compra"] == 4
        assert PurchaseRequest.query.count() == PurchaseRequestLine.query.count() == 1
        assert request.notes.endswith(": Observação original")
        assert Peca.query.one().quantidade == 10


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
        invalid_sales = preview["invalid_records"]["vendas"]
        assert [item["source_id"] for item in invalid_sales] == ["1"]
        assert "zerado" in invalid_sales[0]["reason"]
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


@pytest.mark.parametrize(("reader_name", "group_name"), [
    ("_os_item_rows", "_items_by_os"),
    ("_purchase_item_rows", "_purchase_items_by_id"),
])
def test_item_read_failure_cannot_be_silently_treated_as_no_items(monkeypatch, reader_name, group_name):
    instance = ExternalFirebirdImporter(FirebirdCredentials("synthetic.fdb"))
    def fail():
        raise OSError("source unavailable")
    monkeypatch.setattr(instance, reader_name, fail)
    with pytest.raises(ExternalImportError, match="itens"):
        getattr(instance, group_name)()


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
