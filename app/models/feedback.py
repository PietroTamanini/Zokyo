"""Agregados mensais de satisfação, sem vínculo com cliente ou OS."""
from app.extensions import db


class FeedbackAggregate(db.Model):
    __tablename__ = "feedback_aggregates"
    __table_args__ = (
        db.UniqueConstraint("organization_id", "period_start", name="uq_feedback_org_period"),
        db.CheckConstraint("response_count > 0", name="ck_feedback_count_positive"),
        db.CheckConstraint(
            "service_score_sum >= response_count AND service_score_sum <= response_count * 5",
            name="ck_feedback_service_score_range",
        ),
        db.CheckConstraint(
            "communication_score_sum >= response_count AND communication_score_sum <= response_count * 5",
            name="ck_feedback_communication_score_range",
        ),
        db.CheckConstraint("recommend_count >= 0 AND recommend_count <= response_count", name="ck_feedback_recommend_range"),
    )

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    period_start = db.Column(db.Date, nullable=False)
    response_count = db.Column(db.Integer, nullable=False)
    service_score_sum = db.Column(db.Integer, nullable=False)
    communication_score_sum = db.Column(db.Integer, nullable=False)
    recommend_count = db.Column(db.Integer, nullable=False)
