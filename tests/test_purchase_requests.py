"""Solicitação, aprovação e recebimento de compras com atualização atômica do estoque."""
from decimal import Decimal

import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import (
    Fornecedor,
    InventoryLot,
    InventoryMovement,
    Organization,
    Peca,
    PurchaseRequest,
    PurchaseRequestLine,
    Usuario,
)
from app.services.purchase_requests import (
    _positive_integer,
    _unit_cost,
    create_purchase_request,
    decide_purchase_request,
    receive_purchase_request,
)


def post(client, path, data=None):
    return client.post(path, data={"_csrf_token": "csrf-pages", **(data or {})})


def test_solicitacao_precisa_aprovacao_antes_de_receber_e_baixa_em_lote(env):
    app, client, _ = env
    with app.app_context():
        part = Peca.query.one()
        supplier = Fornecedor.query.one()
        part.quantidade = 0
        part.estoque_minimo = 3
        db.session.commit()
        part_id, supplier_id = part.id, supplier.id

    page = client.get("/compras-pecas")
    assert page.status_code == 200
    assert "Solicitações de compra" in page.get_data(as_text=True)
    created = post(client, "/compras-pecas/solicitacoes", {
        "peca_id": part_id, "fornecedor_id": supplier_id, "quantidade": "5",
        "custo_unitario": "12.34", "observacao": "Reposição aprovada",
    })
    assert created.status_code == 302
    with app.app_context():
        purchase = PurchaseRequest.query.one()
        purchase_id, requester_id = purchase.id, purchase.requested_by_id
        assert purchase.status == "requested" and purchase.notes == "Reposição aprovada"
        assert len(purchase.lines) == 1
        assert purchase.lines[0].unit_cost == Decimal("12.34")
        assert db.session.get(Peca, part_id).quantidade == 0
        operator = Usuario(
            organization_id=1, nome="Operador de estoque", email="purchase-operator@example.com",
            nivel="operacional", ativo=True,
        )
        operator.set_senha("Senha!123")
        db.session.add(operator)
        db.session.commit()
        operator_id = operator.id

    with client.session_transaction() as state:
        state.update(usuario_id=operator_id, nivel="operacional", perfil="operacional")
    denied = post(client, f"/compras-pecas/solicitacoes/{purchase_id}/aprovar")
    assert denied.status_code == 302
    with app.app_context():
        assert db.session.get(PurchaseRequest, purchase_id).status == "requested"

    with client.session_transaction() as state:
        state.update(usuario_id=requester_id, nivel="admin", perfil="admin")
    assert post(client, f"/compras-pecas/solicitacoes/{purchase_id}/receber").status_code == 302
    with app.app_context():
        assert db.session.get(PurchaseRequest, purchase_id).status == "requested"
    assert post(client, f"/compras-pecas/solicitacoes/{purchase_id}/aprovar").status_code == 302
    assert post(client, f"/compras-pecas/solicitacoes/{purchase_id}/receber").status_code == 302
    assert post(client, f"/compras-pecas/solicitacoes/{purchase_id}/receber").status_code == 302

    with app.app_context():
        purchase = db.session.get(PurchaseRequest, purchase_id)
        part = db.session.get(Peca, part_id)
        assert purchase.status == "received" and purchase.decided_by_id == requester_id
        assert purchase.received_by_id == requester_id and purchase.received_at is not None
        assert part.quantidade == 5 and part.custo == Decimal("12.34")
        assert len(purchase.lines) == 1
        lot = purchase.lines[0].received_lot
        assert lot and lot.code == f"COMPRA-{purchase_id}-{purchase.lines[0].id}"
        assert lot.supplier_id == supplier_id and lot.quantity == 5 and lot.unit_cost == Decimal("12.34")
        movement = InventoryMovement.query.filter_by(lot_id=lot.id).one()
        assert (movement.quantity_before, movement.quantity_after, movement.quantity_delta) == (0, 5, 5)
        assert InventoryLot.query.filter_by(part_id=part_id).count() == 1


def test_solicitacao_recusada_nao_altera_estoque_e_validacao_recusa_valores_invalidos(env):
    app, client, _ = env
    with app.app_context():
        part = Peca.query.one()
        supplier = Fornecedor.query.one()
        part.quantidade = 1
        db.session.commit()
        part_id, supplier_id = part.id, supplier.id

    invalid_values = [
        {"quantidade": "0", "custo_unitario": "1.00"},
        {"quantidade": "1.5", "custo_unitario": "1.00"},
        {"quantidade": "2", "custo_unitario": "-1"},
        {"quantidade": "2", "custo_unitario": "NaN"},
        {"quantidade": "2", "custo_unitario": "1.001"},
    ]
    for values in invalid_values:
        response = post(client, "/compras-pecas/solicitacoes", {
            "peca_id": part_id, "fornecedor_id": supplier_id, **values,
        })
        assert response.status_code == 302
    with app.app_context():
        assert PurchaseRequest.query.count() == 0
        org = Organization(id=2, nome="Outra empresa", slug="purchase-other")
        other_supplier = Fornecedor(organization_id=2, nome="Fornecedor externo")
        other_part = Peca(organization_id=2, nome="Peça externa")
        db.session.add_all([org, other_supplier, other_part])
        db.session.commit()
        foreign_supplier_id, foreign_part_id = other_supplier.id, other_part.id
    for payload in (
        {"peca_id": part_id, "fornecedor_id": foreign_supplier_id},
        {"peca_id": foreign_part_id, "fornecedor_id": supplier_id},
    ):
        response = post(client, "/compras-pecas/solicitacoes", {
            **payload, "quantidade": "2", "custo_unitario": "5.00",
        })
        assert response.status_code == 302
    with app.app_context():
        assert PurchaseRequest.query.count() == 0
        assert Peca.query.filter_by(organization_id=1).one().quantidade == 1


def test_aprovacao_recusa_uma_vez_e_pedido_de_outro_tenant_fica_inacessivel(env):
    app, client, _ = env
    with app.app_context():
        part, supplier = Peca.query.one(), Fornecedor.query.one()
        part_id, supplier_id = part.id, supplier.id
    post(client, "/compras-pecas/solicitacoes", {
        "peca_id": part_id, "fornecedor_id": supplier_id, "quantidade": "1", "custo_unitario": "2.50",
    })
    with app.app_context():
        request_id = PurchaseRequest.query.one().id
        db.session.add(Organization(id=2, nome="Outra", slug="purchase-other-two"))
        db.session.flush()
        other_user = Usuario(
            organization_id=2, nome="Outro", email="purchase-other@example.com", nivel="admin", ativo=True,
        )
        other_user.set_senha("Senha!123")
        other_supplier = Fornecedor(organization_id=2, nome="Outro fornecedor")
        other_part = Peca(organization_id=2, nome="Outra peça")
        db.session.add_all([other_user, other_supplier, other_part])
        db.session.commit()
        other_user_id = other_user.id
    assert post(client, f"/compras-pecas/solicitacoes/{request_id}/recusar").status_code == 302
    assert post(client, f"/compras-pecas/solicitacoes/{request_id}/aprovar").status_code == 302
    assert post(client, f"/compras-pecas/solicitacoes/{request_id}/recusar").status_code == 302
    assert post(client, "/compras-pecas/solicitacoes/9999/recusar").status_code == 404
    assert post(client, "/compras-pecas/solicitacoes/9999/receber").status_code == 404
    with app.app_context():
        assert db.session.get(PurchaseRequest, request_id).status == "rejected"
        assert Peca.query.filter_by(organization_id=1).one().quantidade == 5
    with client.session_transaction() as state:
        state.update(usuario_id=other_user_id, nivel="admin", perfil="admin", organization_id=2)
    assert client.get("/compras-pecas").status_code == 200
    assert "Outra peça" in client.get("/compras-pecas").get_data(as_text=True)
    assert "Peca Paginas" not in client.get("/compras-pecas").get_data(as_text=True)
    assert post(client, f"/compras-pecas/solicitacoes/{request_id}/aprovar").status_code == 404


def test_purchase_request_migration_downgrade_refuses_data(env):
    import importlib

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    migration = importlib.import_module("migrations.versions.20261116_0064_purchase_requests")
    app, _, _ = env
    with app.app_context():
        user = Usuario.query.filter_by(organization_id=1, nivel="admin").one()
        supplier = Fornecedor.query.filter_by(organization_id=1).one()
        db.session.add(PurchaseRequest(
            organization_id=1, supplier_id=supplier.id, requested_by_id=user.id, status="requested",
        ))
        db.session.commit()
        connection = db.engine.connect()
        transaction = connection.begin()
        try:
            assert "purchase_requests" in sa.inspect(connection).get_table_names()
            with Operations.context(MigrationContext.configure(connection)):
                with pytest.raises(RuntimeError, match="Downgrade recusado"):
                    migration.downgrade()
            assert "purchase_requests" in sa.inspect(connection).get_table_names()
        finally:
            transaction.rollback()
            connection.close()


@pytest.mark.parametrize("value", [True, None, "bad", "1.5", "0", "2147483648"])
def test_purchase_integer_validator_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        _positive_integer(value, "Quantidade")


@pytest.mark.parametrize("value", [None, "bad", "NaN", "Infinity", "-1", "10000000", "1.001"])
def test_purchase_cost_validator_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        _unit_cost(value)


def test_purchase_services_reject_missing_and_wrong_tenant_records(env):
    app, _, _ = env
    with app.app_context():
        user = Usuario.query.filter_by(organization_id=1, nivel="admin").one()
        supplier = Fornecedor.query.filter_by(organization_id=1).one()
        part = Peca.query.filter_by(organization_id=1).one()
        db.session.add(Organization(id=2, nome="Outra", slug="purchase-service-other"))
        db.session.flush()
        foreign_supplier = Fornecedor(organization_id=2, nome="Fornecedor de outra empresa")
        foreign_part = Peca(organization_id=2, nome="Peça de outra empresa")
        db.session.add_all([foreign_supplier, foreign_part])
        db.session.commit()
        with pytest.raises(ValueError, match="Fornecedor inválido"):
            create_purchase_request(1, user.id, foreign_supplier.id, part.id, 1, "1.00")
        with pytest.raises(ValueError, match="Peça inválida"):
            create_purchase_request(1, user.id, supplier.id, foreign_part.id, 1, "1.00")
        with pytest.raises(LookupError):
            decide_purchase_request(9999, 1, user.id, True)
        with pytest.raises(LookupError):
            receive_purchase_request(9999, 1, user.id)


def test_receipt_refuses_empty_or_invalid_lines_without_stock_changes(env):
    app, _, _ = env
    with app.app_context():
        user = Usuario.query.filter_by(organization_id=1, nivel="admin").one()
        supplier = Fornecedor.query.filter_by(organization_id=1).one()
        part = Peca.query.filter_by(organization_id=1).one()
        db.session.add(Organization(id=2, nome="Outra", slug="purchase-receipt-other"))
        db.session.flush()
        foreign_supplier = Fornecedor(organization_id=2, nome="Fornecedor externo")
        db.session.add(foreign_supplier)
        db.session.flush()
        empty = PurchaseRequest(
            organization_id=1, supplier_id=supplier.id, requested_by_id=user.id,
            status="approved",
        )
        no_supplier = PurchaseRequest(
            organization_id=1, supplier_id=foreign_supplier.id, requested_by_id=user.id,
            status="approved",
        )
        db.session.add_all([empty, no_supplier])
        db.session.flush()
        db.session.add(PurchaseRequestLine(
            request_id=no_supplier.id, organization_id=1, part_id=part.id,
            quantity=1, unit_cost=Decimal("2.00"),
        ))
        db.session.commit()
        empty_id, no_supplier_id = empty.id, no_supplier.id
        initial_quantity = part.quantidade
        with pytest.raises(ValueError, match="sem itens"):
            receive_purchase_request(empty_id, 1, user.id)
        with pytest.raises(ValueError, match="Fornecedor.*não pertence"):
            receive_purchase_request(no_supplier_id, 1, user.id)
        request = create_purchase_request(1, user.id, supplier.id, part.id, 1, "2.00")
        request.status = "approved"
        line = request.lines[0]
        lot = InventoryLot(
            organization_id=1, part_id=part.id, supplier_id=supplier.id, code="PRE-RECEBIDO",
            quantity=1, initial_quantity=1, unit_cost=2,
        )
        db.session.add(lot)
        db.session.flush()
        line.received_lot_id = lot.id
        db.session.commit()
        with pytest.raises(ValueError, match="já foi recebido"):
            receive_purchase_request(request.id, 1, user.id)
        request2 = create_purchase_request(1, user.id, supplier.id, part.id, 1, "2.00")
        request2.status = "approved"
        db.session.commit()
        part.ativo = False
        db.session.commit()
        with pytest.raises(ValueError, match="não está mais ativa"):
            receive_purchase_request(request2.id, 1, user.id)
        assert part.quantidade == initial_quantity
