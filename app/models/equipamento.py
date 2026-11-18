"""Cadastro independente de aparelhos e agenda local de manutenção."""
from datetime import datetime, timezone

from app.extensions import db


class Equipamento(db.Model):
    __tablename__ = "equipamentos"
    __table_args__ = (
        db.Index("ix_equipamentos_org_cliente", "organization_id", "cliente_id"),
        db.Index("ix_equipamentos_org_serie", "organization_id", "numero_serie"),
        db.Index("ix_equipamentos_org_manutencao", "organization_id", "ativo", "proxima_manutencao"),
    )

    id = db.Column(db.Integer, primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    tipo_aparelho = db.Column(db.String(100), nullable=False)
    marca = db.Column(db.String(100))
    modelo = db.Column(db.String(100))
    numero_serie = db.Column(db.String(100))
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    intervalo_manutencao_dias = db.Column(db.Integer)
    proxima_manutencao = db.Column(db.Date)
    ultima_manutencao = db.Column(db.Date)
    criado_em = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    cliente = db.relationship("Cliente", backref=db.backref("equipamentos", lazy=True))
