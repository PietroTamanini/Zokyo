"""Anonymous, one-time customer feedback over the existing public portal."""
import importlib
from datetime import date, datetime, timedelta, timezone

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import mysql
from test_completion_routes import env as env
from test_completion_routes import post as post

from app.extensions import db
from app.models import EventoLog, FeedbackAggregate, OrdemServico, Organization, PortalToken, Usuario
from app.services.customer_feedback import _aggregate_upsert_statement, satisfaction_summary, submit_customer_feedback
from app.services.portal import criar_link_portal


def _delivered_link(app, order_id, purpose="feedback"):
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.status = "entregue"
        db.session.commit()
        raw = criar_link_portal(order, db.session.get(Usuario, 1), purpose)
        db.session.commit()
        return raw


def _feedback_data(client, token, service="5", communication="4", recommend="sim"):
    client.get(f"/portal/os/{token}")
    with client.session_transaction() as state:
        csrf_token = state.get("_csrf_token") or "csrf-pages"
    return {"servico": service, "comunicacao": communication, "recomendaria": recommend, "_csrf_token": csrf_token}


def test_feedback_link_stores_only_monthly_aggregate_and_is_single_use(env):
    app, staff, order_id = env
    token = _delivered_link(app, order_id)
    customer = app.test_client()
    page = customer.get(f"/portal/os/{token}")
    body = page.get_data(as_text=True)
    assert page.status_code == 200
    assert page.headers["Cache-Control"] == "no-store, private"
    assert "name=\"servico\"" in body
    assert "#0001" not in body and "Comprovante" not in body

    submitted = customer.post(f"/portal/os/{token}", data=_feedback_data(customer, token))
    assert submitted.status_code == 302
    thanks = customer.get(submitted.location)
    assert "Obrigado pela avaliação" in thanks.get_data(as_text=True)
    assert customer.post(f"/portal/os/{token}", data=_feedback_data(customer, token)).status_code == 409
    with app.app_context():
        aggregate = FeedbackAggregate.query.one()
        assert (aggregate.response_count, aggregate.service_score_sum) == (1, 5)
        assert (aggregate.communication_score_sum, aggregate.recommend_count) == (4, 1)
        token_row = PortalToken.query.filter_by(purpose="feedback").one()
        assert token_row.usado_em is not None
        assert not {"os_id", "cliente_id", "comment", "service_score"}.intersection(FeedbackAggregate.__table__.columns.keys())
        assert all(event.operacao == "Avaliação de satisfação recebida" and not event.descricao
                   for event in EventoLog.query.filter_by(modulo="feedback").all())


@pytest.mark.parametrize(("service", "communication", "recommend"), [
    ("0", "4", "sim"), ("6", "4", "sim"), ("2.5", "4", "sim"),
    ("2", "0", "sim"), ("2", "6", "nao"), ("2", "3", "maybe"),
])
def test_invalid_feedback_values_do_not_consume_link(env, service, communication, recommend):
    app, _, order_id = env
    token = _delivered_link(app, order_id)
    customer = app.test_client()
    response = customer.post(f"/portal/os/{token}", data=_feedback_data(customer, token, service, communication, recommend))
    assert response.status_code == 409
    with app.app_context():
        assert FeedbackAggregate.query.count() == 0
        assert PortalToken.query.filter_by(purpose="feedback").one().usado_em is None


def test_feedback_requires_delivered_order_and_refuses_second_link_after_response(env):
    app, staff, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        raw = criar_link_portal(order, db.session.get(Usuario, 1), "feedback")
        db.session.commit()
    customer = app.test_client()
    assert customer.post(f"/portal/os/{raw}", data=_feedback_data(customer, raw)).status_code == 409
    with app.app_context():
        assert FeedbackAggregate.query.count() == 0
        db.session.get(OrdemServico, order_id).status = "entregue"
        db.session.commit()
    assert customer.post(f"/portal/os/{raw}", data=_feedback_data(customer, raw)).status_code == 302
    blocked = post(staff, f"/os/{order_id}/portal-link", {"purpose": "feedback"})
    assert blocked.status_code == 400
    assert "já recebeu" in blocked.get_data(as_text=True)


def test_feedback_link_generation_requires_delivered_order_and_staff_permission(env):
    app, staff, order_id = env
    blocked = post(staff, f"/os/{order_id}/portal-link", {"purpose": "feedback"})
    assert blocked.status_code == 400
    anonymous = app.test_client()
    with anonymous.session_transaction() as state:
        state["_csrf_token"] = "csrf-pages"
    assert anonymous.post(f"/os/{order_id}/portal-link", data={"purpose": "feedback", "_csrf_token": "csrf-pages"}).status_code in (302, 401)
    token = _delivered_link(app, order_id)
    assert token
    created = post(staff, f"/os/{order_id}/portal-link", {"purpose": "feedback"})
    assert created.status_code == 200
    assert "Link de avaliação" in created.get_data(as_text=True)


def test_feedback_refuses_expired_revoked_or_wrong_purpose_tokens(env):
    app, _, order_id = env
    raw = _delivered_link(app, order_id)
    with app.app_context():
        token = PortalToken.query.filter_by(purpose="feedback").one()
        token.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.session.commit()
        with pytest.raises(ValueError, match="expirou"):
            submit_customer_feedback(token, 5, 5, True)
        token.expira_em = datetime.now(timezone.utc) + timedelta(days=1)
        token.revogado_em = datetime.now(timezone.utc)
        db.session.commit()
        with pytest.raises(ValueError, match="expirou"):
            submit_customer_feedback(token, 5, 5, True)
        token.purpose = "tracking"
        token.revogado_em = None
        db.session.commit()
        with pytest.raises(ValueError, match="não permite"):
            submit_customer_feedback(token, 5, 5, True)
        assert FeedbackAggregate.query.count() == 0
    assert raw


@pytest.mark.parametrize(("service", "communication", "recommend", "message"), [
    (True, 4, True, "serviço"), (4, 4.0, True, "comunicação"),
    (4, 4, "sim", "recomendaria"),
])
def test_service_rejects_non_integer_scores_and_non_boolean_recommendation(env, service, communication, recommend, message):
    app, _, order_id = env
    _delivered_link(app, order_id)
    with app.app_context():
        token = PortalToken.query.filter_by(purpose="feedback").one()
        with pytest.raises(ValueError, match=message):
            submit_customer_feedback(token, service, communication, recommend)
        assert FeedbackAggregate.query.count() == 0


def test_unsupported_database_dialect_fails_closed_before_consuming_token(env, monkeypatch):
    app, _, order_id = env
    _delivered_link(app, order_id)
    with app.app_context():
        token = PortalToken.query.filter_by(purpose="feedback").one()
        monkeypatch.setattr(db.engine.dialect, "name", "unsupported")
        with pytest.raises(RuntimeError, match="inclusão atômica"):
            submit_customer_feedback(token, 4, 4, False)
        db.session.rollback()
        assert PortalToken.query.filter_by(purpose="feedback").one().usado_em is None
        assert FeedbackAggregate.query.count() == 0


def test_mysql_aggregate_uses_atomic_upsert_statement():
    values = {
        "organization_id": 1, "period_start": date(2026, 11, 1), "response_count": 1,
        "service_score_sum": 4, "communication_score_sum": 3, "recommend_count": 0,
    }
    statement = _aggregate_upsert_statement("mysql", values)
    compiled = str(statement.compile(dialect=mysql.dialect()))
    assert "ON DUPLICATE KEY UPDATE" in compiled
    assert "response_count" in compiled and "recommend_count" in compiled


def test_feedback_refuses_missing_token_deleted_order_and_cross_tenant_link(env):
    app, _, order_id = env
    _delivered_link(app, order_id)
    with app.app_context():
        token = PortalToken.query.filter_by(purpose="feedback").one()
        db.session.delete(token)
        db.session.flush()
        with pytest.raises(ValueError, match="expirou"):
            submit_customer_feedback(token, 5, 5, True)
        db.session.rollback()

        token = PortalToken.query.filter_by(purpose="feedback").one()
        order = db.session.get(OrdemServico, order_id)
        order.deletado_em = datetime.now(timezone.utc)
        db.session.commit()
        with pytest.raises(ValueError, match="entrega"):
            submit_customer_feedback(token, 5, 5, True)

        order.deletado_em = None
        db.session.add(Organization(id=2, nome="Outra", slug="outra"))
        token.organization_id = 2
        db.session.commit()
        with pytest.raises(ValueError, match="entrega"):
            submit_customer_feedback(token, 5, 5, True)
        assert FeedbackAggregate.query.count() == 0


def test_feedback_aggregate_is_scoped_to_org_and_last_twelve_calendar_months(env):
    app, _, _ = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="outra"))
        db.session.flush()
        db.session.add_all([
            FeedbackAggregate(organization_id=1, period_start=date(2026, 1, 1), response_count=5, service_score_sum=20, communication_score_sum=15, recommend_count=3),
            FeedbackAggregate(organization_id=1, period_start=date(2025, 12, 1), response_count=10, service_score_sum=10, communication_score_sum=10, recommend_count=0),
            FeedbackAggregate(organization_id=2, period_start=date(2026, 1, 1), response_count=5, service_score_sum=25, communication_score_sum=20, recommend_count=5),
        ])
        db.session.commit()
        summary = satisfaction_summary(1, date(2026, 12, 31))
        assert summary == {"responses": 5, "suppressed": False, "service_average": 4.0,
            "communication_average": 3.0, "recommend_percent": 60.0, "months": 12}
        assert satisfaction_summary(2, date(2026, 12, 31))["recommend_percent"] == 100.0
        assert satisfaction_summary(1, date(2025, 12, 31))["service_average"] == 1.0
        assert satisfaction_summary(1, date(2024, 12, 31)) == {
            "responses": 0, "suppressed": False, "service_average": None, "communication_average": None,
            "recommend_percent": None, "months": 12,
        }


def test_non_feedback_tokens_never_open_feedback_form(env):
    app, _, order_id = env
    raw = _delivered_link(app, order_id, "tracking")
    response = app.test_client().get(f"/portal/os/{raw}")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "name=\"servico\"" not in body
    assert "anônima" not in body


def test_reports_show_satisfaction_summary_for_company(env):
    app, staff, _ = env
    empty = staff.get("/relatorios")
    assert empty.status_code == 200
    assert "0 avaliações anônimas" in empty.get_data(as_text=True)
    with app.app_context():
        db.session.add(FeedbackAggregate(
            organization_id=1, period_start=datetime.now(timezone.utc).date().replace(day=1),
            response_count=5, service_score_sum=23, communication_score_sum=18, recommend_count=4,
        ))
        db.session.commit()
    populated = staff.get("/relatorios")
    body = populated.get_data(as_text=True)
    assert populated.status_code == 200
    assert "4.60" in body and "3.60" in body and "80.0%" in body


def test_feedback_migration_constraints_and_data_preserving_downgrade():
    migration = importlib.import_module("migrations.versions.20261116_0063_anonymous_customer_feedback")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE organizations (id INTEGER PRIMARY KEY)"))
        connection.execute(sa.text("INSERT INTO organizations (id) VALUES (1)"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        columns = {column["name"] for column in sa.inspect(connection).get_columns("feedback_aggregates")}
        assert columns == {
            "id", "organization_id", "period_start", "response_count", "service_score_sum",
            "communication_score_sum", "recommend_count",
        }
        with pytest.raises(sa.exc.IntegrityError):
            with connection.begin_nested():
                connection.execute(sa.text(
                    "INSERT INTO feedback_aggregates VALUES (1, 1, '2026-11-01', 1, 0, 3, 1)"
                ))
        connection.execute(sa.text(
            "INSERT INTO feedback_aggregates VALUES (1, 1, '2026-11-01', 1, 5, 3, 1)"
        ))
        with Operations.context(context):
            with pytest.raises(RuntimeError, match="Downgrade recusado"):
                migration.downgrade()
        assert "feedback_aggregates" in sa.inspect(connection).get_table_names()
        connection.execute(sa.text("DELETE FROM feedback_aggregates"))
        with Operations.context(context):
            migration.downgrade()
        assert "feedback_aggregates" not in sa.inspect(connection).get_table_names()
    engine.dispose()
