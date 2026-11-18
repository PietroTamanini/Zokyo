"""Accept one-time feedback links while retaining only anonymous monthly totals."""
from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.extensions import db
from app.models import FeedbackAggregate, OrdemServico, PortalToken, registrar


def satisfaction_summary(organization_id: int, today: date | None = None) -> dict:
    today = today or datetime.now(timezone.utc).date()
    month = today.month - 11
    year = today.year + (month - 1) // 12
    first_month = date(year, (month - 1) % 12 + 1, 1)
    totals = db.session.query(
        func.coalesce(func.sum(FeedbackAggregate.response_count), 0),
        func.coalesce(func.sum(FeedbackAggregate.service_score_sum), 0),
        func.coalesce(func.sum(FeedbackAggregate.communication_score_sum), 0),
        func.coalesce(func.sum(FeedbackAggregate.recommend_count), 0),
    ).filter(
        FeedbackAggregate.organization_id == organization_id,
        FeedbackAggregate.period_start >= first_month,
        FeedbackAggregate.period_start <= today.replace(day=1),
    ).one()
    count = int(totals[0] or 0)
    suppressed = 0 < count < 5
    visible_count = None if suppressed else count
    return {
        "responses": visible_count,
        "suppressed": suppressed,
        "service_average": round(float(totals[1]) / count, 2) if count >= 5 else None,
        "communication_average": round(float(totals[2]) / count, 2) if count >= 5 else None,
        "recommend_percent": round(float(totals[3]) / count * 100, 1) if count >= 5 else None,
        "months": 12,
    }


def feedback_already_received(os_id: int, organization_id: int) -> bool:
    return db.session.execute(
        select(PortalToken.id).where(
            PortalToken.os_id == os_id,
            PortalToken.organization_id == organization_id,
            PortalToken.purpose == "feedback",
            PortalToken.usado_em.is_not(None),
        ).execution_options(include_all_tenants=True).limit(1)
    ).first() is not None


def _aggregate_upsert_statement(dialect: str, values: dict):
    table = FeedbackAggregate.__table__
    fields = ("response_count", "service_score_sum", "communication_score_sum", "recommend_count")
    if dialect == "sqlite":
        insert_stmt = sqlite_insert(FeedbackAggregate).values(**values)
        return insert_stmt.on_conflict_do_update(
            index_elements=["organization_id", "period_start"],
            set_={key: getattr(table.c, key) + getattr(insert_stmt.excluded, key) for key in fields},
        )
    if dialect in {"mysql", "mariadb"}:
        insert_stmt = mysql_insert(FeedbackAggregate).values(**values)
        return insert_stmt.on_duplicate_key_update(**{
            key: getattr(table.c, key) + getattr(insert_stmt.inserted, key) for key in fields
        })
    raise RuntimeError("Banco não oferece inclusão atômica dos indicadores de satisfação.")


def submit_customer_feedback(token: PortalToken, service_score, communication_score, recommend) -> None:
    if token.purpose != "feedback":
        raise ValueError("Este link não permite avaliar o atendimento.")
    if type(service_score) is not int or not 1 <= service_score <= 5:
        raise ValueError("Avalie o serviço com uma nota de 1 a 5.")
    if type(communication_score) is not int or not 1 <= communication_score <= 5:
        raise ValueError("Avalie a comunicação com uma nota de 1 a 5.")
    if type(recommend) is not bool:
        raise ValueError("Informe se recomendaria a assistência.")

    # Serializa links diferentes emitidos para a mesma OS e impede segunda resposta.
    order = db.session.execute(
        select(OrdemServico).where(
            OrdemServico.id == token.os_id,
            OrdemServico.organization_id == token.organization_id,
            OrdemServico.deletado_em.is_(None),
        ).execution_options(include_all_tenants=True).with_for_update()
    ).scalar_one_or_none()
    if not order or order.status != "entregue":
        raise ValueError("A avaliação fica disponível após a entrega da OS.")

    locked_token = db.session.execute(
        select(PortalToken).where(
            PortalToken.id == token.id,
            PortalToken.organization_id == token.organization_id,
        ).execution_options(include_all_tenants=True).with_for_update()
    ).scalar_one_or_none()
    if not locked_token or not locked_token.valido:
        raise ValueError("Este link expirou ou foi revogado.")
    if locked_token.usado_em or feedback_already_received(order.id, order.organization_id):
        raise ValueError("Esta OS já recebeu uma avaliação.")

    now = datetime.now(timezone.utc)
    period = now.date().replace(day=1)
    values = {
        "organization_id": order.organization_id,
        "period_start": period,
        "response_count": 1,
        "service_score_sum": service_score,
        "communication_score_sum": communication_score,
        "recommend_count": int(recommend),
    }
    statement = _aggregate_upsert_statement(db.engine.dialect.name, values)
    db.session.execute(statement)

    locked_token.usado_em = now
    registrar("criacao", "feedback", "Avaliação de satisfação recebida", organization_id=order.organization_id)
