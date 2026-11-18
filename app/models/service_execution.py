from datetime import datetime, timezone

from app.extensions import db


class ServiceExecution(db.Model):
    __tablename__ = "service_executions"
    __table_args__ = (
        db.CheckConstraint("quantity > 0", name="ck_service_execution_quantity_positive"),
        db.CheckConstraint("unit_price >= 0", name="ck_service_execution_unit_price_nonnegative"),
        db.Index("ix_service_exec_org_order", "organization_id", "order_id"),
        db.Index("ix_service_exec_org_catalog", "organization_id", "catalog_service_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False)
    catalog_service_id = db.Column(db.Integer, db.ForeignKey("defeitos_padrao.id", ondelete="SET NULL"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"))
    service_name = db.Column(db.String(300), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "servico_id": self.catalog_service_id,
            "descricao": self.service_name,
            "quantidade": self.quantity,
            "valor_unitario": float(self.unit_price or 0),
            "valor_total": round(float(self.unit_price or 0) * self.quantity, 2),
            "criado_em": self.created_at.isoformat() if self.created_at else None,
        }
