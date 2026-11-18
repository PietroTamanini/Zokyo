"""Guards locais permanecem fechados mesmo fora do middleware de navegação."""
import inspect
from datetime import datetime
from types import SimpleNamespace

import pytest
from flask import session
from test_completion_routes import env as env
from werkzeug.exceptions import Forbidden

from app.config.branding import get_branding
from app.extensions import db
from app.models import OrdemServico, Usuario
from app.routes import configuracoes, fornecedores, laudos, os, pecas, transacoes, usuarios
from app.services.portal import criar_link_portal


def test_local_read_guards_and_empty_parts(env):
    app, _, _ = env
    with app.test_request_context("/"):
        assert pecas._attach_reserved_quantities([]) == []
        with pytest.raises(Forbidden):
            laudos._require_view()
        with pytest.raises(Forbidden):
            laudos._require_laudo_permission("laudos.view")
        with pytest.raises(Forbidden):
            laudos.cancelar(1)
        session["usuario_id"] = 99999
        response, code = inspect.unwrap(usuarios.conta_v1)()
        assert code == 404 and "erro" in response.json


@pytest.mark.parametrize("handler", [os.servicos_os, os.anotacoes_os])
def test_consultation_profile_is_denied_at_local_write_guard(env, handler):
    app, _, order_id = env
    with app.test_request_context("/api/v1/os/1", method="POST", json={"descricao": "Teste"}):
        session["nivel"] = "consulta"
        body, code = inspect.unwrap(handler)(order_id)
        assert code == 403 and "erro" in body.json


def test_whatsapp_test_requires_textual_number_even_at_route_layer(env):
    app, _, _ = env
    with app.test_request_context("/api/whatsapp/teste", method="POST", json={"numero": []}):
        response, code = inspect.unwrap(configuracoes.whatsapp_teste)()
        assert code == 400 and "erro" in response.json


def test_branding_independent_color_overrides():
    assert get_branding(SimpleNamespace(primary_color="#123456"))["PRIMARY_COLOR"] == "#123456"
    assert get_branding(SimpleNamespace(accent_color="#abcdef"))["ACCENT_COLOR"] == "#abcdef"


def test_empty_supplier_optional_fields_are_normalized():
    values, errors = fornecedores._validar_e_sanitizar({"cnpj": "", "telefone": "", "cep": ""})
    assert not errors
    assert values == {"cnpj": None, "telefone": None, "cep": None}


def test_december_range_and_unfiltered_transactions(env):
    app, client, _ = env
    assert transacoes._month_range(12, 2026) == (datetime(2026, 12, 1), datetime(2027, 1, 1))
    assert client.get("/api/transacoes").status_code == 200


def test_portal_rejected_budget_and_unknown_pdf(env):
    app, _, order_id = env
    with app.app_context():
        raw = criar_link_portal(db.session.get(OrdemServico, order_id), db.session.get(Usuario, 1), "budget")
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as state:
        state["_csrf_token"] = "budget-reject"
    response = client.post(f"/portal/os/{raw}", data={"decisao": "rejected", "_csrf_token": "budget-reject"})
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(OrdemServico, order_id).orcamento_status == "rejected"
    assert client.get("/portal/os/invalid/pdf").status_code == 404


def test_api_nonfinite_order_and_part_values_rejected(env):
    app, client, order_id = env
    headers = {"X-CSRFToken": "csrf-pages"}
    assert client.post("/api/os", json={"cliente_id": 1, "tipo_aparelho": "Notebook", "valor_servico": "NaN"}, headers=headers).status_code == 400
    assert client.put(f"/api/os/{order_id}", json={"valor_servico": "Infinity"}, headers=headers).status_code == 400
    assert client.put("/api/pecas/1", json={"custo": "NaN"}, headers=headers).status_code == 400


def test_no_orders_report_and_empty_encryption_cli(env):
    app, client, _ = env
    assert client.get("/relatorios?inicio=2000-01-01&fim=2000-01-02").status_code == 200
    result = app.test_cli_runner().invoke(args=["encrypt-sensitive-fields"])
    assert result.exit_code == 0


def test_production_alert_allowlist_accepts_configured_host():
    from test_production_readiness import _production_env

    from app.utils.production_readiness import check_production_readiness
    values = _production_env() | {"ALERT_WEBHOOK_URL": "https://alerts.example.test/notify",
        "ALERT_WEBHOOK_ALLOWED_HOSTS": "alerts.example.test"}
    assert not [issue for issue in check_production_readiness(values) if issue.code.startswith("ALERT_WEBHOOK")]
