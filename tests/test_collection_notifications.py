"""Confirmações locais de coleta: transação, idempotência, escopo e mensagens obsoletas."""
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image
from test_completion_routes import env as env

from app.extensions import db
from app.models import Cliente, ColetaAgendada, Configuracao, EventoLog, MessageTemplate, Notification, Organization
from app.services.collection_notifications import queue_collection_event
from app.services.notifications import process_notification, resend_order_notification, retry_notification


def make_collection(order=None):
    customer = Cliente.query.filter_by(organization_id=1).first()
    item = ColetaAgendada(organization_id=1, cliente_id=customer.id, usuario_id=1,
        status='agendada', data_agendada=datetime(2026, 11, 20, 10), endereco='Endereço privado',
        observacoes='Observação privada', telefone_contato='47988887777')
    db.session.add(item)
    db.session.flush()
    return item


def test_collection_outbox_is_atomic_idempotent_encrypted_and_contains_only_needed_context(env):
    app, _, _ = env
    with app.app_context():
        collection = make_collection()
        db.session.commit()
        items = queue_collection_event(collection, 'coleta_agendada')
        db.session.flush()
        assert len(items) == 2
        ids = {n.id for n in items}
        again = queue_collection_event(collection, 'coleta_agendada')
        assert {n.id for n in again} == ids
        assert Notification.query.count() == 2
        for item in items:
            assert item.attempts == 0 and item.status == 'pending' and item.os_id is None
            assert item.payload['template_context']['coleta_id'] == str(collection.id)
            assert '20/11/2026 10:00' in item.payload['message']
            assert 'Endereço privado' not in str(item.payload)
            assert 'Observação privada' not in str(item.payload)
        db.session.rollback()
        assert Notification.query.count() == 0
        assert ColetaAgendada.query.count() == 1
        assert len(queue_collection_event(collection, 'coleta_agendada')) == 2
        db.session.commit()
        raw = db.session.execute(db.text('SELECT recipient, payload FROM notifications')).all()
        assert all('cliente@example.com' not in str(row) and 'Cliente Paginas' not in str(row) for row in raw)


def test_whatsapp_de_coleta_confere_telefone_proprio_antes_de_enviar(env, monkeypatch):
    app, _, _ = env
    sent = []
    monkeypatch.setattr("app.services.notifications.enviar_whatsapp",
                        lambda number, _message: sent.append(number) or {"sucesso": True})
    with app.app_context():
        for changed in (False, True):
            collection = make_collection()
            item = next(item for item in queue_collection_event(collection, "coleta_agendada") if item.channel == "whatsapp")
            db.session.commit()
            if changed:
                collection.telefone_contato = "47988880000"
                db.session.commit()
            assert process_notification(item.id).status == ("superseded" if changed else "sent")
        assert sent == ["47988887777"]


def test_fila_rejeita_aviso_que_nao_corresponde_ao_status_atual(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr("app.services.notifications.send_email", lambda *_: pytest.fail("Envio inesperado"))
    monkeypatch.setattr("app.services.notifications.enviar_whatsapp", lambda *_: pytest.fail("Envio inesperado"))
    with app.app_context():
        collection = make_collection()
        pending = queue_collection_event(collection, "coleta_agendada")
        assert len(pending) == 2
        db.session.commit()
        collection.status = "cancelada"
        db.session.commit()
        for item in pending:
            assert process_notification(item.id).status == "superseded"


def test_cancel_supersedes_waiting_messages_and_blocks_retry_without_changing_sent_or_processing(env, monkeypatch):
    app, _, _ = env
    monkeypatch.setattr('app.services.notifications.send_email', lambda *_: pytest.fail('Envio externo inesperado'))
    monkeypatch.setattr('app.services.notifications.enviar_whatsapp', lambda *_: pytest.fail('Envio externo inesperado'))
    with app.app_context():
        collection = make_collection()
        queue_collection_event(collection, 'coleta_agendada')
        db.session.commit()
        originals = Notification.query.order_by(Notification.id).all()
        originals[0].status, originals[1].status = 'retry', 'manual_required'
        db.session.commit()
        collection.status = 'cancelada'
        queue_collection_event(collection, 'coleta_cancelada')
        db.session.flush()
        assert all(n.status == 'superseded' for n in originals)
        db.session.rollback()
        assert ColetaAgendada.query.one().status == 'agendada'
        assert Notification.query.count() == 2
        collection.status = 'cancelada'
        queue_collection_event(collection, 'coleta_cancelada')
        db.session.commit()
        for item in originals:
            with pytest.raises(ValueError, match='substituída'):
                retry_notification(item.id, 1)
            with pytest.raises(ValueError, match='substituída'):
                resend_order_notification(item.id, 1, None)
            assert process_notification(item.id).status == 'superseded'
        assert len(queue_collection_event(collection, 'coleta_cancelada')) == 2
        assert Notification.query.count() == 4
        second = make_collection()
        earlier = queue_collection_event(second, 'coleta_agendada')
        db.session.flush()
        earlier[0].status, earlier[1].status = 'sent', 'processing'
        second.status = 'cancelada'
        queue_collection_event(second, 'coleta_cancelada')
        db.session.commit()
        assert [n.status for n in earlier] == ['sent', 'processing']


def test_templates_are_versioned_per_company_and_latest_inactive_disables_channel(env):
    app, _, _ = env
    with app.app_context():
        db.session.add(Organization(id=2, nome='Outra', slug='collection-template-other'))
        db.session.flush()
        collection = make_collection()
        db.session.add_all([
            MessageTemplate(organization_id=2, event_type='coleta_agendada', channel='whatsapp', version=99, body='SEGREDO OUTRA EMPRESA'),
            MessageTemplate(organization_id=1, event_type='coleta_agendada', channel='email', version=1, body='Antiga'),
            MessageTemplate(organization_id=1, event_type='coleta_agendada', channel='email', version=2, body='Desativada', active=False),
            MessageTemplate(organization_id=1, event_type='coleta_agendada', channel='whatsapp', version=1, body='Recebido {{cliente}} {{coleta_id}} {{empresa}} {{endereco}}', subject=None),
        ])
        items = queue_collection_event(collection, 'coleta_agendada')
        db.session.flush()
        assert len(items) == 1 and items[0].channel == 'whatsapp'
        assert 'Recebido Cliente Paginas' in items[0].payload['message']
        assert 'Endereço privado' not in items[0].payload['message']
        assert 'SEGREDO' not in items[0].payload['message']
        assert items[0].payload['subject'].startswith('Coleta #')


def test_collection_guards_missing_contacts_scope_company_and_linked_order(env):
    from app.models import OrdemServico

    app, _, order_id = env
    with app.app_context():
        collection = make_collection()
        with pytest.raises(ValueError, match='Evento'):
            queue_collection_event(collection, 'unknown')
        assert queue_collection_event(collection, 'coleta_cancelada') == []
        collection.status = 'concluida'
        assert queue_collection_event(collection, 'coleta_concluida') == []
        order = db.session.get(OrdemServico, order_id)
        collection.os = order
        assert len(queue_collection_event(collection, 'coleta_concluida')) == 2
        db.session.rollback()
        collection = make_collection()
        collection.cliente.ativo = False
        assert queue_collection_event(collection, 'coleta_agendada') == []
        collection.cliente.ativo = True
        organization = db.session.get(Organization, 1)
        organization.ativo = False
        assert queue_collection_event(collection, 'coleta_agendada') == []
        organization.ativo = True
        collection.cliente.organization_id = 2
        assert queue_collection_event(collection, 'coleta_agendada') == []
        collection.cliente.organization_id = 1
        missing = SimpleNamespace(organization_id=1, status="agendada", cliente=None)
        assert queue_collection_event(missing, "coleta_agendada") == []
        db.session.rollback()
        collection = make_collection()
        collection.telefone_contato = None
        collection.cliente.telefone = None
        collection.cliente.email = None
        assert queue_collection_event(collection, 'coleta_agendada') == []
        collection.telefone_contato = '123'
        collection.cliente.email = 'inválido'
        assert queue_collection_event(collection, 'coleta_agendada') == []
        collection.cliente.email = 'cliente@example.com'
        collection.data_agendada = None
        db.session.delete(Configuracao.query.one())
        items = queue_collection_event(collection, 'coleta_agendada')
        db.session.flush()
        assert len(items) == 1 and items[0].payload['template_context']['empresa'] == 'Teste'
        assert 'a combinar' in items[0].payload['message']
        db.session.rollback()
        for field, value in [('organization_id', 2), ('cliente_id', 999), ('deletado_em', datetime.now())]:
            collection = make_collection()
            order = db.session.get(OrdemServico, order_id)
            collection.status, collection.os = 'concluida', order
            setattr(order, field, value)
            assert queue_collection_event(collection, 'coleta_concluida') == []
            db.session.rollback()


def post(client, path, data):
    return client.post(path, data=data, headers={'X-CSRFToken': 'csrf-pages'})


def test_http_scheduling_cancellation_and_completion_enqueue_without_sending(env, monkeypatch):
    app, client, _ = env
    monkeypatch.setattr('app.services.notifications.send_email', lambda *_: pytest.fail('Envio externo inesperado'))
    monkeypatch.setattr('app.services.notifications.enviar_whatsapp', lambda *_: pytest.fail('Envio externo inesperado'))
    payload = {'nome': 'Cliente Paginas', 'telefone': '47999999999', 'data_agendada': '2026-11-20T10:00'}
    assert post(client, '/coleta/agendar', payload).status_code == 302
    with app.app_context():
        collection_id = ColetaAgendada.query.one().id
        assert Notification.query.filter_by(event_type='coleta_agendada').count() == 2
    for _ in range(2):
        assert post(client, f'/coletas/{collection_id}/cancelar', {}).status_code == 302
    with app.app_context():
        assert Notification.query.filter_by(event_type='coleta_cancelada').count() == 2
        assert Notification.query.filter_by(status='superseded').count() == 2
        assert EventoLog.query.filter_by(modulo='coleta', tipo='status').count() == 1
    assert post(client, '/coleta/agendar', payload).status_code == 302
    with app.app_context():
        collection_id = ColetaAgendada.query.order_by(ColetaAgendada.id.desc()).first().id
    image = BytesIO()
    Image.new('RGB', (80, 80), 'white').save(image, format='JPEG')
    image.seek(0)
    response = post(client, f'/coletas/{collection_id}/concluir', {'tipo_aparelho': 'Notebook', 'marca': 'Marca',
        'modelo': 'Modelo', 'defeito_alegado': 'Não liga', 'fotos': (image, 'photo.jpg')})
    assert response.status_code == 302
    assert post(client, f'/coletas/{collection_id}/concluir', {}).status_code == 302
    with app.app_context():
        completed = Notification.query.filter_by(event_type='coleta_concluida').all()
        assert len(completed) == 2
        assert all(n.os_id == db.session.get(ColetaAgendada, collection_id).os_id for n in completed)
        assert all('#0002' in n.payload['message'] for n in completed)
        assert Notification.query.filter_by(status='superseded').count() == 4


def test_http_outbox_failure_rolls_back_collection_customer_and_audit(env, monkeypatch):
    app, client, _ = env
    def fail(*_args):
        raise RuntimeError('Fila indisponível')
    monkeypatch.setattr('app.routes.pages.queue_collection_event', fail)
    with pytest.raises(RuntimeError, match='Fila'):
        post(client, '/coleta/agendar', {'nome': 'Não persistir', 'telefone': '47999999999'})
    with app.app_context():
        db.session.rollback()
        assert ColetaAgendada.query.count() == 0
        assert Cliente.query.filter_by(nome='Não persistir').count() == 0
        assert EventoLog.query.filter_by(modulo='coleta').count() == 0
        assert Notification.query.count() == 0


def test_platform_filter_hides_superseded_retry_and_company_routes_deny_foreign_collection(env):
    from zokyo_test_support import platform_client

    app, client, _ = env
    with app.app_context():
        collection = make_collection()
        original = queue_collection_event(collection, 'coleta_agendada')
        db.session.flush()
        source_id = original[0].id
        collection.status = 'cancelada'
        queue_collection_event(collection, 'coleta_cancelada')
        db.session.add(Organization(id=2, nome='Outra', slug='foreign-collection'))
        db.session.flush()
        customer = Cliente(organization_id=2, nome='Privado', telefone='47999999999')
        db.session.add(customer)
        db.session.flush()
        foreign = ColetaAgendada(organization_id=2, cliente_id=customer.id, usuario_id=1, status='agendada')
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
    assert post(client, f'/coletas/{foreign_id}/cancelar', {}).status_code == 404
    assert post(client, f'/coletas/{foreign_id}/concluir', {}).status_code == 404
    global_client = platform_client(app, 'collection-global-csrf')
    page = global_client.get('/platform/companies/1/settings/notifications?status=superseded')
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'Substituída' in html and 'Reenviar' not in html
    assert global_client.post(f'/platform/companies/1/settings/notifications/{source_id}/retry',
        data={'_csrf_token': 'collection-global-csrf'}).status_code == 302
    with app.app_context():
        assert db.session.get(Notification, source_id).status == 'superseded'
        assert db.session.get(ColetaAgendada, foreign_id).status == 'agendada'


def test_global_admin_can_disable_collection_channel_with_a_new_template_version(env):
    from zokyo_test_support import platform_client

    app, _, _ = env
    global_client = platform_client(app, 'collection-template-csrf')
    headers = {'X-CSRFToken': 'collection-template-csrf'}
    payload = {'organization_id': 1, 'event_type': 'coleta_agendada', 'channel': 'email',
        'body': 'Coleta {{coleta_id}}', 'active': False}
    assert global_client.post('/api/message-templates', json=payload, headers=headers).status_code == 201
    assert global_client.post('/api/message-templates', json=dict(payload, active='false'), headers=headers).status_code == 400
    listed = global_client.get('/api/message-templates?organization_id=1').json
    assert len(listed) == 1 and listed[0]['active'] is False
    with app.app_context():
        collection = make_collection()
        items = queue_collection_event(collection, 'coleta_agendada')
        assert [n.channel for n in items] == ['whatsapp']
        db.session.rollback()
    assert global_client.post('/api/message-templates', json=dict(payload, active=True), headers=headers).status_code == 201
    with app.app_context():
        collection = make_collection()
        assert len(queue_collection_event(collection, 'coleta_agendada')) == 2
        db.session.rollback()
        assert MessageTemplate.query.filter_by(active=True).count() == 1
        assert MessageTemplate.query.filter_by(active=False).count() == 1
