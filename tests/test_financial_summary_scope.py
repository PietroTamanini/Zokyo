"""Explicit organization and half-open calendar bounds apply to all totals."""
from datetime import datetime

from app import create_app
from app.extensions import db
from app.models import Organization, Transacao
from app.services.financial_analytics import period_financial_summary


def test_financial_totals_are_scoped_without_request_context():
    app = create_app("development")
    app.config.update(TESTING=True)
    start, end = datetime(2026, 1, 1), datetime(2026, 2, 1)
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="summary-one"), Organization(id=2, nome="Two", slug="summary-two")])
        db.session.flush()
        for organization_id, amount in [(1, 10), (2, 1000)]:
            for tipo, status in [("receita", "pago"), ("despesa", "pago"), ("receita", "pendente"), ("despesa", "pendente")]:
                db.session.add(Transacao(organization_id=organization_id, tipo=tipo, status=status, valor=amount, criado_em=start, data_vencimento=start))
        db.session.add(Transacao(organization_id=1, tipo="receita", status="pendente", valor=500, criado_em=end, data_vencimento=start))
        db.session.commit()
        first = period_financial_summary(1, start, end)
        second = period_financial_summary(2, start, end)
        assert first["receitas"] == 10
        assert first["despesas"] == 10
        assert first["a_receber"] == 10
        assert first["a_pagar"] == 10
        assert second["receitas"] == 1000
        assert second["despesas"] == 1000
        assert second["a_receber"] == 1000
        assert second["a_pagar"] == 1000
        assert period_financial_summary(999, start, end)["receitas"] == 0
        db.session.remove()
        db.drop_all()
