"""
models/ordem_servico.py
-----------------------
Ordem de Serviço (OS) — coração do sistema.
"""

from datetime import datetime, timezone

from sqlalchemy import case, event, text, update

from app.extensions import db

from .empresa import Organization

os_pecas = db.Table(
    "os_pecas",
    db.Column("os_id",        db.Integer, db.ForeignKey("ordens_servico.id"), primary_key=True),
    db.Column("peca_id",      db.Integer, db.ForeignKey("pecas.id"),          primary_key=True),
    db.Column("quantidade",    db.Integer,       default=1, nullable=False),
    db.Column("valor_unitario",db.Numeric(10,2), default=0),
    db.Column("custo_unitario",db.Numeric(10,2), nullable=True),
    db.Column("link_compra",   db.String(1000)),
)

# Fix #04: "cancelado" adicionado à tupla
STATUS_OS = (
    "aguardando_coleta", "aguardando_montagem", "aguardando_chegada_peca",
    "aguardando_aprovacao", "aguardando_avaliacao", "pronto", "entregue",
    "entregar", "em_analise", "em_testes", "orcamento_aprovado",
    "orcamento_reprovado", "sem_conserto", "aparelho_descartado",
    "recepcao", "em_reparo", "cancelado",
)

# Fix #24: dicionário de rótulos centralizado aqui — importe nos outros módulos
STATUS_OS_LABELS = {
    "aguardando_coleta":       "Aguardando Coleta",
    "aguardando_montagem":     "Aguardando Montagem",
    "aguardando_chegada_peca": "Aguardando Chegada de Peça",
    "aguardando_aprovacao":    "Aguardando Aprovação do Orçamento",
    "aguardando_avaliacao":    "Aguardando Avaliação",
    "pronto":                  "Aparelho Pronto",
    "entregue":                "Aparelho Retirado",
    "entregar":                "Entregar",
    "em_analise":              "Em Avaliação",
    "em_testes":               "Em Testes",
    "orcamento_aprovado":      "Orçamento Aprovado",
    "orcamento_reprovado":     "Orçamento Reprovado",
    "sem_conserto":            "Sem Conserto",
    "aparelho_descartado":     "Aparelho Descartado",
    "recepcao":                "Recepção",
    "em_reparo":               "Em Reparo",
    "cancelado":               "Cancelado",
}

# Etapa 08: mapeamento visual de status para a consulta pública de OS.
# Cada status real do banco ganha um "destino" operacional usado na linha do tempo.
STATUS_OS_VISUAL = {
    "recepcao":             {"label": "Recebida",         "etapa": 1, "destino": "recepcao"},
    "em_analise":           {"label": "Em diagnóstico",   "etapa": 2, "destino": "diagnostico"},
    "aguardando_aprovacao": {"label": "Aguardando aprovação", "etapa": 3, "destino": "aprovacao"},
    "em_reparo":            {"label": "Em manutenção",     "etapa": 4, "destino": "reparo"},
    "pronto":               {"label": "Pronta para retirada", "etapa": 5, "destino": "pronto"},
    "entregue":             {"label": "Entregue",          "etapa": 6, "destino": "entregue"},
    "cancelado":            {"label": "Cancelado",         "etapa": 0, "destino": "cancelado"},
}


def status_visual(status) -> dict:
    """Retorna o mapeamento visual (label/etapa/destino) de um status real de OS."""
    visual = STATUS_OS_VISUAL.get(status)
    if visual:
        return visual
    return {
        "label": STATUS_OS_LABELS.get(status, status or "Em análise"),
        "etapa": 0,
        "destino": status or "indefinido",
    }


def proximo_numero_os(organization_id: int = 1) -> int:
    result = db.session.execute(
        update(Organization)
        .where(Organization.id == organization_id)
        .values(next_os_number=Organization.next_os_number + 1)
    )
    if result.rowcount != 1:
        raise LookupError(f"Empresa {organization_id} não encontrada para reservar número de OS")
    return int(
        db.session.query(Organization.next_os_number)
        .filter(Organization.id == organization_id)
        .scalar()
    ) - 1


def parse_warranty_days(value, default=None):
    if value in (None, "") and default is not None:
        value = default
    if type(value) not in (int, str):
        raise ValueError("Garantia deve ser um numero inteiro de dias.")
    days = int(value)
    if not 0 <= days <= 2_147_483_647:
        raise ValueError("Prazo de garantia fora do intervalo permitido.")
    return days


class OrdemServico(db.Model):
    __tablename__ = "ordens_servico"
    __table_args__ = (
        db.Index("uq_ordens_servico_org_numero", "organization_id", "numero", unique=True),
        db.Index("ix_ordens_servico_numero_serie", "numero_serie"),
        db.Index("ix_os_org_open_status_data", "organization_id", "deletado_em", "baixada_em", "status", "data_entrada"),
        db.Index("ix_os_org_open_prev", "organization_id", "deletado_em", "baixada_em", "data_prev"),
        db.Index("ix_os_org_cliente_deleted", "organization_id", "cliente_id", "deletado_em"),
        db.Index("ix_os_org_baixada_saida", "organization_id", "baixada_em", "data_saida"),
        db.Index("ix_os_org_open_prio_data", "organization_id", "deletado_em", "baixada_em", "prio", "data_entrada"),
        db.Index("ix_os_org_open_atendimento_data", "organization_id", "deletado_em", "baixada_em", "tipo_atendimento", "data_entrada"),
        db.Index("ix_os_org_open_tecnico_prev", "organization_id", "deletado_em", "baixada_em", "tecnico_nome", "data_prev"),
        db.Index("ix_os_org_tecnico_open", "organization_id", "tecnico_id", "deletado_em", "baixada_em"),
        db.Index("ix_os_org_deleted_atualizado", "organization_id", "deletado_em", "atualizado_em"),
    )

    id         = db.Column(db.Integer, primary_key=True)
    numero     = db.Column(db.Integer, index=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=False, default=1, index=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"),  nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"),  nullable=False)
    tecnico_id = db.Column(
        db.Integer, db.ForeignKey("usuarios.id", name="fk_os_tecnico", ondelete="SET NULL"), nullable=True,
    )

    equipamento_id = db.Column(db.Integer, db.ForeignKey("equipamentos.id", name="fk_os_equipamento"), index=True)
    equipamento = db.relationship("Equipamento", backref=db.backref("ordens", lazy=True))

    # Aparelho
    tipo_aparelho  = db.Column(db.String(100))
    marca          = db.Column(db.String(100))
    modelo         = db.Column(db.String(100))
    numero_serie   = db.Column(db.String(100))

    # Diagnóstico
    defeito_alegado    = db.Column(db.Text)
    defeito_encontrado = db.Column(db.Text)
    solucao            = db.Column(db.Text)
    observacoes        = db.Column(db.Text)

    # Financeiro
    valor_servico = db.Column(db.Numeric(10,2), default=0)
    valor_pecas   = db.Column(db.Numeric(10,2), default=0)
    desconto      = db.Column(db.Numeric(10,2), default=0)
    horas_trabalho = db.Column(db.Numeric(8,2), default=0, nullable=False)
    custo_hora = db.Column(db.Numeric(10,2), default=0, nullable=False)
    orcamento_status = db.Column(db.String(20))
    orcamento_decidido_em = db.Column(db.DateTime)
    checklist_template_id = db.Column(db.Integer, db.ForeignKey("service_checklist_templates.id"))
    checklist_snapshot = db.Column(db.JSON)
    checklist_answers = db.Column(db.JSON)
    authorization_accepted_at = db.Column(db.DateTime)
    authorization_accepted_by = db.Column(db.String(120))
    warranty_return_of_id = db.Column(db.Integer, db.ForeignKey("ordens_servico.id"), index=True)

    # Campos extras
    prio          = db.Column(db.String(20), default="normal")
    tipo_atendimento = db.Column(db.String(50), default="balcao")
    tecnico_nome  = db.Column(db.String(120))
    garantia_dias = db.Column(db.Integer, default=90)
    data_prev     = db.Column(db.DateTime)

    # Status e datas
    status        = db.Column(db.String(30), default="recepcao", nullable=False)
    # Fix #40: datetime.utcnow depreciado → lambda com timezone.utc
    data_entrada  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    data_saida    = db.Column(db.DateTime)
    atualizado_em = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Fix #32: soft delete — registros financeiros nunca são apagados fisicamente
    deletado_em = db.Column(db.DateTime, nullable=True)
    baixada_em = db.Column(db.DateTime, nullable=True, index=True)
    baixada_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=True)
    baixa_observacao = db.Column(db.String(300), nullable=True)

    # Relacionamentos
    pecas   = db.relationship("Peca", secondary=os_pecas, backref=db.backref("ordens", lazy=True))
    pecas_avulsas = db.relationship("OSPartAvulsa", back_populates="ordem", cascade="all, delete-orphan", lazy=True)
    usuario = db.relationship("Usuario", foreign_keys=[usuario_id], backref=db.backref("ordens", lazy=True))
    tecnico = db.relationship("Usuario", foreign_keys=[tecnico_id], backref=db.backref("ordens_atribuidas", lazy=True))
    baixada_por = db.relationship("Usuario", foreign_keys=[baixada_por_id])
    checklist_template = db.relationship("ServiceChecklistTemplate")
    warranty_origin = db.relationship("OrdemServico", remote_side=[id], backref=db.backref("warranty_returns", lazy=True))

    @property
    def valor_total(self):
        vs = float(self.valor_servico or 0)
        vp = float(self.valor_pecas   or 0)
        dc = float(self.desconto      or 0)
        return round(vs + vp - dc, 2)

    @property
    def custo_mao_obra(self):
        return round(float(self.horas_trabalho or 0) * float(self.custo_hora or 0), 2)

    @property
    def numero_display(self):
        return self.numero or self.id

    @property
    def codigo_os(self):
        return f"{self.numero_display:04d}"

    @property
    def baixada(self):
        return self.baixada_em is not None

    # Fix #33: property calculada de garantia
    @property
    def em_garantia(self):
        if not self.data_saida or not self.garantia_dias or self.garantia_dias < 0:
            return False
        now = datetime.now(timezone.utc)
        if self.data_saida.tzinfo is None:
            now = now.replace(tzinfo=None)
        # Compare elapsed time without constructing an expiration beyond datetime.max.
        elapsed = now - self.data_saida
        return (elapsed.days, elapsed.seconds, elapsed.microseconds) <= (self.garantia_dias, 0, 0)

    def to_dict(self):
        # Fix #02: lê quantidade e valor_unitario reais da tabela os_pecas
        assoc = db.session.execute(
            text(
                "SELECT p.id, p.nome, p.codigo, p.custo, op.quantidade, op.valor_unitario, "
                "op.custo_unitario, op.link_compra "
                "FROM os_pecas op JOIN pecas p ON p.id=op.peca_id "
                "WHERE op.os_id=:id AND p.organization_id=:org"
            ), {"id": self.id, "org": self.organization_id},
        ).fetchall()
        from .service_execution import ServiceExecution

        active_signature = next((item for item in sorted(self.signatures, key=lambda value: value.created_at, reverse=True) if item.revoked_at is None), None)
        pecas_dict = []
        for row in assoc:
            custo_unit = float(row.custo_unitario if row.custo_unitario is not None else row.custo or 0)
            valor_unit = float(
                row.valor_unitario
                if row.custo_unitario is not None and row.valor_unitario is not None
                else (row.valor_unitario or row.custo or 0)
            )
            lucro_unit = round(valor_unit - custo_unit, 2)
            pecas_dict.append({
                "id": row.id,
                "nome": row.nome,
                "codigo": row.codigo or "",
                "quantidade": row.quantidade,
                "custo_unitario": custo_unit,
                "lucro_unitario": lucro_unit,
                "custo_total": round(row.quantidade * custo_unit, 2),
                "lucro_total": round(row.quantidade * lucro_unit, 2),
                "valor_unitario": valor_unit,
                "link_compra": row.link_compra or "",
                "subtotal": round(row.quantidade * valor_unit, 2),
                "avulsa": False,
            })
        avulsas = OSPartAvulsa.query.join(OrdemServico).filter(
            OSPartAvulsa.os_id == self.id, OrdemServico.organization_id == self.organization_id,
        ).all()
        for item in avulsas:
            custo_unit = float(item.custo_unitario or 0)
            valor_unit = float(item.valor_unitario or 0)
            lucro_unit = round(valor_unit - custo_unit, 2)
            pecas_dict.append({
                "id": item.id,
                "nome": item.nome,
                "codigo": "",
                "quantidade": item.quantidade,
                "custo_unitario": custo_unit,
                "lucro_unitario": lucro_unit,
                "custo_total": round(item.quantidade * custo_unit, 2),
                "lucro_total": round(item.quantidade * lucro_unit, 2),
                "margem": float(item.margem_percentual or 0),
                "valor_unitario": valor_unit,
                "link_compra": item.link_compra or "",
                "subtotal": round(item.quantidade * valor_unit, 2),
                "avulsa": True,
            })
        servicos_exec = [
            srv.to_dict()
            for srv in ServiceExecution.query.filter_by(
                organization_id=self.organization_id, order_id=self.id,
            ).order_by(ServiceExecution.id).all()
        ]
        return {
            "id":                  self.id,
            "numero":              self.numero_display,
            "codigo_os":           self.codigo_os,
            "baixada":             self.baixada,
            "baixada_em":          self.baixada_em.isoformat() if self.baixada_em else None,
            "baixa_observacao":    self.baixa_observacao,
            "cliente_id":          self.cliente_id,
            "equipamento_id":      self.equipamento_id,
            "cliente_nome":        self.cliente.nome if self.cliente else None,
            "tecnico_nome":        self.tecnico_nome or "",
            "tecnico_id":          self.tecnico_id,
            "usuario_id":          self.usuario_id,
            "tipo_aparelho":       self.tipo_aparelho,
            "marca":               self.marca,
            "modelo":              self.modelo,
            "numero_serie":        self.numero_serie,
            "defeito_alegado":     self.defeito_alegado,
            "defeito_encontrado":  self.defeito_encontrado,
            "solucao":             self.solucao,
            "observacoes":         self.observacoes,
            "valor_servico":       float(self.valor_servico or 0),
            "valor_pecas":         float(self.valor_pecas   or 0),
            "custo_pecas":         round(sum(item["custo_total"] for item in pecas_dict), 2),
            "lucro_pecas":         round(sum(item["lucro_total"] for item in pecas_dict), 2),
            "desconto":            float(self.desconto      or 0),
            "valor_total":         self.valor_total,
            "horas_trabalho":      float(self.horas_trabalho or 0),
            "custo_hora":          float(self.custo_hora or 0),
            "custo_mao_obra":      self.custo_mao_obra,
            "status":              self.status,
            "prio":                self.prio or "normal",
            "tipo_atendimento":     self.tipo_atendimento or "balcao",
            "garantia_dias":       self.garantia_dias if self.garantia_dias is not None else 90,
            "em_garantia":         self.em_garantia,
            "checklist_snapshot":  self.checklist_snapshot or [],
            "checklist_answers":   self.checklist_answers or {},
            "authorization_accepted_at": self.authorization_accepted_at.isoformat() if self.authorization_accepted_at else None,
            "authorization_accepted_by": self.authorization_accepted_by,
            "warranty_return_of_id": self.warranty_return_of_id,
            "assinatura": ({
                "id": active_signature.id,
                "signatario": active_signature.signer_name,
                "criada_em": active_signature.created_at.isoformat(),
                "sha256": active_signature.sha256,
            } if active_signature else None),
            "data_entrada":        self.data_entrada.isoformat() if self.data_entrada else None,
            "data_saida":          self.data_saida.isoformat()   if self.data_saida   else None,
            "data_prev":           self.data_prev.isoformat()    if self.data_prev    else None,
            "servicos_executados": servicos_exec,
            # Fix #02: quantidade e valor_unitario corretos por peça
            "pecas": sorted(pecas_dict, key=lambda item: (item["nome"] or "").lower()),
        }


    def to_summary_dict(self):
        return {
            "id": self.id,
            "numero": self.numero_display,
            "codigo_os": self.codigo_os,
            "baixada": self.baixada,
            "baixada_em": self.baixada_em.isoformat() if self.baixada_em else None,
            "cliente_id": self.cliente_id,
            "cliente_nome": self.cliente.nome if self.cliente else None,
            "tecnico_nome": self.tecnico_nome or "",
            "tecnico_id": self.tecnico_id,
            "usuario_id": self.usuario_id,
            "tipo_aparelho": self.tipo_aparelho,
            "marca": self.marca,
            "modelo": self.modelo,
            "numero_serie": self.numero_serie,
            "valor_servico": float(self.valor_servico or 0),
            "valor_pecas": float(self.valor_pecas or 0),
            "desconto": float(self.desconto or 0),
            "valor_total": self.valor_total,
            "status": self.status,
            "prio": self.prio or "normal",
            "tipo_atendimento": self.tipo_atendimento or "balcao",
            "garantia_dias": self.garantia_dias if self.garantia_dias is not None else 90,
            "data_entrada": self.data_entrada.isoformat() if self.data_entrada else None,
            "data_saida": self.data_saida.isoformat() if self.data_saida else None,
            "data_prev": self.data_prev.isoformat() if self.data_prev else None,
        }


class OSPartAvulsa(db.Model):
    __tablename__ = "os_pecas_avulsas"

    id = db.Column(db.Integer, primary_key=True)
    os_id = db.Column(db.Integer, db.ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False, index=True)
    nome = db.Column(db.String(200), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    custo_unitario = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    margem_percentual = db.Column(db.Numeric(7, 2), nullable=False, default=0)
    valor_unitario = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    link_compra = db.Column(db.String(1000))
    criado_em = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    ordem = db.relationship("OrdemServico", back_populates="pecas_avulsas")
@event.listens_for(OrdemServico, "after_insert")
def _sincronizar_sequencia_os(mapper, connection, order):
    """Keep imports and direct inserts from leaving the tenant sequence behind."""
    if not isinstance(order.numero, int):
        return
    connection.execute(
        update(Organization.__table__)
        .where(Organization.id == order.organization_id)
        .values(next_os_number=case(
            (Organization.next_os_number <= order.numero, order.numero + 1),
            else_=Organization.next_os_number,
        ))
    )
