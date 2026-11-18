"""Contratos HTTP do inventário físico: escopo por tenant e respostas de erro."""
from app import create_app
from app.extensions import db
from app.models import Organization, Peca, Usuario


def _client_with_inventory():
    app = create_app("development")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        WTF_CSRF_ENABLED=False,
        RATE_LIMIT_ENABLED=False,
    )
    with app.app_context():
        db.create_all()
        db.session.add(Organization(id=1, nome="Inventário", slug="inventario", ativo=True))
        user = Usuario(
            id=1, organization_id=1, nome="Admin inventário",
            email="admin-inventory-routes@example.test", nivel="admin", ativo=True,
        )
        user.set_senha("Senha!123")
        db.session.add_all([
            user,
            Peca(id=1, organization_id=1, nome="Tela", codigo="TELA-1", quantidade=10),
        ])
        db.session.commit()
        version = user.security_version
    client = app.test_client()
    with client.session_transaction() as state:
        state.update(
            usuario_id=1,
            nivel="admin",
            perfil="admin",
            usuario_nome="Admin inventário",
            security_version=version,
            _last_active=9999999999,
            _csrf_token="route-test",
        )
    return app, client


def _post(client, path, data):
    return client.post(
        path, json={"_csrf_token": "route-test", **data},
        headers={"X-CSRFToken": "route-test"},
    )


def test_inventario_fisico_api_cobre_fluxo_e_rejeicoes():
    app, client = _client_with_inventory()
    assert client.get("/api/inventario/sessoes").status_code == 200
    assert client.get("/api/inventario/sessoes/999").status_code == 404

    opened = _post(client, "/api/inventario/sessoes/abrir", {"observacoes": "Contagem de teste"})
    assert opened.status_code == 201, opened.get_json()
    session_id = opened.get_json()["sessao"]["id"]
    assert client.get(f"/api/inventario/sessoes/{session_id}").status_code == 200
    assert client.get(f"/api/inventario/sessoes/{session_id}/itens").status_code == 200

    invalid_count = _post(client, "/api/inventario/itens", {
        "sessao_id": session_id, "peca_id": 1, "quantidade_fisica": "não inteiro",
    })
    assert invalid_count.status_code == 400
    counted = _post(client, "/api/inventario/itens", {
        "sessao_id": session_id, "peca_id": 1, "quantidade_fisica": 8,
        "justificativa": "Duas unidades foram separadas para descarte.",
    })
    assert counted.status_code == 200
    assert counted.get_json()["item"]["divergencia"] == -2

    bad_approval = _post(client, "/api/inventario/itens/999/aprovar", {"sessao_id": session_id})
    assert bad_approval.status_code == 400
    approved = _post(client, "/api/inventario/itens/1/aprovar", {
        "sessao_id": session_id, "justificativa": "Ajuste conferido pelo administrador.",
    })
    assert approved.status_code == 200
    assert approved.get_json()["success"] is True
    assert client.get(f"/api/inventario/sessoes/{session_id}/resumo").status_code == 200
    assert client.get(f"/api/inventario/historico/ajustes?sessao_id={session_id}").status_code == 200
    assert _post(client, f"/api/inventario/sessoes/{session_id}/fechar", {}).status_code == 200
    assert _post(client, f"/api/inventario/sessoes/{session_id}/fechar", {}).status_code == 400

    second = _post(client, "/api/inventario/sessoes/abrir", {})
    assert second.status_code == 201
    second_id = second.get_json()["sessao"]["id"]
    assert _post(client, "/api/inventario/itens", {
        "sessao_id": second_id, "peca_id": 1, "quantidade_fisica": 7,
        "justificativa": "Nova conferência física.",
    }).status_code == 200
    assert _post(client, "/api/inventario/itens/1/rejeitar", {
        "sessao_id": second_id, "motivo": "A contagem precisa de segunda conferência.",
    }).status_code == 200
    rejected = _post(client, "/api/inventario/itens/999/rejeitar", {
        "sessao_id": second_id, "motivo": "Peça inexistente.",
    })
    assert rejected.status_code == 400
    with app.app_context():
        assert db.session.get(Peca, 1).quantidade == 8
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
