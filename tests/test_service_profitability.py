from datetime import datetime

import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import (
    Cliente,
    DefeitoPadrao,
    OrdemServico,
    Organization,
    ServiceExecution,
    Transacao,
    Usuario,
)
from app.services.service_profitability import rank_service_profitability


def test_service_api_records_catalog_snapshot_and_scopes_catalog_to_tenant(env):
    app, client, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra assistência", slug="service-other"))
        foreign_user = Usuario(
            organization_id=2, nome="Admin externo", email="service-admin-other@example.com", nivel="admin",
        )
        foreign_user.set_senha("Senha!123")
        foreign_client = Cliente(organization_id=2, nome="Cliente externo")
        foreign = DefeitoPadrao(
            organization_id=2, tipo_aparelho="Notebook", sintoma="Troca de placa", ativo=True,
        )
        db.session.add_all([foreign_user, foreign_client, foreign])
        db.session.flush()
        foreign_order = OrdemServico(
            organization_id=2, numero=1, cliente_id=foreign_client.id,
            usuario_id=foreign_user.id, status="recepcao",
        )
        db.session.add(foreign_order)
        db.session.commit()
        foreign_id, foreign_order_id = foreign.id, foreign_order.id

    assert client.get(f"/api/v1/os/{foreign_order_id}/servicos").status_code == 404
    assert client.put(f"/api/v1/os/{foreign_order_id}/desconto", json={"desconto": 5},
        headers={"X-CSRFToken": "csrf-pages"}).status_code == 404
    assert client.post(f"/api/v1/os/{foreign_order_id}/servicos", json={
        "descricao": "Tentativa cross-tenant", "valor": 10,
    }, headers={"X-CSRFToken": "csrf-pages"}).status_code == 404
    denied = client.post(f"/api/v1/os/{order_id}/servicos", json={
        "servico_id": foreign_id, "quantidade": 1, "preco": 80,
    }, headers={"X-CSRFToken": "csrf-pages"})
    assert denied.status_code == 404
    created = client.post(f"/api/v1/os/{order_id}/servicos", json={
        "descricao": "Diagnóstico", "quantidade": 2, "preco": 40,
    }, headers={"X-CSRFToken": "csrf-pages"})
    assert created.status_code == 200
    assert created.json["servico_executado"]["valor_total"] == 80
    listed = client.get(f"/api/v1/os/{order_id}/servicos")
    assert listed.status_code == 200
    assert listed.json["items"] == [created.json["servico_executado"]]
    report = client.get("/relatorios/rentabilidade-servicos?inicio=2026-01-01&fim=2026-12-31")
    assert report.status_code == 200 and b"Diagn\xc3\xb3stico" in report.data
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        assert order.valor_servico == 180
        assert ServiceExecution.query.filter_by(order_id=order_id).count() == 1


def test_service_profitability_allocates_costs_and_excludes_cancelled_deleted_and_foreign_data(env):
    app, _, order_id = env
    start = datetime(2026, 11, 1)
    end = datetime(2026, 12, 1)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra assistência", slug="profit-other"))
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada = datetime(2026, 11, 5)
        order.status = "entregue"
        order.valor_servico = 100
        order.valor_pecas = 50
        order.desconto = 10
        order.horas_trabalho = 2
        order.custo_hora = 5
        repair = DefeitoPadrao(
            organization_id=1, tipo_aparelho="Notebook", sintoma="Troca de tela", ativo=True,
        )
        canceled = OrdemServico(
            organization_id=1, numero=2, cliente_id=order.cliente_id,
            usuario_id=order.usuario_id, status="cancelado", data_entrada=datetime(2026, 11, 6),
        )
        deleted = OrdemServico(
            organization_id=1, numero=3, cliente_id=order.cliente_id,
            usuario_id=order.usuario_id, status="entregue", data_entrada=datetime(2026, 11, 7),
            deletado_em=datetime(2026, 11, 8),
        )
        foreign_client = Cliente(organization_id=2, nome="Cliente da outra")
        foreign_user = Usuario(
            organization_id=2, nome="Admin outra", email="profit-admin-other@example.com", nivel="admin",
        )
        foreign_user.set_senha("Senha!123")
        db.session.add_all([repair, canceled, deleted, foreign_client, foreign_user])
        db.session.flush()
        commission = Transacao(
            organization_id=1, os_id=order.id, tipo="receita", categoria="servico",
            descricao="Recebimento", valor=10, status="pago", comissao_valor=2,
        )
        lines = [
            ServiceExecution(
                organization_id=1, order_id=order.id, catalog_service_id=repair.id,
                service_name="Tela substituída", quantity=2, unit_price=50,
            ),
            ServiceExecution(
                organization_id=1, order_id=canceled.id, service_name="Cancelado",
                quantity=1, unit_price=100,
            ),
            ServiceExecution(
                organization_id=1, order_id=deleted.id, service_name="Excluído",
                quantity=1, unit_price=100,
            ),
            ServiceExecution(
                organization_id=2, order_id=order.id, service_name="Vazamento cross-tenant",
                quantity=1, unit_price=1000,
            ),
        ]
        db.session.add_all([commission, *lines])
        db.session.commit()

        rows = rank_service_profitability(1, start, end)
        assert len(rows) == 1
        assert rows[0]["nome"] == "Tela substituída"
        assert rows[0]["quantidade"] == 2 and rows[0]["ordens"] == 1
        assert rows[0]["faturamento"] == 100
        # (R$ 10 labor + R$ 2 commission + R$ 10 discount) * 100 / R$ 150 order gross.
        assert rows[0]["custo_rateado"] == 14.67
        assert rows[0]["lucro_estimado"] == 85.33
        assert rows[0]["margem_percentual"] == 85.33


@pytest.mark.parametrize("limit", [True, 0, 501, "10"])
def test_service_profitability_rejects_invalid_limits(env, limit):
    app, _, _ = env
    with app.app_context(), pytest.raises(ValueError, match="limite"):
        rank_service_profitability(1, datetime(2026, 1, 1), datetime(2027, 1, 1), limit=limit)


def test_service_profitability_empty_period_returns_no_ranked_services(env):
    app, _, _ = env
    with app.app_context():
        assert rank_service_profitability(1, datetime(2020, 1, 1), datetime(2020, 2, 1)) == []
