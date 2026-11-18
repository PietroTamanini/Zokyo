"""Add technician profiles, open-order capacity and stable OS assignments."""
import sqlalchemy as sa
from alembic import op

revision = "20261116_0065"
down_revision = "20261116_0064"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("usuarios") as batch:
        batch.add_column(sa.Column(
            "is_technician", sa.Boolean(), nullable=False, server_default=sa.false(),
        ))
        batch.add_column(sa.Column(
            "technician_specialties", sa.JSON(), nullable=False, server_default=sa.text("'[]'"),
        ))
        batch.add_column(sa.Column(
            "max_open_orders", sa.Integer(), nullable=False, server_default="5",
        ))
        batch.create_check_constraint(
            "ck_usuarios_max_open_orders", "max_open_orders BETWEEN 1 AND 100",
        )
        batch.create_index(
            "ix_usuarios_org_technician_active", ["organization_id", "is_technician", "ativo", "nome"],
        )

    with op.batch_alter_table("ordens_servico") as batch:
        batch.add_column(sa.Column("tecnico_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_os_tecnico", "usuarios", ["tecnico_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index(
            "ix_os_org_tecnico_open", ["organization_id", "tecnico_id", "deletado_em", "baixada_em"],
        )

    op.execute(sa.text(
        "UPDATE ordens_servico SET tecnico_id = ("
        "SELECT MIN(u.id) FROM usuarios u "
        "WHERE u.organization_id = ordens_servico.organization_id "
        "AND u.nome = ordens_servico.tecnico_nome "
        "GROUP BY u.organization_id, u.nome) "
        "WHERE ordens_servico.tecnico_nome IS NOT NULL "
        "AND (SELECT COUNT(*) FROM usuarios u "
        "WHERE u.organization_id = ordens_servico.organization_id "
        "AND u.nome = ordens_servico.tecnico_nome) = 1"
    ))


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT COUNT(*) FROM usuarios WHERE is_technician = 1")).scalar():
        raise RuntimeError("Downgrade recusado: existem perfis de técnico cadastrados.")
    with op.batch_alter_table("ordens_servico") as batch:
        batch.drop_index("ix_os_org_tecnico_open")
        batch.drop_constraint("fk_os_tecnico", type_="foreignkey")
        batch.drop_column("tecnico_id")
    with op.batch_alter_table("usuarios") as batch:
        batch.drop_index("ix_usuarios_org_technician_active")
        batch.drop_constraint("ck_usuarios_max_open_orders", type_="check")
        batch.drop_column("max_open_orders")
        batch.drop_column("technician_specialties")
        batch.drop_column("is_technician")
