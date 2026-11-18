"""Atribuição administrativa em lote com isolamento de empresa e OS abertas."""
import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import Cliente, EventoLog, OrdemServico, Organization, Usuario
from app.services.order_assignment import (
    _normalize_order_ids,
    assign_open_orders,
    auto_assign_open_orders,
)


def post(client, path, data=None):
    return client.post(path, data={"_csrf_token": "csrf-pages", **(data or {})})


def test_admin_assigns_multiple_open_orders_and_audit_is_committed_atomically(env):
    app, client, first_order_id = env
    with app.app_context():
        first = db.session.get(OrdemServico, first_order_id)
        technician = Usuario(
            organization_id=1, nome="Técnico A", email="assign-tech@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        technician.set_senha("Teste!123")
        second = OrdemServico(
            organization_id=1, numero=2, cliente_id=first.cliente_id, usuario_id=first.usuario_id,
            status="em_reparo", tipo_aparelho="Notebook",
        )
        db.session.add_all([technician, second])
        db.session.commit()
        technician_id, second_id = technician.id, second.id
        first_id = first.id

    page = client.get("/agenda")
    assert page.status_code == 200
    assert b"agenda-bulk-assign" in page.data and b"Selecionar OS" in page.data
    response = post(client, "/agenda/atribuir", {
        "tecnico_id": str(technician_id), "os_ids": [str(first_id), str(second_id)],
    })
    assert response.status_code == 302
    with app.app_context():
        assert {db.session.get(OrdemServico, order_id).tecnico_nome for order_id in (first_id, second_id)} == {"Técnico A"}
        event = EventoLog.query.filter_by(organization_id=1, operacao="Atribuição de OS em lote").one()
        assert event.usuario_id == 1 and f"os_ids={first_id},{second_id}" in event.descricao
        assert {db.session.get(OrdemServico, order_id).tecnico_id for order_id in (first_id, second_id)} == {technician_id}


def test_assignment_rejects_non_admin_and_invalid_or_closed_orders(env):
    app, client, order_id = env
    with app.app_context():
        technician = Usuario(
            organization_id=1, nome="Técnico", email="assign-tech-2@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        technician.set_senha("Teste!123")
        db.session.add(technician)
        db.session.commit()
        technician_id = technician.id
    with client.session_transaction() as state:
        state["nivel"] = "operacional"
        state["perfil"] = "operacional"
    denied = post(client, "/agenda/atribuir", {"tecnico_id": str(technician_id), "os_ids": [str(order_id)]})
    assert denied.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).tecnico_nome is None
    with client.session_transaction() as state:
        state["nivel"] = "admin"
        state["perfil"] = "admin"
    assert post(client, "/agenda/atribuir", {"tecnico_id": str(technician_id), "os_ids": []}).status_code == 302
    assert post(client, "/agenda/atribuir", {"tecnico_id": str(technician_id), "os_ids": ["99999"]}).status_code == 404
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.status = "entregue"
        db.session.commit()
    assert post(client, "/agenda/atribuir", {"tecnico_id": str(technician_id), "os_ids": [str(order_id)]}).status_code == 404


def test_assignment_rejects_wrong_tenant_inactive_or_nonoperational_users(env):
    app, _, order_id = env
    with app.app_context():
        db.session.add(Organization(id=2, nome="Outra", slug="assignment-other"))
        db.session.flush()
        foreign_user = Usuario(
            organization_id=2, nome="Fora", email="assign-foreign@example.com", nivel="operacional", ativo=True,
            is_technician=True,
        )
        inactive_user = Usuario(
            organization_id=1, nome="Inativo", email="assign-inactive@example.com", nivel="operacional", ativo=False,
            is_technician=True,
        )
        reader_user = Usuario(
            organization_id=1, nome="Leitor", email="assign-reader@example.com", nivel="consulta", ativo=True,
        )
        foreign_user.set_senha("Teste!123")
        inactive_user.set_senha("Teste!123")
        reader_user.set_senha("Teste!123")
        foreign_customer = Cliente(organization_id=2, nome="Cliente de outra empresa")
        db.session.add_all([foreign_user, inactive_user, reader_user, foreign_customer])
        db.session.flush()
        foreign_order = OrdemServico(
            organization_id=2, numero=1, cliente_id=foreign_customer.id, usuario_id=foreign_user.id,
            status="recepcao",
        )
        db.session.add(foreign_order)
        db.session.commit()
        ids = [foreign_user.id, inactive_user.id, reader_user.id, foreign_order.id]
    with app.app_context():
        for technician_id in ids[:3]:
            with pytest.raises(LookupError):
                assign_open_orders(1, [order_id], technician_id)
        with pytest.raises(LookupError):
            assign_open_orders(1, [foreign_order.id], 1)


def test_mixed_open_and_closed_batch_does_not_partially_assign(env):
    app, _, order_id = env
    with app.app_context():
        first = db.session.get(OrdemServico, order_id)
        second = OrdemServico(
            organization_id=1, numero=2, cliente_id=first.cliente_id, usuario_id=first.usuario_id,
            status="entregue",
        )
        technician = Usuario(
            organization_id=1, nome="Técnico atômico", email="assign-atomic@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        technician.set_senha("Teste!123")
        db.session.add_all([second, technician])
        db.session.commit()
        with pytest.raises(LookupError):
            assign_open_orders(1, [first.id, second.id], technician.id)
        assert first.tecnico_nome is None and second.tecnico_nome is None


@pytest.mark.parametrize("values", [[], ["1", "1"], ["0"], ["1.0"], ["bad"], ["1"] * 101, [True]])
def test_order_id_normalization_rejects_invalid_batches(values):
    with pytest.raises(ValueError):
        _normalize_order_ids(values)


@pytest.mark.parametrize("technician_id", [True, None, "bad", "0", "1.0"])
def test_assignment_service_rejects_invalid_technician_ids(env, technician_id):
    app, _, order_id = env
    with app.app_context(), pytest.raises(ValueError):
        assign_open_orders(1, [order_id], technician_id)


def test_agenda_hides_bulk_assignment_from_operational_users(env):
    app, client, _ = env
    with client.session_transaction() as state:
        state["nivel"] = "operacional"
        state["perfil"] = "operacional"
    response = client.get("/agenda")
    assert response.status_code == 200 and b"agenda-bulk-assign" not in response.data


def test_automatic_distribution_uses_specialties_and_deterministically_balances_load(env):
    app, _, first_id = env
    with app.app_context():
        first = db.session.get(OrdemServico, first_id)
        first.tipo_aparelho = "Notebook"
        client_id, creator_id = first.cliente_id, first.usuario_id
        notebook = Usuario(
            organization_id=1, nome="Especialista notebook", email="auto-notebook@example.com",
            nivel="operacional", ativo=True, is_technician=True, technician_specialties=["Notebook"],
            max_open_orders=3,
        )
        generalist = Usuario(
            organization_id=1, nome="Generalista", email="auto-general@example.com",
            nivel="operacional", ativo=True, is_technician=True, technician_specialties=[], max_open_orders=3,
        )
        notebook.set_senha("Teste!123")
        generalist.set_senha("Teste!123")
        db.session.add_all([notebook, generalist])
        db.session.flush()
        existing = OrdemServico(
            organization_id=1, numero=2, cliente_id=client_id, usuario_id=creator_id,
            status="em_reparo", tipo_aparelho="Notebook", tecnico_id=notebook.id,
            tecnico_nome=notebook.nome,
        )
        selected_notebook = OrdemServico(
            organization_id=1, numero=3, cliente_id=client_id, usuario_id=creator_id,
            status="recepcao", tipo_aparelho="Notebook", tecnico_id=notebook.id,
            tecnico_nome=notebook.nome,
        )
        selected_phone = OrdemServico(
            organization_id=1, numero=4, cliente_id=client_id, usuario_id=creator_id,
            status="recepcao", tipo_aparelho="Celular",
        )
        db.session.add_all([existing, selected_notebook, selected_phone])
        db.session.commit()
        plan = auto_assign_open_orders(1, [selected_notebook.id, selected_phone.id])
        db.session.commit()
        assert [(order.id, technician.id) for order, technician in plan] == [
            (selected_notebook.id, notebook.id), (selected_phone.id, generalist.id),
        ]
        assert selected_notebook.tecnico_id == notebook.id
        assert selected_phone.tecnico_id == generalist.id


def test_automatic_distribution_refuses_when_specialty_or_capacity_cannot_cover_entire_batch(env):
    app, _, first_id = env
    with app.app_context():
        first = db.session.get(OrdemServico, first_id)
        first.tipo_aparelho = "Notebook"
        technician = Usuario(
            organization_id=1, nome="Capacidade unitária", email="auto-capacity@example.com",
            nivel="operacional", ativo=True, is_technician=True,
            technician_specialties=["Notebook"], max_open_orders=1,
        )
        technician.set_senha("Teste!123")
        second = OrdemServico(
            organization_id=1, numero=2, cliente_id=first.cliente_id, usuario_id=first.usuario_id,
            status="recepcao", tipo_aparelho="Notebook",
        )
        db.session.add_all([technician, second])
        db.session.commit()
        with pytest.raises(ValueError, match="capacidade e especialidade"):
            auto_assign_open_orders(1, [first.id, second.id])
        assert first.tecnico_id is None and second.tecnico_id is None


def test_automatic_distribution_rejects_closed_or_foreign_orders(env):
    app, _, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.status = "entregue"
        db.session.commit()
        with pytest.raises(LookupError, match="não estão abertas"):
            auto_assign_open_orders(1, [order_id])


def test_automatic_distribution_requires_a_technician_and_admin_route_logs_plan(env):
    app, client, first_id = env
    with app.app_context():
        first = db.session.get(OrdemServico, first_id)
        first.tipo_aparelho = "Notebook"
        technician = Usuario(
            organization_id=1, nome="Técnico roteado", email="auto-route@example.com",
            nivel="operacional", ativo=True, is_technician=True, technician_specialties=["Notebook"],
        )
        technician.set_senha("Teste!123")
        db.session.add(technician)
        db.session.commit()
        technician_id = technician.id
    response = post(client, "/agenda/atribuir", {"modo": "automatico", "os_ids": [str(first_id)]})
    assert response.status_code == 302
    with app.app_context():
        first = db.session.get(OrdemServico, first_id)
        assert first.tecnico_id == technician_id
        assert EventoLog.query.filter_by(organization_id=1, operacao="Distribuição automática de OS").count() == 1


def test_automatic_distribution_without_candidates_fails_without_mutation(env):
    app, _, order_id = env
    with app.app_context():
        with pytest.raises(ValueError, match="Cadastre e ative"):
            auto_assign_open_orders(1, [order_id])
        assert db.session.get(OrdemServico, order_id).tecnico_id is None


def test_automatic_distribution_ignores_existing_assignment_to_inactive_technician(env):
    app, _, order_id = env
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.tipo_aparelho = "Notebook"
        inactive = Usuario(
            organization_id=1, nome="Técnico antigo", email="auto-old@example.com",
            nivel="operacional", ativo=False, is_technician=True,
        )
        active = Usuario(
            organization_id=1, nome="Técnico atual", email="auto-current@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        inactive.set_senha("Teste!123")
        active.set_senha("Teste!123")
        db.session.add_all([inactive, active])
        db.session.flush()
        order.tecnico_id, order.tecnico_nome = inactive.id, inactive.nome
        db.session.commit()
        plan = auto_assign_open_orders(1, [order_id])
        assert plan == [(order, active)]


def test_automatic_distribution_counts_legacy_name_only_assignments(env):
    app, _, selected_id = env
    with app.app_context():
        selected = db.session.get(OrdemServico, selected_id)
        selected.tipo_aparelho = "Notebook"
        first = Usuario(
            organization_id=1, nome="Carga existente", email="auto-legacy-1@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        second = Usuario(
            organization_id=1, nome="Carga baixa", email="auto-legacy-2@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        for technician in (first, second):
            technician.set_senha("Teste!123")
        existing = OrdemServico(
            organization_id=1, numero=2, cliente_id=selected.cliente_id, usuario_id=selected.usuario_id,
            status="em_reparo", tecnico_nome="Carga existente", tecnico_id=None,
        )
        db.session.add_all([first, second, existing])
        db.session.commit()
        plan = auto_assign_open_orders(1, [selected.id])
        db.session.commit()
        assert plan[0][1].id == second.id


def test_deleting_technician_preserves_name_snapshot_and_clears_fk(env):
    app, _, order_id = env
    with app.app_context():
        technician = Usuario(
            organization_id=1, nome="Ex técnico", email="assign-delete-tech@example.com",
            nivel="operacional", ativo=True, is_technician=True,
        )
        technician.set_senha("Teste!123")
        order = db.session.get(OrdemServico, order_id)
        order.tecnico_id = technician.id
        order.tecnico_nome = technician.nome
        db.session.add(technician)
        db.session.flush()
        order.tecnico_id = technician.id
        db.session.commit()
        technician_id = technician.id
        db.session.delete(technician)
        db.session.commit()
        refreshed = db.session.get(OrdemServico, order_id)
        assert db.session.get(Usuario, technician_id) is None
        assert refreshed.tecnico_id is None and refreshed.tecnico_nome == "Ex técnico"
