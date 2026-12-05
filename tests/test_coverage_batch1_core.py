"""Batch 1 coverage tests: models, config, services, utils, admin, cash, billing, domains, bundles."""
from __future__ import annotations

import io
import json
import os
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from sqlalchemy import null
from sqlalchemy.exc import OperationalError
from werkzeug.datastructures import MultiDict
from werkzeug.exceptions import BadRequest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "batch1-coverage-secret")
os.environ["REDIS_URL"] = ""
os.environ["SCHEDULER_ENABLED"] = "false"

from app import create_app
from app.admin.operations import _job_stale
from app.admin.organizations import (
    _apply_subscription,
    create_organization_from_form,
    ensure_domain,
    update_organization_from_form,
)
from app.admin.plans import (
    _billing_cycle,
    _plan_values_from_form,
    assign_subscription_from_form,
    delete_plan_by_id,
    plan_json,
    update_plan_from_form,
)
from app.admin.security import global_admin_required
from app.config.branding import get_branding
from app.extensions import db
from app.models import (
    Cliente,
    Configuracao,
    DataSubjectRequest,
    EventoLog,
    InventarioSessao,
    LaudoFoto,
    Notification,
    OrdemServico,
    Organization,
    OSFoto,
    Peca,
    PlatformRetentionPolicy,
    PlatformSetting,
    TenantSite,
    Transacao,
    UserSession,
    Usuario,
)
from app.models.configuracao import _options_from_json, _options_to_json
from app.models.inventario import _quantidade_disponivel_apos
from app.services import (
    audit_integrity,
    billing,
    cash,
    domain_resolution,
    inventory,
    laudos,
    message_templates,
    notifications,
    order_notifications,
    password_reset,
    payment_gateways,
    platform_settings,
    portal,
    privacy,
    privacy_deadlines,
    privacy_encryption_audit,
    retention,
    tenant_provisioning,
    tenant_site_bundle,
    user_sessions,
)
from app.utils import (
    auth as auth_utils,
)
from app.utils import (
    email_delivery,
    import_files,
    observability,
    operational_metrics,
    pdf_gen,
    permissions,
    production_readiness,
    rate_limit,
    request_data,
    security,
)


class Batch1CoreCoverageTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("development")
        self.app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            RATE_LIMIT_ENABLED=False,
            REQUIRE_ADMIN_2FA=False,
        )
        with self.app.app_context():
            db.create_all()
            org = Organization(id=1, nome="Assistencia 1", slug="assistencia-1", subdomain="assistencia-1", ativo=True)
            org2 = Organization(id=2, nome="Assistencia 2", slug="assistencia-2", subdomain="assistencia-2", ativo=True)
            db.session.add_all([org, org2])
            super_admin = Usuario(
                id=1,
                organization_id=null(),
                nome="Super Admin",
                email="super@example.test",
                nivel="admin",
                ativo=True,
                is_platform_admin=True,
            )
            super_admin.set_senha("Senha!123")
            tenant_admin = Usuario(
                id=2,
                organization_id=1,
                nome="Tenant Admin",
                email="admin@example.test",
                nivel="admin",
                ativo=True,
            )
            tenant_admin.set_senha("Senha!123")
            operacional = Usuario(
                id=3,
                organization_id=1,
                nome="Operacional",
                email="op@example.test",
                nivel="operacional",
                ativo=True,
            )
            operacional.set_senha("Senha!123")
            db.session.add_all([super_admin, tenant_admin, operacional])
            db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def _login_session(self, user_id=2, nivel="admin", nome="Tenant Admin", is_platform=False):
        with self.client.session_transaction() as sess:
            sess.update({
                "usuario_id": user_id,
                "nivel": nivel,
                "perfil": "super_admin" if is_platform else nivel,
                "usuario_nome": nome,
                "_last_active": 9999999999,
                "_csrf_token": "csrf-batch1",
                "security_version": 1,
            })

    def test_models_and_branding_edges(self):
        with self.app.app_context():
            org = db.session.get(Organization, 1)
            org.custom_domain = "loja.example.test"
            db.session.commit()
            self.assertEqual(org.hostnames, ["loja.example.test"])

            site = TenantSite(organization_id=1)
            self.assertIn("TenantSite", repr(site))

            sessao = InventarioSessao(id=99, organization_id=1, status="em_andamento")
            self.assertIn("InventarioSessao", repr(sessao))
            self.assertEqual(_quantidade_disponivel_apos(MagicMock(quantidade=5), -2), 3)

            PlatformSetting.set_value("base_domain", "zokyo.test")
            updated = PlatformSetting.set_value("base_domain", "novo.zokyo.test")
            self.assertEqual(updated.value, "novo.zokyo.test")

            defaults = [{"key": "aberta", "label": "Aberta", "color": "#123456"}]
            self.assertEqual(_options_from_json("{bad-json", defaults), defaults)
            self.assertEqual(_options_from_json('"not-a-list"', defaults), defaults)
            self.assertEqual(
                _options_from_json(
                    json.dumps([
                        "not-a-dict",
                        {"key": "", "label": "Sem chave"},
                        {"key": "valida", "label": "Valida"},
                        {"key": "valida", "label": "Duplicada"},
                    ]),
                    defaults,
                ),
                [{"key": "valida", "label": "Valida"}],
            )
            self.assertEqual(_options_from_json(json.dumps(["only-invalid"]), defaults), defaults)
            dumped = json.loads(_options_to_json([
                {"key": "", "label": "Vazia"},
                {"key": "k1", "label": "L1"},
                {"key": "k1", "label": "L1 dup"},
            ]))
            self.assertEqual(len(dumped), 1)
            self.assertEqual(dumped[0]["key"], "k1")

            ev = EventoLog(
                organization_id=1,
                tipo="teste",
                modulo="sistema",
                descricao="Evento sem criado_em",
                criado_em=None,
                previous_hash="0" * 64,
            )
            self.assertEqual(len(ev.calculate_integrity_hash()), 64)

            preset_time = datetime(2026, 1, 1, 12, 0, 0)
            ev2 = EventoLog(
                organization_id=1,
                tipo="teste",
                modulo="sistema",
                descricao="Evento com criado_em",
                criado_em=preset_time,
            )
            db.session.add(ev2)
            db.session.commit()
            self.assertEqual(ev2.criado_em, preset_time)

            from app.models.evento_log import _chain_evento_log
            fake_conn = MagicMock()
            fake_conn.execute.return_value.scalar_one_or_none.return_value = None
            ev3 = EventoLog(organization_id=1, tipo="teste", modulo="sistema", descricao="Falha head")
            with self.assertRaises(RuntimeError):
                _chain_evento_log(None, fake_conn, ev3)

            cfg = Configuracao.get(1)
            cfg.nome_empresa = ""
            cfg.cor_primaria_publica = ""
            cfg.cor_secundaria_publica = ""
            branding = get_branding(cfg)
            self.assertTrue(branding)

    def test_small_services_and_utils_edges(self):
        with self.app.app_context():
            with patch("app.services.platform_settings.has_app_context", return_value=False):
                self.assertTrue(platform_settings.get_base_domain())
            with patch("app.services.platform_settings.PlatformSetting.get_value", side_effect=OperationalError("stmt", {}, Exception("db"))):
                self.assertEqual(platform_settings.get_platform_setting("base_domain", "fallback.test"), "fallback.test")

            now_aware = datetime.now(timezone.utc)
            req = DataSubjectRequest(
                organization_id=1,
                request_type="access",
                requester_name="Titular",
                requester_email="t@example.test",
                channel="public",
                status="open",
                due_at=now_aware.replace(tzinfo=None) + timedelta(hours=12),
            )
            db.session.add(req)
            db.session.commit()
            result = privacy_deadlines.monitor_privacy_deadlines(now=now_aware)
            self.assertEqual(result["requests_approaching"], 1)

            part = Peca(organization_id=1, nome="Tela", codigo="T1", quantidade=10, custo=5)
            db.session.add(part)
            db.session.commit()
            with self.assertRaises(ValueError):
                inventory.receive_lot(part, 2, "L1", 1, 10_000_000.0, "compra")
            with self.assertRaises(ValueError):
                inventory.receive_lot(part, 2, "L2", 2_147_483_647, 10.0, "compra")

            cliente = Cliente(organization_id=1, nome="Cliente Foto", email="cf@example.test")
            db.session.add(cliente)
            db.session.flush()
            os_obj = OrdemServico(
                organization_id=1,
                cliente_id=cliente.id,
                usuario_id=2,
                defeito_alegado="Defeito",
                status="aberta",
            )
            db.session.add(os_obj)
            db.session.flush()
            foto = OSFoto(
                os_id=os_obj.id,
                usuario_id=2,
                filename="os_fotos/os_0001/inexistente.jpg",
                original_filename="inexistente.jpg",
                mime_type="image/jpeg",
                tamanho_bytes=10,
            )
            db.session.add(foto)
            db.session.commit()
            with patch("app.services.object_storage.hydrate", side_effect=OSError("missing")):
                zip_buf = privacy.export_subject_data(cliente, db.session.get(Usuario, 1), target_organization_id=1)
                with zipfile.ZipFile(zip_buf) as zf:
                    self.assertIn("dados.json", zf.namelist())

            inactive_user = Usuario(
                organization_id=1,
                nome="Inativo",
                email="inativo@example.test",
                nivel="operacional",
                ativo=True,
            )
            inactive_user.set_senha("Senha!123")
            db.session.add(inactive_user)
            db.session.commit()
            tok_obj, raw_tok = password_reset.criar_token(inactive_user, "127.0.0.1")
            inactive_user.ativo = False
            db.session.commit()
            with self.assertRaises(ValueError):
                password_reset.consumir_token(tok_obj, "NovaSenha!123")

            self.app.config.update(
                TESTING=False,
                SMTP_HOST="smtp.example.test",
                SMTP_PORT=2525,
                SMTP_STARTTLS=False,
                SMTP_USERNAME="",
                SMTP_PASSWORD="",
                MAIL_FROM="noreply@example.test",
            )
            with self.app.test_request_context("/"):
                with patch("app.utils.email_delivery.smtplib.SMTP") as smtp_mock:
                    password_reset.enviar_link(inactive_user, raw_tok)
                    smtp_instance = smtp_mock.return_value.__enter__.return_value
                    smtp_instance.starttls.assert_not_called()
                    smtp_instance.login.assert_not_called()

                with patch("app.utils.email_delivery.smtplib.SMTP") as smtp_mock2:
                    self.assertTrue(email_delivery.send_email("dest@example.test", "Assunto", "Corpo"))
                    smtp_inst2 = smtp_mock2.return_value.__enter__.return_value
                    smtp_inst2.starttls.assert_not_called()
                    smtp_inst2.login.assert_not_called()
            self.app.config["TESTING"] = True

            notif = Notification(
                organization_id=1,
                channel="whatsapp",
                recipient="5511999999999",
                event_type="teste",
                idempotency_key="idem-claimed-0",
                status="pending",
                payload={"message": "oi"},
            )
            db.session.add(notif)
            db.session.commit()
            with patch.object(Notification.query, "filter_by") as fb_mock:
                fb_mock.return_value.update.return_value = 0
                res_notif = notifications.process_notification(notif.id)
                self.assertEqual(res_notif.id, notif.id)

            os_sem_cliente = MagicMock(cliente=None)
            self.assertEqual(order_notifications.queue_order_event(os_sem_cliente, "os_criada", "idem-1"), [])

            with self.assertRaises(ValueError):
                portal.decidir_orcamento(MagicMock(id=99999, os_id=99999, organization_id=1, purpose="budget"), "approved")

            with patch(
                "app.services.privacy_encryption_audit.decrypt_value",
                return_value=f"{privacy_encryption_audit.PREFIX}still-prefixed",
            ):
                scan_res = privacy_encryption_audit.scan_privacy_encryption()
                self.assertGreaterEqual(sum(scan_res["unreadable"].values()), 1)

            message_templates.seed_default_templates(1)
            message_templates.seed_default_templates(1)

            plat_pol = PlatformRetentionPolicy(
                category="user_sessions",
                retention_days=30,
                active=True,
                approved_at=datetime.now(timezone.utc),
                approved_by_id=1,
                approval_reference="REF-1",
            )
            db.session.add(plat_pol)
            db.session.commit()
            self.assertEqual(retention.apply_platform_policy(plat_pol), 0)

            us = UserSession(
                organization_id=1,
                user_id=2,
                token_hash="h" * 64,
                security_version=1,
                expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
                revoked_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
            user_sessions.revoke_record(us, "teste")

        with self.app.test_request_context("/api/test", method="POST", data="[1, 2, 3]", content_type="application/json"):
            with self.assertRaises(BadRequest):
                request_data.get_request_data()

        with TemporaryDirectory() as tmpdir:
            missing_dir = Path(tmpdir) / "nao_existe"
            self.assertEqual(import_files.cleanup_expired_imports(missing_dir), 0)
            missing_dir.mkdir(parents=True, exist_ok=True)
            fake_file = missing_dir / ("a" * 32 + ".csv")
            fake_file.write_text("a,b\n1,2\n", encoding="utf-8")
            original_stat = Path.stat

            def stat_with_disappearing_file(path, *args, **kwargs):
                if path == fake_file:
                    raise FileNotFoundError
                return original_stat(path, *args, **kwargs)

            with patch.object(Path, "stat", autospec=True, side_effect=stat_with_disappearing_file):
                self.assertEqual(import_files.cleanup_expired_imports(missing_dir), 0)

        with self.app.test_request_context("/"):
            from flask import Response, g
            g.request_started_at = None
            resp = Response("ok", status=200)
            self.assertIs(observability.observe_response(resp), resp)

        target_obj = MagicMock(a=1, b=2)
        security.apply_allowed(target_obj, {"a": 10}, ["a", "b"])
        self.assertEqual(target_obj.a, 10)

        with patch("app.utils.operational_metrics.Path.exists", return_value=False):
            self.assertEqual(operational_metrics._network_totals(), (0, 0))
        with patch("app.utils.operational_metrics.Path.exists", return_value=True), patch(
            "app.utils.operational_metrics.Path.read_text",
            return_value="Inter-|\n face |\n lo: 100 1 0 0 0 0 0 0 200\n short: 1 2 3\n",
        ):
            self.assertEqual(operational_metrics._network_totals(), (100, 200))

    def test_cash_service_and_routes_complete(self):
        with self.app.app_context():
            self.assertEqual(cash._float("12.5"), 12.5)
            self.assertEqual(cash._float("invalid"), 0.0)
            with self.assertRaises(ValueError):
                cash.open_caixa(1, saldo_inicial=-5)

            resumo_vazio = cash.caixa_resumo(1)
            self.assertEqual(resumo_vazio["status"], "sem_abertura")

            sessao = cash.open_caixa(1, saldo_inicial=100, responsavel_id=2, responsavel_nome="Admin")
            self.assertEqual(cash.get_caixa_sessao(1, sessao.id).id, sessao.id)

            with self.assertRaises(ValueError):
                cash.add_caixa_movimento(1, sessao.id, "entrada", cash.MAX_VALOR_CAIXA + 10)
            with self.assertRaises(ValueError):
                cash.close_caixa(1, 9999, 100)
            with self.assertRaises(ValueError):
                cash.close_caixa(1, sessao.id, -1)

            cash.close_caixa(1, sessao.id, 100, "Fechamento ok")
            with self.assertRaises(ValueError):
                cash.add_caixa_movimento(1, sessao.id, "entrada", 10)

        self._login_session(user_id=2, nivel="admin")
        self.assertEqual(self.client.get("/api/cash/movimentos").status_code, 200)
        self.assertEqual(self.client.get("/api/cash/sessoes/9999").status_code, 404)
        self.assertEqual(self.client.get("/api/cash/movimentos?sessao_id=9999").status_code, 404)

        self.assertEqual(
            self.client.post(
                "/api/cash/sessoes/abrir",
                json={"saldo_inicial": "abc"},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/cash/sessoes/abrir",
                json={"saldo_inicial": -5},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/cash/sessoes/abrir",
                json={"saldo_inicial": cash.MAX_VALOR_CAIXA + 100},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )

        resp_open = self.client.post(
            "/api/cash/sessoes/abrir",
            json={"saldo_inicial": 50},
            headers={"X-CSRFToken": "csrf-batch1"},
        )
        self.assertEqual(resp_open.status_code, 201)
        sid = resp_open.get_json()["sessao"]["id"]

        self.assertEqual(self.client.get(f"/api/cash/sessoes/{sid}").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/cash/movimentos",
                json={"tipo": "entrada", "valor": "abc"},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/cash/movimentos",
                json={"tipo": "entrada", "valor": 0},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/cash/movimentos",
                json={"tipo": "invalido", "valor": 10},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/cash/movimentos",
                json={"tipo": "entrada", "valor": 20, "descricao": "Venda"},
                headers={"X-CSRFToken": "csrf-batch1"},
            ).status_code,
            201,
        )
        self.assertEqual(self.client.get(f"/api/cash/movimentos?sessao_id={sid}").status_code, 200)
        self.assertEqual(self.client.get("/api/cash/movimentos").status_code, 200)

    def test_billing_and_audit_integrity_edges(self):
        with self.app.app_context():
            with self.assertRaises(ValueError):
                billing.process_asaas_event({})
            with self.assertRaises(ValueError):
                billing.process_asaas_event({"id": "ev_1", "event": "PAYMENT_RECEIVED", "payment": {"subscription": "sub_unknown"}})

            sub = billing.ensure_trial_subscription(1)
            sub2 = billing.ensure_trial_subscription(1)
            self.assertEqual(sub.id, sub2.id)
            sub.provider = "asaas"
            sub.external_id = "sub_asaas_1"
            db.session.commit()

            billing.process_asaas_event({"id": "ev_overdue", "event": "PAYMENT_OVERDUE", "payment": {"subscription": "sub_asaas_1"}})
            self.assertEqual(sub.status, "past_due")
            billing.process_asaas_event({"id": "ev_del", "event": "SUBSCRIPTION_DELETED", "payment": {"subscription": "sub_asaas_1"}})
            self.assertEqual(sub.status, "cancelled")
            billing.process_asaas_event({"id": "ev_other", "event": "OTHER_EVENT", "payment": {"subscription": "sub_asaas_1"}})

            sub.status = "trialing"
            sub.trial_fim = datetime.now(timezone.utc) - timedelta(days=1)
            db.session.commit()
            with self.assertRaises(PermissionError):
                billing.assert_write_allowed(1)

            sub.status = "trialing"
            sub.trial_fim = datetime.now(timezone.utc) + timedelta(days=5)
            sub.plan.limites = {"max_users": -1, "max_storage_mb": 1}
            db.session.commit()
            billing.assert_write_allowed(1)
            billing.assert_limit(1, "max_users", 100)
            with self.assertRaises(PermissionError):
                billing.assert_storage_limit(1, 2 * 1024 * 1024)

            ev_leg = EventoLog(organization_id=1, tipo="t", modulo="m", descricao="d")
            db.session.add(ev_leg)
            db.session.commit()
            with patch("app.services.audit_integrity.AuditChainHead") as head_cls_mock:
                head_cls_mock.query.filter_by.return_value.first.return_value = None
                ver_no_head = audit_integrity.verify_event_chain()
                self.assertTrue(any(e["reason"] == "chain_head_missing" for e in ver_no_head["errors"]))
                with self.assertRaises(RuntimeError):
                    audit_integrity.backfill_legacy_events()

            fake_unhashed = MagicMock(integrity_hash=None)
            with patch("app.services.audit_integrity.EventoLog") as ev_cls_mock:
                ev_cls_mock.query.execution_options.return_value.order_by.return_value.all.return_value = [fake_unhashed]
                ver_leg = audit_integrity.verify_event_chain()
                self.assertEqual(ver_leg["legacy"], 1)
                with self.assertRaises(RuntimeError):
                    audit_integrity.backfill_legacy_events()

            self.assertEqual(audit_integrity.backfill_legacy_events(), 0)
            with patch("app.services.audit_integrity.latest_anchor", return_value=(Path("/tmp/a"), {"last_event_id": None, "head_hash": "x"})):
                self.assertEqual(audit_integrity.verify_saved_anchor("/tmp"), Path("/tmp/a"))
            audit_integrity.assert_event_chain(record_success=True, anchor_dir=None)

    def test_domain_resolution_and_tenant_site_bundle_edges(self):
        bundle_dir = TemporaryDirectory()
        self.addCleanup(bundle_dir.cleanup)
        self.app.config["SITES_UPLOAD_FOLDER"] = bundle_dir.name

        self.assertFalse(domain_resolution.is_valid_host(""))
        self.assertIsNone(domain_resolution.resolve_organization_from_host(None))
        self.assertIsNone(domain_resolution.resolve_organization_from_current_request())

        with self.app.test_request_context("/", headers={"Host": "assistencia-1.tamanini.dev.br"}):
            self.assertEqual(domain_resolution.resolve_organization_from_host(None).id, 1)
            self.assertEqual(domain_resolution.resolve_organization_from_current_request().id, 1)

        with self.app.test_request_context("/", headers={"Host": "bad host!!"}):
            self.assertIsNone(domain_resolution.resolve_organization_from_host("bad host!!"))

        with self.app.app_context():
            self.assertEqual(
                domain_resolution.validate_unique_domain("assistencia-1.tamanini.dev.br", organization_id=1),
                "assistencia-1.tamanini.dev.br",
            )
            with self.assertRaises(domain_resolution.DomainResolutionError):
                domain_resolution.validate_unique_domain("assistencia-2.outrodominio.com.br", organization_id=1)
            self.assertEqual(
                domain_resolution.validate_unique_subdomain("novo-sub", organization_id=1),
                "novo-sub",
            )

            site = TenantSite(organization_id=1)
            db.session.add(site)
            db.session.commit()

            with self.app.test_request_context("/"):
                self.assertIsNone(tenant_site_bundle.send_bundle_file(site, "index.html"))

            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle._safe_member(".git/config")
            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle._safe_member("sub/id_rsa")
            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, MagicMock(filename="site.txt"))

            def _make_zip(entries: dict[str, bytes | str], symlink: bool = False) -> MagicMock:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as zf:
                    if symlink:
                        zi = zipfile.ZipInfo("link.html")
                        zi.create_system = 3
                        zi.external_attr = 0o120777 << 16
                        zf.writestr(zi, "index.html")
                    for k, v in entries.items():
                        zf.writestr(k, v)
                buf.seek(0)
                return MagicMock(filename="bundle.zip", stream=buf)

            self.app.config["SITES_MAX_FILES"] = 2
            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"a.html": "1", "b.html": "2", "c.html": "3"}))
            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"index.html": "1", "a/": "", "b/": ""}))
            self.app.config["SITES_MAX_FILES"] = 2000

            self.app.config["SITES_MAX_BUNDLE_MB"] = 0
            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"index.html": "12345"}))
            self.app.config["SITES_MAX_BUNDLE_MB"] = 50

            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"index.html": "<h1>Oi</h1>"}, symlink=True))

            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"other.html": "<h1>Sem index</h1>"}))

            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"d1/a.html": "1", "d2/b.html": "2"}))

            with self.assertRaises(tenant_site_bundle.SiteBundleError):
                tenant_site_bundle.publish_bundle(site, _make_zip({"d1/other.html": "1"}))

            for assets in (
                {"Assets.js": "1", "assets.js": "2"},
                {"assets": "1", "assets/app.js": "2"},
                {"assets/app.js:stream": "1"},
                {"assets/NUL.txt": "1"},
            ):
                with self.subTest(assets=assets):
                    with self.assertRaises(tenant_site_bundle.SiteBundleError):
                        tenant_site_bundle.publish_bundle(site, _make_zip({"index.html": "ok", **assets}))
            self.assertIsNone(site.site_bundle_version)
            self.assertEqual(list((Path(bundle_dir.name) / str(site.organization_id)).iterdir()), [])

            pub_res = tenant_site_bundle.publish_bundle(
                site,
                _make_zip({"./": "", "dist/": "", "dist/index.html": "<h1>SPA</h1>", "dist/app.js": "console.log(1);"}),
            )
            self.assertEqual(pub_res["files"], 2)

            with self.app.test_request_context("/"):
                self.assertIsNone(tenant_site_bundle.send_bundle_file(site, "../outside.txt"))
                spa_resp = tenant_site_bundle.send_bundle_file(site, "rota-spa")
                self.assertEqual(spa_resp.status_code, 200)

            site_missing_dir = TenantSite(
                organization_id=1,
                site_mode="upload",
                site_bundle_version="nonexistent_ver",
            )
            self.assertIsNone(tenant_site_bundle.bundle_directory(site_missing_dir))
            self.assertFalse(tenant_site_bundle.unpublish_bundle(site_missing_dir))

    def test_tenant_provisioning_and_production_readiness_edges(self):
        with self.app.app_context():
            with self.assertRaises(tenant_provisioning.TenantProvisioningError):
                tenant_provisioning.unique_slug_for_name("!!!")

            slug_dup = tenant_provisioning.unique_slug_for_name("Assistencia 1")
            self.assertEqual(slug_dup, "assistencia-1-2")

            with self.assertRaises(tenant_provisioning.TenantProvisioningError):
                tenant_provisioning.provision_tenant(
                    name="",
                    slug="valid-slug",
                    owner_name="Dono",
                    owner_email="dono@example.test",
                )

            org_clash = Organization(nome="Clash", slug="clash-slug", subdomain="clash-sub", ativo=True)
            db.session.add(org_clash)
            db.session.commit()
            with self.assertRaises(tenant_provisioning.TenantProvisioningError):
                tenant_provisioning.provision_tenant(
                    name="Clash 2",
                    slug="clash-sub",
                    owner_name="Dono",
                    owner_email="dono2@example.test",
                )

            org_no_pw, owner_no_pw = tenant_provisioning.provision_tenant(
                name="Sem Senha Org",
                slug="sem-senha-org",
                owner_name="Dono Sem Senha",
                owner_email="semsenha@example.test",
                owner_password=None,
                provision_dns=False,
            )
            self.assertFalse(owner_no_pw.ativo)

            base_env = {
                "FLASK_ENV": "production",
                "SECRET_KEY": "S" * 40,
                "DATABASE_URL": "mysql+pymysql://u:p@db/zokyo",
                "FIELD_ENCRYPTION_KEY": "F" * 40,
                "ENCRYPTION_SALT": "E" * 32,
                "BLIND_INDEX_KEY": "B" * 40,
                "REPORTS_UPLOAD_FOLDER": "/var/lib/zokyo/reports",
                "ALERT_WEBHOOK_URL": "https://hooks.example.test/alert",
                "ALERT_WEBHOOK_ALLOWED_HOSTS": "other.example.test",
                "SMTP_HOST": "smtp.example.test",
                "MAIL_FROM": "noreply@example.test",
                "WHATSAPP_CLOUD_API_TOKEN": "tok",
                "WHATSAPP_CLOUD_PHONE_NUMBER_ID": "not-digits",
                "WHATSAPP_CLOUD_API_VERSION": "v21.0",
                "WHATSAPP_APP_SECRET": "",
                "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "",
                "WHATSAPP_CLOUD_TEMPLATES": "{bad-json",
                "ASAAS_API_KEY": "asaas_key",  # pragma: allowlist secret
                "ASAAS_WEBHOOK_TOKEN": "short",
                "S3_BUCKET": "my-bucket",
                "S3_ACCESS_KEY_ID": "",
                "S3_SECRET_ACCESS_KEY": "",
                "REDIS_URL": "http://bad-redis-scheme",
            }
            issues = production_readiness.check_production_readiness(base_env, strict_integrations=True)
            codes = {item.code for item in issues}
            self.assertIn("ALERT_WEBHOOK_ALLOWED_HOSTS", codes)
            self.assertIn("WHATSAPP_CLOUD", codes)
            self.assertIn("WHATSAPP_WEBHOOK", codes)
            self.assertIn("WHATSAPP_TEMPLATES", codes)
            self.assertIn("ASAAS_WEBHOOK_TOKEN", codes)
            self.assertIn("S3_STORAGE", codes)
            self.assertIn("REDIS_URL", codes)

            base_env["WHATSAPP_CLOUD_TEMPLATES"] = "{}"
            issues_empty_tpl = production_readiness.check_production_readiness(base_env, strict_integrations=True)
            self.assertIn("WHATSAPP_TEMPLATES", {item.code for item in issues_empty_tpl})

    def test_admin_modules_edges(self):
        with self.app.app_context():
            with self.assertRaises(ValueError):
                _billing_cycle(MultiDict({"ciclo": "INVALID"}))
            with self.assertRaises(ValueError):
                _plan_values_from_form(MultiDict({"code": "", "nome": ""}), current=None)
            with self.assertRaises(ValueError):
                _plan_values_from_form(
                    MultiDict({"code": "novo-plano", "nome": "Novo", "max_users": "5", "preco_mensal": "-1"}),
                    current=None,
                )
            with self.assertRaises(LookupError):
                update_plan_from_form(9999, MultiDict({"code": "x", "nome": "X"}))
            with self.assertRaises(LookupError):
                delete_plan_by_id(9999)

            sub = billing.ensure_trial_subscription(1)
            db.session.commit()
            with self.assertRaises(ValueError):
                delete_plan_by_id(sub.plan_id)

            with self.assertRaises(BadRequest):
                assign_subscription_from_form(MultiDict({
                    "organization_id": "1",
                    "plan_id": str(sub.plan_id),
                    "status": "invalid_status",
                }))
            self.assertEqual(plan_json(sub.plan)["code"], "starter")

            now = datetime.now(timezone.utc).replace(tzinfo=None)
            self.assertTrue(_job_stale(MagicMock(consecutive_failures=1), now))
            self.assertFalse(_job_stale(MagicMock(consecutive_failures=0, last_success_at=None), now))
            self.assertFalse(_job_stale(
                MagicMock(
                    consecutive_failures=0,
                    last_success_at=datetime.now(timezone.utc),
                    job_name="processar_notificacoes",
                ),
                now,
            ))

            @global_admin_required
            def _protected_view():
                return "ok"

            with self.app.test_request_context("/platform"):
                from flask import g, session
                g.current_user = None
                session.clear()
                resp = _protected_view()
                self.assertEqual(resp.status_code, 302)

            with self.app.test_request_context("/platform"):
                from flask import g, session
                g.current_user = None
                session["usuario_id"] = 1
                self.assertEqual(_protected_view(), "ok")

            ok, msg = create_organization_from_form(MultiDict({"name": ""}))
            self.assertFalse(ok)
            self.assertTrue(msg)

            org = db.session.get(Organization, 1)
            org.subdomain = "sub-org-1"
            org.custom_domain = None
            db.session.commit()
            ensure_domain(org)
            self.assertTrue(org.custom_domain)
            _apply_subscription(org, MultiDict({}))
            update_organization_from_form(1, MultiDict({"name": "", "active": "on"}))

    def test_permissions_auth_rate_limit_pdf_payment_laudos_edges(self):
        with self.app.app_context():
            self.assertTrue(permissions.is_public_endpoint(None))
            self.assertFalse(permissions.user_can_access_org(None, 1))
            self.assertFalse(permissions.user_can_access_org(MagicMock(organization_id="bad"), "bad"))
            op_user = db.session.get(Usuario, 3)
            self.assertTrue(permissions.same_organization(op_user, MagicMock(organization_id=None)))
            with patch("app.utils.permissions._get_model", return_value=None):
                self.assertTrue(permissions._resource_visible_to_user(op_user, "pages.os_detalhe", "id", 1))

            with self.app.test_request_context("/api/os/1", method="GET"):
                from flask import request
                self.assertFalse(permissions.abac_allows_request(None))
                request.view_args = {"organization_id": 999}
                self.assertFalse(permissions.abac_allows_request(op_user))
                resp_deny, status_deny = permissions._deny(403, "Negado", permission=None)
                self.assertEqual(status_deny, 403)
                self.assertNotIn("permissao", resp_deny.get_json())

            with self.app.test_request_context("/api/os", method="OPTIONS"):
                self.assertIsNone(permissions.enforce_request_authorization())

            @permissions.permission_required("os.view", api=True)
            def _api_perm_view():
                return "ok"

            @permissions.permission_required("os.view", api=False)
            def _page_perm_view():
                return "ok"

            with self.app.test_request_context("/os/1", method="GET"):
                from flask import request, session
                session["usuario_id"] = 3
                request.view_args = {"organization_id": 999}
                resp_api, st_api = _api_perm_view()
                self.assertEqual(st_api, 404)
                with self.assertRaises( Exception):
                    _page_perm_view()

            raw_tok = "tok-bearer-test-123"
            tok_hash = auth_utils._hash_token(raw_tok)
            sess_rec = UserSession(
                organization_id=1,
                user_id=3,
                token_hash=tok_hash,
                security_version=1,
                last_seen_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=10),
                expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
            )
            db.session.add(sess_rec)
            db.session.commit()

            with self.app.test_request_context("/api/os", headers={"Authorization": f"Bearer {raw_tok}"}):
                authed = auth_utils.authenticate_bearer_session()
                self.assertEqual(authed.id, 3)

            op_user.must_change_password = True
            db.session.commit()
            with self.app.test_request_context("/api/v1/usuarios/alterar-senha", method="POST", headers={"Authorization": f"Bearer {raw_tok}"}):
                self.assertEqual(auth_utils.authenticate_bearer_session().id, 3)
            op_user.must_change_password = False

            op_user.ativo = False
            db.session.commit()
            with self.app.test_request_context("/api/os", headers={"Authorization": f"Bearer {raw_tok}"}):
                self.assertIsNone(auth_utils.authenticate_bearer_session())
            op_user.ativo = True
            org1 = db.session.get(Organization, 1)
            org1.ativo = False
            db.session.commit()
            with self.app.test_request_context("/api/os", headers={"Authorization": f"Bearer {raw_tok}"}):
                self.assertIsNone(auth_utils.authenticate_bearer_session())
            org1.ativo = True
            db.session.commit()

            @auth_utils.nivel_required("admin")
            def _nivel_view():
                return "ok"

            with self.app.test_request_context("/api/test"):
                from flask import session
                session["usuario_id"] = 2
                session["nivel"] = "admin"
                with patch("app.utils.auth.has_app_context", return_value=False):
                    self.assertEqual(_nivel_view(), "ok")

            with self.app.test_request_context("/api/test"):
                from flask import session
                session["usuario_id"] = 2
                session["nivel"] = "admin"
                with patch.object(db.session, "get", side_effect=RuntimeError("no session")):
                    self.assertEqual(_nivel_view(), "ok")

            @auth_utils.platform_controlled_page_required
            def _plat_page():
                return "ok"

            @auth_utils.platform_controlled_api_required
            def _plat_api():
                return "ok"

            with self.app.test_request_context("/test"):
                self.assertEqual(_plat_page().status_code, 302)
                resp_pa, st_pa = _plat_api()
                self.assertEqual(st_pa, 401)

            now_utc = datetime.now(timezone.utc)
            with patch.object(db.session, "get") as get_mock:
                rec_aware = MagicMock(
                    bloqueado_ate=now_utc + timedelta(seconds=30),
                    ultima_falha=now_utc - timedelta(minutes=10),
                    falhas=5,
                )
                get_mock.return_value = rec_aware
                locked, _ = rate_limit.check_lock("198.51.100.10")
                self.assertTrue(locked)

                rec_expired = MagicMock(
                    bloqueado_ate=None,
                    ultima_falha=now_utc - timedelta(minutes=10),
                    falhas=3,
                )
                get_mock.return_value = rec_expired
                locked2, _ = rate_limit.check_lock("198.51.100.10")
                self.assertFalse(locked2)

                rec_no_uf = MagicMock(bloqueado_ate=None, ultima_falha=None, falhas=1)
                get_mock.return_value = rec_no_uf
                rate_limit.check_lock("198.51.100.10")
                rate_limit.register_fail("198.51.100.10")

            api_ip = rate_limit._api_rate_key("198.51.100.20")
            db.session.add(rate_limit.ApiRateLimit(
                ip=api_ip,
                endpoint="ep_test",
                hits=5,
                janela_inicio=now_utc - timedelta(seconds=120),
            ))
            db.session.commit()
            self.assertEqual(rate_limit.hit_rate_limit("198.51.100.20", "ep_test", max_hits=2, window_seconds=60), 0)

            cfg = Configuracao.get(1)
            cfg.email = "contato@assistencia.test"
            cfg.logo_url = "https://assistencia.test/static/img/logo.png"
            cfg.pix_chave = ""
            db.session.commit()

            cliente = Cliente(
                organization_id=1,
                nome="Cliente Completo",
                cpf="12345678909",
                telefone="11999998888",
                email="cli@example.test",
                cep="01001000",
                endereco="Rua A",
                numero_casa="10",
            )
            db.session.add(cliente)
            db.session.flush()
            os_obj = OrdemServico(
                organization_id=1,
                cliente_id=cliente.id,
                usuario_id=2,
                defeito_alegado="normal words before " + ("Superlongwordwithoutspaces" * 6),
                status="aberta",
            )
            db.session.add(os_obj)
            db.session.commit()
            pdf_bytes = pdf_gen.gerar_pdf_os(os_obj)
            self.assertTrue(pdf_bytes.startswith(b"%PDF"))

            tx_no_os = Transacao(organization_id=1, tipo="receita", valor=100, descricao="Avulsa", status="pendente")
            tx_with_os = Transacao(
                organization_id=1,
                os_id=os_obj.id,
                tipo="receita",
                valor=150,
                descricao="OS",
                status="pendente",
            )
            db.session.add_all([tx_no_os, tx_with_os])
            db.session.commit()
            self.assertIsNone(payment_gateways._pix_payload(tx_no_os, cfg))
            self.assertTrue(payment_gateways._provider_configured("pix"))
            self.assertIsNone(payment_gateways._billing_customer(tx_no_os))
            cust_no_os = payment_gateways._asaas_customer_payload(tx_no_os)
            self.assertNotIn("cpfCnpj", cust_no_os)
            cust_with_os = payment_gateways._asaas_customer_payload(tx_with_os)
            self.assertEqual(cust_with_os["addressNumber"], "10")

            with patch("app.services.payment_gateways._asaas_customer_id", return_value="cus_1"), patch(
                "app.services.payment_gateways._asaas_request",
                return_value={"id": "pay_1", "status": "PENDING", "invoiceUrl": "https://asaas.test/inv"},
            ):
                boleto_res = payment_gateways._generate_asaas_payment(
                    tx_with_os, "boleto", datetime.now(timezone.utc) + timedelta(days=3)
                )
                self.assertEqual(boleto_res.method, "boleto")

            empty_method_res = payment_gateways.PaymentResult(
                gateway="manual", method="", provider_id="p1", status="pending"
            )
            payment_gateways.apply_payment(tx_no_os, empty_method_res)

            laudo = laudos.criar_rascunho(os_obj.id, db.session.get(Usuario, 2))
            laudo.numero = "LAU-2026-000999"
            laudo.ano = 2026
            laudo.defeito_relatado = "Defeito"
            laudo.inspecao_visual = "Inspecao"
            laudo.testes_realizados = "Testes"
            laudo.diagnostico_tecnico = "Diag"
            laudo.conclusao_tecnica = "Conclusao"
            laudo.estado_final = "Reparado"
            laudo.empresa_snapshot = {"nome_empresa": "Loja", "logo_url": "/static/img/missing_logo_xyz.png"}
            db.session.commit()
            pdf_laudo_sem_fotos = laudos.gerar_pdf_laudo(laudo)
            self.assertTrue(pdf_laudo_sem_fotos.startswith(b"%PDF"))

            fake_logo = Path(self.app.root_path) / "test_logo_tmp.png"
            from PIL import Image
            img = Image.new("RGB", (60, 60), color=(255, 0, 0))
            img.save(fake_logo, format="PNG")
            try:
                laudo.empresa_snapshot = {"nome_empresa": "Loja", "logo_url": "/static/test_logo_tmp.png"}
                pdf_laudo_com_logo = laudos.gerar_pdf_laudo(laudo)
                self.assertTrue(pdf_laudo_com_logo.startswith(b"%PDF"))
            finally:
                if fake_logo.exists():
                    fake_logo.unlink()

            foto_ghost = LaudoFoto(
                laudo_id=laudo.id,
                organization_id=1,
                tipo="geral",
                storage_key="1/ghost/missing.jpg",
                thumbnail_key="1/ghost/missing-thumb.jpg",
                mime_type="image/jpeg",
                tamanho_bytes=10,
                largura=100,
                altura=100,
                sha256="a" * 64,
                usuario_id=2,
            )
            db.session.add(foto_ghost)
            db.session.commit()
            laudos.remover_foto(foto_ghost, db.session.get(Usuario, 2))
            db.session.commit()
