"""Contratos dos indicadores executivos, limites e autorização do dashboard."""
from datetime import datetime, timedelta, timezone

import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import Configuracao, OrdemServico, Organization, OSPartAvulsa, Peca, Transacao, Usuario, os_pecas
from app.services.executive_dashboard import executive_financial_summary, operational_priorities

NOW = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)
START, END = datetime(2026, 11, 1), datetime(2026, 12, 1)


def test_projected_margin_preserves_historical_costs_and_calendar_scope(env):
    app, _, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada = START
        order.valor_servico, order.valor_pecas, order.desconto = 180, 50, 30
        order.horas_trabalho, order.custo_hora = 2, 30
        part = Peca.query.one()
        part.custo = 999
        db.session.execute(os_pecas.insert().values(os_id=order_id, peca_id=part.id,
            quantidade=2, valor_unitario=25, custo_unitario=20))
        db.session.add(Transacao(organization_id=1, os_id=order_id, tipo="receita",
            status="pago", valor=80, comissao_valor=8))
        db.session.add(OSPartAvulsa(os_id=order_id, nome="Cabo avulso", quantidade=2,
            custo_unitario=3, valor_unitario=5.5))
        for number, date, status, deleted in [
            (2, END, "recepcao", None),
            (3, START - timedelta(seconds=1), "recepcao", None),
            (4, START, "cancelado", None),
            (5, START, "recepcao", START),
        ]:
            db.session.add(OrdemServico(organization_id=1, numero=number,
                cliente_id=order.cliente_id, usuario_id=order.usuario_id,
                data_entrada=date, status=status, deletado_em=deleted, valor_servico=9999))
        db.session.add(Organization(id=2, nome="Outra", slug="executive-other"))
        db.session.flush()
        db.session.add(OrdemServico(organization_id=2, numero=1, cliente_id=order.cliente_id,
            usuario_id=order.usuario_id, data_entrada=START, valor_servico=9999))
        db.session.commit()
        result = executive_financial_summary(1, START, END, NOW)
        assert result == {"billed": 200, "projected_profit": 86, "projected_margin": 43,
            "overdue": 0, "order_count": 1}
        assert executive_financial_summary(999, START, END, NOW) == {
            "billed": 0, "projected_profit": 0, "projected_margin": 0,
            "overdue": 0, "order_count": 0}


def test_delinquency_is_current_and_excludes_cancelled_deleted_or_foreign_orders(env):
    app, _, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada = START
        db.session.add(Organization(id=2, nome="Outra", slug="debt-other"))
        db.session.flush()
        excluded = []
        for number, org, status, deleted in [(2, 1, "cancelado", None), (3, 1, "recepcao", START),
            (1, 2, "recepcao", None)]:
            other = OrdemServico(organization_id=org, numero=number, cliente_id=order.cliente_id,
                usuario_id=order.usuario_id, status=status, deletado_em=deleted)
            db.session.add(other)
            db.session.flush()
            excluded.append(other.id)
        for os_id in [order_id, None, *excluded]:
            db.session.add(Transacao(organization_id=1, os_id=os_id, tipo="receita", status="pendente",
                valor=25, criado_em=START - timedelta(days=30), data_vencimento=START))
        for org, kind, status, due in [(2, "receita", "pendente", START),
            (1, "despesa", "pendente", START), (1, "receita", "pago", START),
            (1, "receita", "cancelado", START), (1, "receita", "pendente", NOW.replace(tzinfo=None)),
            (1, "receita", "pendente", END), (1, "receita", "pendente", None)]:
            db.session.add(Transacao(organization_id=org, tipo=kind, status=status, valor=999, data_vencimento=due))
        db.session.commit()
        assert executive_financial_summary(1, START, END, NOW)["overdue"] == 50
        assert executive_financial_summary(2, START, END, NOW)["overdue"] == 999


def test_stalled_and_critical_priorities_have_explicit_scope_and_bounded_samples(env):
    app, _, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="priorities-other"))
        order = db.session.get(OrdemServico, order_id)
        order.atualizado_em = NOW.replace(tzinfo=None) - timedelta(days=7)
        db.session.flush()
        for number in range(2, 8):
            db.session.add(OrdemServico(organization_id=1, numero=number,
                cliente_id=order.cliente_id, usuario_id=order.usuario_id,
                atualizado_em=START, data_entrada=START))
            db.session.add(Peca(organization_id=1, nome=f"Crítica {number}", quantidade=0, estoque_minimo=0))
        for number, org, status, deleted, archived, updated in [
            (8, 1, "entregue", None, None, START), (9, 1, "cancelado", None, None, START),
            (10, 1, "recepcao", START, None, START), (11, 1, "recepcao", None, START, START),
            (12, 1, "recepcao", None, None, NOW.replace(tzinfo=None) - timedelta(days=7) + timedelta(seconds=1)),
            (1, 2, "recepcao", None, None, START),
        ]:
            db.session.add(OrdemServico(organization_id=org, numero=number,
                cliente_id=order.cliente_id, usuario_id=order.usuario_id, status=status,
                atualizado_em=updated, deletado_em=deleted, baixada_em=archived))
        for org, active, deleted in [(1, False, None), (1, True, START), (2, True, None)]:
            db.session.add(Peca(organization_id=org, nome="Excluída", quantidade=0, estoque_minimo=2,
                ativo=active, deletado_em=deleted))
        db.session.commit()
        result = operational_priorities(1, NOW)
        assert result["stalled_count"] == 7
        assert result["critical_count"] == 6
        assert len(result["stalled_orders"]) == len(result["critical_parts"]) == 5
        assert all(item.organization_id == 1 for item in result["stalled_orders"] + result["critical_parts"])
        assert operational_priorities(999, NOW) == {"stalled_count": 0, "stalled_orders": [],
            "critical_count": 0, "critical_parts": []}


@pytest.mark.parametrize("role,allowed", [("admin", True), ("financeiro", True),
    ("operacional", False), ("cadastro", False), ("consulta", False)])
def test_dashboard_financial_data_is_restricted_in_html(env, role, allowed, monkeypatch):
    if not allowed:
        def unexpected_finance_query(*args, **kwargs):
            pytest.fail("O painel consultou finanças para um perfil sem acesso.")

        monkeypatch.setattr("app.routes.pages.period_transaction_totals", unexpected_finance_query)
        monkeypatch.setattr("app.routes.pages.executive_financial_summary", unexpected_finance_query)
    app, client, order_id = env
    with app.app_context():
        user = Usuario.query.one()
        user.nivel = role
        config = Configuracao.query.one()
        config.alerta_caixa_minimo = 900000
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = state["perfil"] = role
    response = client.get("/app?period=hoje")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Visão executiva" in html
    assert "Ordens sem atualização" in html
    for label in ["Lucro projetado das OS", "Margem projetada das OS", "Inadimplência atual",
        "Resumo financeiro", "Caixa abaixo do mínimo", "Vendas hoje", "vencendo em breve"]:
        assert (label in html) == allowed, label


@pytest.mark.parametrize("role,extra,denied,allowed", [
    ("operacional", ["financeiro.view"], [], True),
    ("financeiro", [], ["financeiro.view"], False),
])
def test_dashboard_uses_actual_permission_overrides(env, role, extra, denied, allowed):
    app, client, _ = env
    with app.app_context():
        user = Usuario.query.one()
        user.nivel, user.permissoes_extra, user.permissoes_negadas = role, extra, denied
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = state["perfil"] = role
    response = client.get("/app")
    assert response.status_code == 200
    assert ("Lucro projetado das OS" in response.get_data(as_text=True)) == allowed
    assert ("Resumo financeiro" in response.get_data(as_text=True)) == allowed


def test_dashboard_today_excludes_tomorrows_payments(env, monkeypatch):
    from flask import template_rendered

    from app.routes import pages

    app, client, _ = env
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW if tz else NOW.replace(tzinfo=None)
    monkeypatch.setattr(pages, "datetime", Clock)
    with app.app_context():
        payment = Transacao.query.one()
        payment.criado_em = NOW.replace(tzinfo=None)
        payment.valor, payment.status = 11, "pago"
        db.session.add(Transacao(organization_id=1, tipo="receita", status="pago", valor=999,
            criado_em=datetime(2026, 11, 15)))
        db.session.commit()
    contexts = []
    def capture(sender, template, context, **kwargs):
        if template.name == "pages/dashboard.html":
            contexts.append(context)
    with template_rendered.connected_to(capture, app):
        response = client.get("/app?period=hoje")
    assert response.status_code == 200
    assert contexts[0]["receitas_mes"] == 11
    assert contexts[0]["vendas_dia"] == 11
