"""Independent equipment identities, explicit order links and local maintenance dates."""
import sqlalchemy as sa
from alembic import op

revision = "20261114_0060"
down_revision = "20261108_0059"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "equipamentos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id"), nullable=False),
        sa.Column("tipo_aparelho", sa.String(100), nullable=False),
        sa.Column("marca", sa.String(100)),
        sa.Column("modelo", sa.String(100)),
        sa.Column("numero_serie", sa.String(100)),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("intervalo_manutencao_dias", sa.Integer()),
        sa.Column("proxima_manutencao", sa.Date()),
        sa.Column("ultima_manutencao", sa.Date()),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_equipamentos_org_cliente", "equipamentos", ["organization_id", "cliente_id"])
    op.create_index("ix_equipamentos_org_serie", "equipamentos", ["organization_id", "numero_serie"])
    op.create_index("ix_equipamentos_org_manutencao", "equipamentos", ["organization_id", "ativo", "proxima_manutencao"])
    with op.batch_alter_table("ordens_servico") as batch:
        batch.add_column(sa.Column("equipamento_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_os_equipamento", "equipamentos", ["equipamento_id"], ["id"])
        batch.create_index("ix_ordens_servico_equipamento_id", ["equipamento_id"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM equipamentos")).scalar():
        raise RuntimeError("Downgrade recusado: preserve o cadastro e a manutenção dos equipamentos em backup.")
    with op.batch_alter_table("ordens_servico") as batch:
        batch.drop_index("ix_ordens_servico_equipamento_id")
        batch.drop_constraint("fk_os_equipamento", type_="foreignkey")
        batch.drop_column("equipamento_id")
    op.drop_table("equipamentos")
