"""Pedidos internos de compra de estoque, com aprovação e recebimento auditáveis."""
from datetime import datetime, timezone

from app.extensions import db


def _now():
    return datetime.now(timezone.utc)


class PurchaseRequest(db.Model):
    __tablename__ = "purchase_requests"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('requested', 'approved', 'rejected', 'received')",
            name="ck_purchase_request_status",
        ),
        db.Index("ix_purchase_requests_org_status_created", "organization_id", "status", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("fornecedores.id"), nullable=False, index=True)
    requested_by_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    decided_by_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    received_by_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    status = db.Column(
        db.String(20), nullable=False, default="requested", server_default="requested", index=True,
    )
    notes = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    decided_at = db.Column(db.DateTime)
    received_at = db.Column(db.DateTime)

    supplier = db.relationship("Fornecedor")
    requested_by = db.relationship("Usuario", foreign_keys=[requested_by_id])
    decided_by = db.relationship("Usuario", foreign_keys=[decided_by_id])
    received_by = db.relationship("Usuario", foreign_keys=[received_by_id])
    lines = db.relationship(
        "PurchaseRequestLine", back_populates="request", cascade="all, delete-orphan",
        order_by="PurchaseRequestLine.id",
    )


class PurchaseRequestLine(db.Model):
    __tablename__ = "purchase_request_lines"
    __table_args__ = (
        db.UniqueConstraint("request_id", "part_id", name="uq_purchase_request_part"),
        db.UniqueConstraint("received_lot_id", name="uq_purchase_request_lines_received_lot_id"),
        db.CheckConstraint("quantity > 0", name="ck_purchase_request_line_quantity"),
        db.CheckConstraint("unit_cost >= 0", name="ck_purchase_request_line_cost"),
    )

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(
        db.Integer, db.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False, index=True)
    part_id = db.Column(db.Integer, db.ForeignKey("pecas.id"), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(db.Numeric(10, 2), nullable=False)
    received_lot_id = db.Column(db.Integer, db.ForeignKey("inventory_lots.id"))

    request = db.relationship("PurchaseRequest", back_populates="lines")
    part = db.relationship("Peca")
    received_lot = db.relationship("InventoryLot")
