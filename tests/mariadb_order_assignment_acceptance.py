"""MariaDB acceptance for tenant-scoped bulk OS assignment and audit commit."""
from datetime import datetime, timedelta, timezone

from flask_migrate import check, upgrade

from app import create_app
from app.extensions import db
from app.models import Cliente, EventoLog, OrdemServico, Organization, Usuario
from app.services.order_assignment import assign_open_orders


def new_user(organization_id, name, email, level):
    user = Usuario(
        organization_id=organization_id, nome=name, email=email, nivel=level, ativo=True,
        is_technician=level == "operacional",
    )
    user.set_senha("SenhaFicticia!123")
    return user


def main():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == "zokyo_validation" and db.engine.url.host == "db"
        upgrade()
        check()
        organization = Organization(id=9921, nome="Atribuição", slug="assignment-a")
        other_organization = Organization(id=9922, nome="Outra", slug="assignment-b")
        db.session.add_all([organization, other_organization])
        db.session.flush()
        admin = new_user(9921, "Admin atribuição", "assignment-admin@example.test", "admin")
        technician = new_user(9921, "Técnica MariaDB", "assignment-tech@example.test", "operacional")
        other_user = new_user(9922, "Operacional externo", "assignment-outside@example.test", "operacional")
        local_customer = Cliente(organization_id=9921, nome="Cliente local")
        other_customer = Cliente(organization_id=9922, nome="Cliente privado")
        db.session.add_all([admin, technician, other_user, local_customer, other_customer])
        db.session.flush()
        orders = [
            OrdemServico(organization_id=9921, numero=index, cliente_id=local_customer.id,
                usuario_id=admin.id, status="recepcao")
            for index in (1, 2)
        ]
        foreign_order = OrdemServico(organization_id=9922, numero=1, cliente_id=other_customer.id,
            usuario_id=other_user.id, status="recepcao")
        db.session.add_all([*orders, foreign_order])
        db.session.commit()
        ids = [order.id for order in orders]
        technician_id, admin_id, foreign_order_id = technician.id, admin.id, foreign_order.id

        assigned, selected = assign_open_orders(9921, ids, technician_id)
        db.session.commit()
        assert [order.id for order in assigned] == ids and selected.nome == "Técnica MariaDB"
        assert {order.tecnico_nome for order in OrdemServico.query.filter(OrdemServico.id.in_(ids)).all()} == {selected.nome}
        try:
            assign_open_orders(9921, [foreign_order_id], technician_id)
        except LookupError:
            db.session.rollback()
        else:
            raise AssertionError("cross-tenant assignment must be rejected")

    client = app.test_client()
    with client.session_transaction() as session:
        session.update(usuario_id=admin_id, nivel="admin", perfil="admin", usuario_nome="Admin atribuição",
            organization_id=9921, _last_active=(datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
            _csrf_token="csrf-pages")
    response = client.post("/agenda/atribuir", data={"_csrf_token": "csrf-pages", "tecnico_id": str(technician_id),
        "os_ids": [str(ids[0])]})
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, ids[0]).tecnico_nome == "Técnica MariaDB"
        assert EventoLog.query.filter_by(organization_id=9921, operacao="Atribuição de OS em lote").count() == 1
    print("Order assignment MariaDB: metadata check, row-locked multi-order update, tenant boundary and audited route passed.")


if __name__ == "__main__":
    main()
