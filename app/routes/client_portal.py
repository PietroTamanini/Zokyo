"""Área web independente do cliente: histórico, cobranças e solicitações."""
import io
import secrets
import time
from functools import wraps
from types import SimpleNamespace

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Configuracao, Transacao
from app.models.ordem_servico import STATUS_OS_LABELS
from app.services.client_portal import (
    CLIENT_SESSION_SECONDS,
    client_access_context,
    client_orders,
    client_transactions,
    create_client_order,
    overdue_client_total,
    session_client_context,
)
from app.services.portal import buscar_token_portal
from app.utils.rate_limit import rate_limit_route

client_portal_bp = Blueprint("client_portal", __name__)


def _render(template, **context):
    return make_response(render_template(f"client_portal/{template}.html", **context))


def _client_required(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        context = session_client_context()
        if not context:
            session.pop("client_portal", None)
            return redirect(url_for("client_portal.home"))
        g.client_token, g.portal_customer, g.portal_organization = context
        g.organization_id = g.portal_organization.id
        return function(*args, **kwargs)
    return wrapped


def _page():
    return min(100000, max(1, request.args.get("page", 1, type=int) or 1))


def _order(id):
    if not 1 <= id <= 2147483647:
        abort(404)
    return client_orders(g.portal_customer).filter_by(id=id).first_or_404()


@client_portal_bp.route("/cliente")
def home():
    context = session_client_context()
    if not context:
        session.pop("client_portal", None)
        return _render("login")
    token, customer, organization = context
    g.organization_id = organization.id
    page = _page()
    orders = client_orders(customer).paginate(page=page, per_page=20, error_out=False)
    return _render("home", customer=customer, organization=organization, orders=orders,
        overdue=overdue_client_total(customer), status_labels={**STATUS_OS_LABELS, **Configuracao.get(g.organization_id).get_os_status_map()})


@client_portal_bp.route("/cliente/acesso/<token>")
@rate_limit_route(max_hits=30, window_seconds=300)
def entry(token):
    if not client_access_context(buscar_token_portal(token)):
        abort(404)
    return _render("login", access_key=token)


@client_portal_bp.route("/cliente/entrar", methods=["POST"])
@rate_limit_route(max_hits=20, window_seconds=300)
def login():
    token = buscar_token_portal(request.form.get("chave", ""))
    context = client_access_context(token)
    if not context:
        return _render("login", error="Acesso inválido, expirado ou revogado. Solicite outro link à assistência."), 401
    token, customer, organization = context
    session.clear()
    session.update(client_portal={"token_id": token.id, "customer_id": customer.id,
        "organization_id": organization.id, "expires": int(time.time()) + CLIENT_SESSION_SECONDS},
        _csrf_token=secrets.token_hex(32))
    regenerate = getattr(current_app.session_interface, "regenerate", None)
    if regenerate:
        regenerate(session)
    return redirect(url_for("client_portal.home"))


@client_portal_bp.route("/cliente/sair", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("client_portal.home"))


@client_portal_bp.route("/cliente/os/<int:id>")
@_client_required
def detail(id):
    order = _order(id)
    payments = client_transactions(g.portal_customer).filter(Transacao.os_id == order.id).all()
    return _render("detail", order=order, payments=payments, customer=g.portal_customer,
        organization=g.portal_organization, status_labels={**STATUS_OS_LABELS, **Configuracao.get(g.organization_id).get_os_status_map()})


@client_portal_bp.route("/cliente/cobrancas")
@_client_required
def payments():
    page = _page()
    items = client_transactions(g.portal_customer).paginate(page=page, per_page=20, error_out=False)
    return _render("payments", items=items, customer=g.portal_customer,
        organization=g.portal_organization, overdue=overdue_client_total(g.portal_customer))


@client_portal_bp.route("/cliente/os/<int:id>/comprovante")
@_client_required
def receipt(id):
    from app.routes.portal import _pdf_publico_os

    order = _order(id)
    raw = _pdf_publico_os(SimpleNamespace(os=order))
    return send_file(io.BytesIO(raw), mimetype="application/pdf", as_attachment=True,
        download_name=f"OS_{order.codigo_os}.pdf")


@client_portal_bp.route("/cliente/solicitar", methods=["GET", "POST"])
@_client_required
@rate_limit_route(max_hits=10, window_seconds=3600, methods={"POST"})
def new_order():
    if request.method == "POST":
        try:
            order = create_client_order(g.client_token, g.portal_customer, request.form)
        except IntegrityError:
            db.session.rollback()
            return _render("request", customer=g.portal_customer, organization=g.portal_organization,
                error="Não foi possível registrar a solicitação. Atualize a página e tente novamente.", data=request.form), 409
        except (LookupError, PermissionError):
            db.session.rollback()
            return _render("request", customer=g.portal_customer, organization=g.portal_organization,
                error="Não é possível registrar novas solicitações no momento. Entre em contato com a assistência.", data=request.form), 400
        except ValueError as exc:
            db.session.rollback()
            return _render("request", customer=g.portal_customer, organization=g.portal_organization,
                error=str(exc), data=request.form), 400
        db.session.commit()
        return redirect(url_for("client_portal.detail", id=order.id))
    return _render("request", customer=g.portal_customer, organization=g.portal_organization, data={})
