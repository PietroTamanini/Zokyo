"""Technician profile validation and tenant-scoped user management."""
import pytest
from test_completion_routes import env as env

from app.extensions import db
from app.models import Usuario
from app.routes import usuarios as user_routes
from app.services.technician_profiles import normalize_technician_profile, resolve_active_technician_id


def test_create_and_update_technician_profile_through_admin_api(env, monkeypatch):
    app, client, _ = env
    monkeypatch.setattr(user_routes, "send_initial_credentials", lambda *_args: {"status": "deferred-in-test"})
    response = client.post("/api/usuarios", json={
        "nome": "Técnica de reparos", "email": "profile-tech@example.com", "senha": "Senha!123",
        "nivel": "operacional", "is_technician": True, "max_open_orders": "7",
        "technician_specialties": [" Notebook ", "notebook", "Celular"],
    }, headers={"X-CSRFToken": "csrf-pages"})
    assert response.status_code == 201
    created = response.get_json()
    assert created["is_technician"] is True
    assert created["max_open_orders"] == 7
    assert created["technician_specialties"] == ["Notebook", "Celular"]
    user_id = created["id"]

    incompatible_role = client.put(
        f"/api/usuarios/{user_id}", json={"nivel": "consulta"}, headers={"X-CSRFToken": "csrf-pages"},
    )
    assert incompatible_role.status_code == 400

    updated = client.put(f"/api/usuarios/{user_id}", json={
        "is_technician": True, "max_open_orders": 3, "technician_specialties": ["Console"],
    }, headers={"X-CSRFToken": "csrf-pages"})
    assert updated.status_code == 200
    assert updated.get_json()["technician_specialties"] == ["Console"]
    assert updated.get_json()["max_open_orders"] == 3

    disabled = client.put(f"/api/usuarios/{user_id}", json={"is_technician": False},
        headers={"X-CSRFToken": "csrf-pages"})
    assert disabled.status_code == 200
    assert disabled.get_json()["is_technician"] is False
    assert disabled.get_json()["technician_specialties"] == []


@pytest.mark.parametrize("profile", [
    {"is_technician": "true", "max_open_orders": 5, "technician_specialties": []},
    {"is_technician": True, "max_open_orders": 101, "technician_specialties": []},
    {"is_technician": True, "max_open_orders": 5, "technician_specialties": "Notebook"},
    {"is_technician": True, "max_open_orders": 5, "technician_specialties": [3]},
])
def test_create_profile_rejects_invalid_profile_data_without_creating_user(env, monkeypatch, profile):
    app, client, _ = env
    monkeypatch.setattr(user_routes, "send_initial_credentials", lambda *_args: {"status": "not-called"})
    payload = {
        "nome": "Técnico inválido", "email": "invalid-profile@example.com", "senha": "Senha!123",
        "nivel": "operacional", **profile,
    }
    response = client.post("/api/usuarios", json=payload, headers={"X-CSRFToken": "csrf-pages"})
    assert response.status_code == 400
    with app.app_context():
        assert Usuario.query.filter_by(email="invalid-profile@example.com").count() == 0


def test_specialties_require_technician_compatible_role_and_known_shape(env):
    app, _, _ = env
    with app.app_context():
        with pytest.raises(ValueError, match="operacionais"):
            normalize_technician_profile(True, ["Notebook"], 5, "consulta")
        with pytest.raises(ValueError, match="verdadeiro ou falso"):
            normalize_technician_profile("yes", [], 5, "operacional")
        with pytest.raises(ValueError, match="inteiro"):
            normalize_technician_profile(True, [], True, "operacional")
        with pytest.raises(ValueError, match="inteiro"):
            normalize_technician_profile(True, [], object(), "operacional")
        with pytest.raises(ValueError, match="até 20"):
            normalize_technician_profile(True, [str(index) for index in range(21)], 5, "operacional")
        normalized = normalize_technician_profile(
            True, ["Notebook", " notebook ", "   ", "Celular"], 5, "operacional",
        )
        assert normalized == {
            "is_technician": True, "technician_specialties": ["Notebook", "Celular"], "max_open_orders": 5,
        }
        assert normalize_technician_profile(False, ["Notebook"], 1, "consulta")["technician_specialties"] == []


def test_name_resolver_returns_only_unique_active_tenant_technicians(env):
    app, _, _ = env
    with app.app_context():
        first = Usuario(
            organization_id=1, nome="Unico", email="profile-unique@example.com", nivel="operacional",
            ativo=True, is_technician=True,
        )
        duplicate = Usuario(
            organization_id=1, nome="Duplicado", email="profile-duplicate@example.com", nivel="operacional",
            ativo=True, is_technician=True,
        )
        other_duplicate = Usuario(
            organization_id=1, nome="Duplicado", email="profile-duplicate-2@example.com", nivel="admin",
            ativo=True, is_technician=True,
        )
        inactive = Usuario(
            organization_id=1, nome="Inativo", email="profile-inactive@example.com", nivel="operacional",
            ativo=False, is_technician=True,
        )
        for user in (first, duplicate, other_duplicate, inactive):
            user.set_senha("Teste!123")
        db.session.add_all([first, duplicate, other_duplicate, inactive])
        db.session.commit()
        assert resolve_active_technician_id(1, " Unico ") == first.id
        assert resolve_active_technician_id(1, "Duplicado") is None
        assert resolve_active_technician_id(1, "Inativo") is None
        assert resolve_active_technician_id(2, "Unico") is None
        assert resolve_active_technician_id(1, "") is None
