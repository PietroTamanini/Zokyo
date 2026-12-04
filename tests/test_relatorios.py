import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
from types import SimpleNamespace

from sqlalchemy.orm import Query

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    EventoLog,
    Fornecedor,
    InventoryLot,
    Notification,
    OrdemServico,
    Organization,
    Peca,
    SavedReport,
    Transacao,
    Usuario,
)
from app.services.scheduled_reports import process_scheduled_reports


def make_app():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        org1 = Organization(id=1, nome="Um", slug="um")
        org2 = Organization(id=2, nome="Dois", slug="dois")
        finance = Usuario(nome="Financeiro", email="fin@example.com", nivel="financeiro", ativo=True, organization_id=1)
        operation = Usuario(nome="Operacao", email="op@example.com", nivel="operacional", ativo=True, organization_id=1)
        other = Usuario(nome="Outro", email="other@example.com", nivel="admin", ativo=True, organization_id=2)
        for user in (finance, operation, other):
            user.set_senha("Senha!123")
        visible_client = Cliente(nome="=CLIENTE VISIVEL", telefone="47999999999", organization_id=1)
        hidden_client = Cliente(nome="CLIENTE OCULTO", telefone="47999999998", organization_id=2)
        db.session.add_all([org1, org2, finance, operation, other, visible_client, hidden_client])
        db.session.flush()
        now = datetime.now(timezone.utc)
        db.session.add_all([
            OrdemServico(
                organization_id=1, cliente_id=visible_client.id, usuario_id=finance.id,
                tipo_aparelho="Notebook", marca="Dell", modelo="XPS", status="recepcao",
                valor_servico=100, data_entrada=now,
            ),
            OrdemServico(
                organization_id=2, cliente_id=hidden_client.id, usuario_id=other.id,
                tipo_aparelho="Oculto", marca="Oculta", modelo="Oculto", status="recepcao",
                valor_servico=900, data_entrada=now,
            ),
            Transacao(organization_id=1, tipo="receita", valor=100, status="pago", criado_em=now),
            Transacao(organization_id=2, tipo="receita", valor=900, status="pago", criado_em=now),
        ])
        db.session.commit()
        return app, finance.id, operation.id


def login(client, user_id, role):
    with client.session_transaction() as session:
        session["usuario_id"] = user_id
        session["nivel"] = role
        session["_last_active"] = 9999999999


def test_relatorio_e_exportacoes_respeitam_tenant():
    app, finance_id, _operation_id = make_app()
    client = app.test_client()
    login(client, finance_id, "financeiro")
    current_day = datetime.now(timezone.utc).date().isoformat()
    period = f"?inicio={current_day}&fim={current_day}"

    page = client.get(f"/relatorios{period}")
    csv_response = client.get(f"/relatorios/ordens.csv{period}")
    xlsx = client.get(f"/relatorios/gerencial.xlsx{period}")
    pdf = client.get(f"/relatorios/gerencial.pdf{period}")

    assert page.status_code == 200
    assert "CLIENTE OCULTO" not in page.get_data(as_text=True)
    assert "R$ 100,00" in page.get_data(as_text=True)
    csv_text = csv_response.data.decode("utf-8-sig")
    assert "'=CLIENTE VISIVEL" in csv_text
    assert "CLIENTE OCULTO" not in csv_text
    csv_rows = list(csv.reader(StringIO(csv_text), delimiter=";"))
    assert csv_rows[0] == ["OS", "Entrada", "Cliente", "Equipamento", "Status", "Técnico", "Total"]
    assert len(csv_rows[1]) == len(csv_rows[0])
    assert csv_rows[1][2:5] == ["'=CLIENTE VISIVEL", "Notebook Dell XPS", "Recepção"]
    assert xlsx.data.startswith(b"PK")
    assert pdf.data.startswith(b"%PDF")


def test_relatorio_normaliza_periodos_invalidos_invertidos_e_longos():
    app, finance_id, _operation_id = make_app()
    client = app.test_client()
    login(client, finance_id, "financeiro")

    assert client.get("/relatorios?inicio=invalido&fim=invalido").status_code == 200
    assert client.get("/relatorios?inicio=2026-12-31&fim=2026-01-01").status_code == 200
    assert client.get("/relatorios?inicio=2020-01-01&fim=2026-12-31").status_code == 200


def test_operacional_sem_permissao_nao_acessa_relatorios():
    app, _finance_id, operation_id = make_app()
    client = app.test_client()
    login(client, operation_id, "operacional")
    assert client.get("/relatorios").status_code == 403
    assert client.get("/relatorios/ordens.csv").status_code == 403
    assert client.get("/relatorios/precos-fornecedores").status_code == 403


def test_comparativo_fornecedores_usa_ultima_entrada_e_isola_tenant():
    app, finance_id, _ = make_app()
    client = app.test_client()
    login(client, finance_id, "financeiro")
    with app.app_context():
        org1, org2 = Organization.query.order_by(Organization.id).all()
        catalog_item = Peca(organization_id=org1.id, nome="Bateria A")
        foreign_item = Peca(organization_id=org2.id, nome="Peça de Outra Empresa")
        supplier_a = Fornecedor(organization_id=org1.id, nome="Fornecedor Alfa")
        supplier_b = Fornecedor(organization_id=org1.id, nome="Fornecedor Beta")
        foreign_supplier = Fornecedor(organization_id=org2.id, nome="Fornecedor Confidencial")
        db.session.add_all([catalog_item, foreign_item, supplier_a, supplier_b, foreign_supplier])
        db.session.flush()
        now = datetime.now(timezone.utc)
        db.session.add_all([
            InventoryLot(organization_id=org1.id, part_id=catalog_item.id, supplier_id=supplier_a.id,
                code="ALFA-ANTIGO", quantity=2, initial_quantity=2, unit_cost=12, received_at=now - timedelta(days=10)),
            InventoryLot(organization_id=org1.id, part_id=catalog_item.id, supplier_id=supplier_a.id,
                code="ALFA-ATUAL", quantity=3, initial_quantity=3, unit_cost=10, received_at=now),
            InventoryLot(organization_id=org1.id, part_id=catalog_item.id, supplier_id=supplier_b.id,
                code="BETA-ATUAL", quantity=1, initial_quantity=1, unit_cost=8, received_at=now),
            InventoryLot(organization_id=org2.id, part_id=foreign_item.id, supplier_id=foreign_supplier.id,
                code="SEGREDO", quantity=1, initial_quantity=1, unit_cost=1, received_at=now),
        ])
        db.session.commit()

    response = client.get("/relatorios/precos-fornecedores")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Histórico de preços por fornecedor" in html
    assert "ALFA-ATUAL" in html and "ALFA-ANTIGO" not in html
    assert "BETA-ATUAL" in html
    assert "Fornecedor Confidencial" not in html and "SEGREDO" not in html
    filtered = client.get("/relatorios/precos-fornecedores?q=Alfa")
    assert filtered.status_code == 200
    assert "Fornecedor Alfa" in filtered.get_data(as_text=True)
    assert "Fornecedor Beta" not in filtered.get_data(as_text=True)
    empty = client.get("/relatorios/precos-fornecedores?q=inexistente&page=0")
    assert empty.status_code == 200
    assert "Nenhuma entrada com fornecedor" in empty.get_data(as_text=True)


def test_agendamento_exige_permissao_de_exportacao_no_cadastro_e_no_envio():
    app, finance_id, _ = make_app()
    client = app.test_client()
    login(client, finance_id, "financeiro")
    with client.session_transaction() as current:
        current["_csrf_token"] = "report-csrf"
    form = {
        "_csrf_token": "report-csrf", "nome": "Resumo", "frequencia": "daily",
        "destinatario": "gestor@example.com",
    }
    assert client.post("/relatorios/salvos", data=form).status_code == 302
    with app.app_context():
        report = SavedReport.query.one()
        report.next_run_at = datetime.now(timezone.utc)
        db.session.get(Usuario, finance_id).permissoes_negadas = ["relatorios.export"]
        db.session.commit()
        assert process_scheduled_reports() == 0
        assert not report.active
        assert Notification.query.filter_by(event_type="scheduled_report").count() == 0
    assert client.post("/relatorios/salvos", data=form).status_code == 403
    assert client.post("/relatorios/salvos", data={**form, "frequencia": ""}).status_code == 302


def test_relatorio_na_fila_revalida_autorizacao_antes_de_enviar(monkeypatch):
    from app.services import notifications

    app, finance_id, _ = make_app()
    sent = []
    monkeypatch.setattr(notifications, "send_email", lambda *args: sent.append(args) or {"sucesso": True})
    with app.app_context():
        report = SavedReport(
            organization_id=1, user_id=finance_id, name="Resumo",
            filters={"inicio": "2025-02-01", "fim": "2025-02-28"},
            frequency="daily", recipient="gestor@example.com", next_run_at=datetime.now(timezone.utc),
        )
        db.session.add(report)
        db.session.add(Transacao(
            organization_id=1, tipo="receita", valor=25, status="pago",
            criado_em=datetime(2025, 2, 28, 23, 59),
        ))
        db.session.add(Transacao(
            organization_id=1, tipo="despesa", valor=7, status="pago",
            criado_em=datetime(2025, 2, 1),
        ))
        db.session.commit()
        assert process_scheduled_reports() == 1
        queued = Notification.query.filter_by(event_type="scheduled_report").one()
        assert "01/02/2025 a 28/02/2025" in queued.payload["message"]
        assert "Receitas pagas: R$ 25.00" in queued.payload["message"]
        assert "Despesas pagas: R$ 7.00" in queued.payload["message"]
        assert "Saldo: R$ 18.00" in queued.payload["message"]
        assert "Ordens: 0" in queued.payload["message"]
        assert notifications.process_notification(queued.id).status == "sent"
        revoked, created = notifications.enqueue_email(
            1, report.recipient, "Resumo", "Conteúdo", "scheduled_report",
            f"scheduled-report-{report.id}-2026-01-01",
        )
        assert created
        db.session.get(Usuario, finance_id).permissoes_negadas = ["relatorios.export"]
        db.session.commit()
        assert notifications.process_notification(revoked.id).status == "superseded"
        assert len(sent) == 1


def test_agendador_ignora_empresa_inativa_ate_reativacao():
    app, finance_id, _ = make_app()
    with app.app_context():
        company = db.session.get(Organization, 1)
        company.ativo = False
        report = SavedReport(
            organization_id=1, user_id=finance_id, name="Resumo", filters={},
            frequency="daily", recipient="gestor@example.com",
            next_run_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        db.session.add(report)
        db.session.commit()
        assert process_scheduled_reports() == 0
        assert report.active and report.last_run_at is None
        assert Notification.query.filter_by(event_type="scheduled_report").count() == 0
        company.ativo = True
        db.session.commit()
        assert process_scheduled_reports() == 1


def test_agendador_ignora_relatorio_que_deixou_de_ser_elegivel_antes_do_lock(monkeypatch):
    app, finance_id, _ = make_app()
    with app.app_context():
        db.session.add(SavedReport(
            organization_id=1, user_id=finance_id, name="Resumo", filters={},
            frequency="daily", recipient="gestor@example.com",
            next_run_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        ))
        db.session.commit()
        monkeypatch.setattr(Query, "with_for_update", lambda self: SimpleNamespace(
            populate_existing=lambda: SimpleNamespace(first=lambda: None),
        ))
        assert process_scheduled_reports() == 0
        assert Notification.query.filter_by(event_type="scheduled_report").count() == 0


def test_filtro_salvo_e_relatorio_agendado_entram_na_fila():
    app, finance_id, _ = make_app()
    client = app.test_client()
    login(client, finance_id, "financeiro")
    with client.session_transaction() as current:
        current["_csrf_token"] = "report-csrf"
    response = client.post("/relatorios/salvos", data={
        "_csrf_token": "report-csrf", "nome": "Resumo diario", "inicio": "2026-01-01",
        "fim": "2026-12-31", "frequencia": "daily", "destinatario": "gestor@example.com",
    })
    assert response.status_code == 302
    with app.app_context():
        report = SavedReport.query.one()
        report.next_run_at = datetime.now(timezone.utc)
        report_id = report.id
        db.session.commit()
        assert process_scheduled_reports() == 1
        notification = Notification.query.filter_by(event_type="scheduled_report").one()
        assert notification.recipient == "gestor@example.com"
        assert report.last_run_at is not None
        report.next_run_at = datetime.now(timezone.utc)
        db.session.commit()
        assert process_scheduled_reports() == 0
        assert report.next_run_at > report.last_run_at
        assert Notification.query.filter_by(event_type="scheduled_report").count() == 1

    invalid_name = client.post("/relatorios/salvos", data={
        "_csrf_token": "report-csrf", "nome": "", "frequencia": "daily", "destinatario": "gestor@example.com",
    })
    invalid_frequency = client.post("/relatorios/salvos", data={
        "_csrf_token": "report-csrf", "nome": "Ruim", "frequencia": "yearly", "destinatario": "gestor@example.com",
    })
    invalid_email = client.post("/relatorios/salvos", data={
        "_csrf_token": "report-csrf", "nome": "Ruim", "frequencia": "weekly", "destinatario": "email-ruim",
    })
    delete_response = client.post(f"/relatorios/salvos/{report_id}/excluir", data={"_csrf_token": "report-csrf"})

    assert invalid_name.status_code == 302
    assert invalid_frequency.status_code == 302
    assert invalid_email.status_code == 302
    assert delete_response.status_code == 302

    with app.app_context():
        events = EventoLog.query.filter_by(modulo="relatorios").order_by(EventoLog.id).all()
        assert [event.tipo for event in events] == ["criacao", "exclusao"]
        assert {event.organization_id for event in events} == {1}
        assert events[0].operacao == f"Relatorio salvo #{report_id} criado"
        assert events[0].descricao == "frequencia=daily"
        assert events[1].operacao == f"Relatorio salvo #{report_id} removido"
        combined = " ".join(f"{event.operacao or ''} {event.descricao or ''}" for event in events)
        assert "Resumo diario" not in combined
        assert "gestor@example.com" not in combined
