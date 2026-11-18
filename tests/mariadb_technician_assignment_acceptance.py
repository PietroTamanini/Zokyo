"""MariaDB acceptance for technician profiles and specialty/capacity OS distribution."""
from datetime import datetime, timedelta, timezone

from flask_migrate import check, upgrade

from app import create_app
from app.extensions import db
from app.models import Cliente, EventoLog, OrdemServico, Organization, Usuario
from app.services.order_assignment import auto_assign_open_orders


def user(org_id, name, email, level, *, technician=False, specialties=None, capacity=5):
    item = Usuario(
        organization_id=org_id, nome=name, email=email, nivel=level, ativo=True,
        is_technician=technician, technician_specialties=specialties or [], max_open_orders=capacity,
    )
    item.set_senha("SenhaFicticia!123")
    return item


def main():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == "zokyo_validation" and db.engine.url.host == "db"
        upgrade()
        check()
        organization = Organization(id=9931, nome="Distribuição", slug="dispatch-a")
        other_organization = Organization(id=9932, nome="Outra", slug="dispatch-b")
        db.session.add_all([organization, other_organization])
        db.session.flush()
        admin = user(9931, "Admin", "dispatch-admin@example.test", "admin")
        notebook = user(9931, "Especialista Notebook", "dispatch-notebook@example.test", "operacional",
            technician=True, specialties=["Notebook"], capacity=1)
        generalist = user(9931, "Generalista", "dispatch-general@example.test", "operacional",
            technician=True, capacity=4)
        foreign_technician = user(9932, "Externo", "dispatch-foreign@example.test", "operacional", technician=True)
        local_customer = Cliente(organization_id=9931, nome="Cliente local")
        foreign_customer = Cliente(organization_id=9932, nome="Cliente privado")
        db.session.add_all([admin, notebook, generalist, foreign_technician, local_customer, foreign_customer])
        db.session.flush()
        orders = [
            OrdemServico(organization_id=9931, numero=index, cliente_id=local_customer.id,
                usuario_id=admin.id, status="recepcao", tipo_aparelho=category)
            for index, category in enumerate(("Notebook", "Notebook", "Celular"), start=1)
        ]
        foreign_order = OrdemServico(organization_id=9932, numero=1, cliente_id=foreign_customer.id,
            usuario_id=foreign_technician.id, status="recepcao", tipo_aparelho="Notebook")
        db.session.add_all([*orders, foreign_order])
        db.session.commit()
        order_ids = [item.id for item in orders]
        admin_id, notebook_id, generalist_id, foreign_order_id = admin.id, notebook.id, generalist.id, foreign_order.id

        plan = auto_assign_open_orders(9931, order_ids)
        db.session.commit()
        assert [(order.id, tech.id) for order, tech in plan] == [
            (order_ids[0], notebook_id), (order_ids[1], generalist_id), (order_ids[2], generalist_id),
        ]
        assert {item.id for item in Usuario.query.filter_by(organization_id=9931, is_technician=True).all()} == {
            notebook_id, generalist_id,
        }
        try:
            auto_assign_open_orders(9931, [foreign_order_id])
        except LookupError:
            db.session.rollback()
        else:
            raise AssertionError("cross-tenant OS must not be assigned")
        next_order = OrdemServico(
            organization_id=9931, numero=4, cliente_id=local_customer.id,
            usuario_id=admin_id, status="recepcao", tipo_aparelho="Notebook",
            data_prev=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.session.add(next_order)
        db.session.commit()
        next_order_id = next_order.id

    client = app.test_client()
    with client.session_transaction() as session:
        session.update(usuario_id=admin_id, nivel="admin", perfil="admin", usuario_nome="Admin",
            organization_id=9931, _last_active=(datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
            _csrf_token="csrf-pages")
    response = client.post("/agenda/atribuir", data={
        "_csrf_token": "csrf-pages", "modo": "manual", "tecnico_id": str(generalist_id),
        "os_ids": [str(next_order_id)],
    })
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, next_order_id).tecnico_id == generalist_id
        assert EventoLog.query.filter_by(organization_id=9931, operacao="Atribuição de OS em lote").count() == 1
    print("Technician MariaDB: migration 0065, profile metadata, specialty/capacity distribution, tenant isolation and audited route passed.")


if __name__ == "__main__":
    main()
