"""Indicadores locais: validade, quantidades consumidas e duração efetiva por técnico."""
from datetime import datetime, timedelta, timezone

from flask import template_rendered
from test_completion_routes import env as env

from app.extensions import db
from app.models import InventoryLot, OrdemServico, Organization, Peca, Transacao, Usuario, os_pecas
from app.services.executive_dashboard import stock_expiry
from app.services.financial_analytics import most_performed_services, most_used_parts_for_period


def test_stock_expiry_excludes_empty_inactive_foreign_or_inconsistent_lots(env):
    app, client, _ = env
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="expiry-other"))
        db.session.flush()
        part = Peca.query.one()
        foreign = Peca(organization_id=2, nome="Outra peça", quantidade=10)
        inactive = Peca(organization_id=1, nome="Inativa", ativo=False)
        deleted = Peca(organization_id=1, nome="Excluída", deletado_em=now)
        db.session.add_all([foreign, inactive, deleted])
        db.session.flush()
        for number, delta in enumerate([-1, 0, 1, 30, 31]):
            db.session.add(InventoryLot(organization_id=1, part_id=part.id, code=f"Prazo-{number}",
                quantity=1, initial_quantity=1, unit_cost=1, expires_at=now + timedelta(days=delta)))
        for number, org, piece, active, quantity, expiration in [
            (10, 1, part, False, 1, now), (11, 1, part, True, 0, now),
            (12, 2, part, True, 1, now), (13, 1, foreign, True, 1, now),
            (14, 1, inactive, True, 1, now), (15, 1, deleted, True, 1, now),
            (16, 1, part, True, 1, None),
        ]:
            db.session.add(InventoryLot(organization_id=org, part_id=piece.id, code=f"Excluído-{number}",
                active=active, quantity=quantity, initial_quantity=1, unit_cost=1, expires_at=expiration))
        db.session.commit()
        summary = stock_expiry(1, now)
        assert summary["expired"] == summary["expiring"] == 2
        assert [item.code for item in summary["lots"]] == [f"Prazo-{i}" for i in range(4)]
        assert stock_expiry(999, now) == {"expired": 0, "expiring": 0, "lots": []}
    assert "Validade dos lotes" in client.get("/app").get_data(as_text=True)


def test_parts_ranking_counts_units_and_ignores_cross_tenant_associations(env):
    app, client, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="ranking-other"))
        db.session.flush()
        order = db.session.get(OrdemServico, order_id)
        first = Peca.query.one()
        second = Peca(organization_id=1, nome="Mais utilizada", quantidade=10)
        foreign = Peca(organization_id=2, nome="Segredo", quantidade=10)
        db.session.add_all([second, foreign])
        db.session.flush()
        for part, quantity in [(first, 1), (second, 8), (foreign, 99)]:
            db.session.execute(os_pecas.insert().values(os_id=order_id, peca_id=part.id,
                quantidade=quantity, valor_unitario=1, custo_unitario=1))
        db.session.commit()
        assert most_performed_services([order], 1) == [{"nome": "Mais utilizada", "quantidade": 8}]
        assert most_performed_services([]) == []
    html = client.get("/app").get_data(as_text=True)
    assert '<span>Mais utilizada</span><strong>8 <small>unidades</small></strong>' in html
    assert "Segredo" not in html


def test_period_parts_ranking_uses_half_open_dates_and_tenant_scope(env):
    app, _client, order_id = env
    start = datetime(2026, 11, 1)
    end = datetime(2026, 12, 1)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="ranking-period-other"))
        db.session.flush()
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada = start
        part = Peca.query.one()
        foreign = Peca(organization_id=2, nome="Peça alheia", quantidade=10)
        db.session.add(foreign)
        db.session.flush()
        db.session.execute(os_pecas.insert().values(os_id=order_id, peca_id=part.id,
            quantidade=4, valor_unitario=1, custo_unitario=1))
        db.session.execute(os_pecas.insert().values(os_id=order_id, peca_id=foreign.id,
            quantidade=99, valor_unitario=1, custo_unitario=1))
        db.session.commit()
        assert most_used_parts_for_period(1, start, end) == [{"nome": part.nome, "quantidade": 4}]
        assert most_used_parts_for_period(1, end, end + timedelta(days=1)) == []


def test_productivity_average_uses_real_departure_and_ignores_cancelled_archived_workload(env, monkeypatch):
    from app.routes import pages
    from app.services.financial_analytics import _period_date_range

    fixed_now = datetime(2026, 11, 14, 12)
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_now.replace(tzinfo=tz)
    monkeypatch.setattr(pages, "datetime", FixedDateTime)
    monkeypatch.setattr(pages, "_period_date_range", lambda period: _period_date_range(period, fixed_now))
    app, client, order_id = env
    start = fixed_now.replace(hour=0, minute=0, second=0, microsecond=0)
    with app.app_context():
        original = db.session.get(OrdemServico, order_id)
        original.tecnico_nome = "Técnico"
        original.status = "entregue"
        original.data_entrada = start
        original.data_saida = start + timedelta(hours=4)
        for number, status, departure, archived in [
            (2, "entregue", start + timedelta(hours=8), None),
            (3, "entregue", start - timedelta(hours=1), None),
            (4, "entregue", None, None),
            (5, "cancelado", None, None),
            (6, "em_reparo", None, start),
            (7, "em_reparo", None, None),
        ]:
            db.session.add(OrdemServico(organization_id=1, numero=number, cliente_id=original.cliente_id,
                usuario_id=original.usuario_id, tecnico_nome="Técnico", status=status,
                data_entrada=start, data_saida=departure, baixada_em=archived,
                data_prev=start - timedelta(days=1)))
        payment = Transacao.query.one()
        payment.os_id, payment.status, payment.valor = order_id, "pago", 777
        db.session.commit()
    contexts = []
    def capture(sender, template, context, **kwargs):
        if template.name == "pages/produtividade.html":
            contexts.append(context)
    with template_rendered.connected_to(capture, app):
        response = client.get("/produtividade?period=hoje")
    assert response.status_code == 200
    data = contexts[-1]
    tech = data["by_tech"]["Técnico"]
    assert tech["tempo_medio_horas"] == 6
    assert tech["concluidas_com_tempo"] == 2
    assert tech["abertas"] == data["total_open"] == 1
    assert tech["atrasadas"] == data["total_overdue"] == 1
    assert tech["receita"] == 777
    with app.app_context():
        db.session.get(Usuario, 1).nivel = "operacional"
        db.session.commit()
    with client.session_transaction() as state:
        state["nivel"] = state["perfil"] = "operacional"
    html = client.get("/produtividade").get_data(as_text=True)
    assert "Recebimentos das OS selecionadas" not in html
    assert "Tempo médio" in html
    with template_rendered.connected_to(capture, app):
        assert client.get("/produtividade?period=last_year").status_code == 200
    assert contexts[-1]["by_tech"] == {}


def test_financial_comparison_has_adjacent_half_open_periods_and_tenant_scope(env):
    from datetime import datetime

    from app.services.financial_analytics import compare_financial_periods

    app, client, order_id = env
    start, end = datetime(2026, 11, 1), datetime(2026, 11, 11)
    previous = datetime(2026, 10, 22)
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="comparison-other"))
        db.session.flush()
        for org, timestamp, kind, status, value in [
            (1, previous, "receita", "pago", 10), (1, previous, "despesa", "pendente", 4),
            (1, start, "receita", "pendente", 30), (1, start, "despesa", "pago", 5),
            (1, end, "receita", "pago", 999), (2, start, "receita", "pago", 999),
            (1, start, "receita", "cancelado", 999),
        ]:
            db.session.add(Transacao(organization_id=org, criado_em=timestamp, tipo=kind, status=status, valor=value))
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada = start
        db.session.commit()
        result = compare_financial_periods(1, start, end)
        assert result["current"] == {"receitas": 30, "despesas": 5, "saldo": 25, "ordens": 1}
        assert result["previous"] == {"receitas": 10, "despesas": 4, "saldo": 6, "ordens": 0}
        assert result["delta"] == {"receitas": 20, "despesas": 1, "saldo": 19, "ordens": 1}
        assert result["previous_start"] == previous.date()
        assert result["previous_last"] == (start - timedelta(days=1)).date()
        assert compare_financial_periods(999, start, end)["current"]["receitas"] == 0
        edge = compare_financial_periods(1, datetime.min, datetime(1, 1, 2))
        assert edge["previous_last"] is None
        assert edge["previous"]["ordens"] == 0
        import pytest
        with pytest.raises(ValueError):
            compare_financial_periods(1, end, start)
    html = client.get("/relatorios?inicio=2026-11-01&fim=2026-11-10").get_data(as_text=True)
    assert "Comparativo entre períodos" in html
    response = client.get("/relatorios/gerencial.xlsx?inicio=2026-11-01&fim=2026-11-10")
    assert response.status_code == 200
    from io import BytesIO

    from openpyxl import load_workbook
    workbook = load_workbook(BytesIO(response.data), read_only=True)
    assert list(workbook["Comparativo"].values)[2] == ("receitas", 30, 10, 20)
    workbook.close()
    assert client.get("/relatorios/gerencial.pdf?inicio=2026-11-01&fim=2026-11-10").status_code == 200
