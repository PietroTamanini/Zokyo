"""Confirmações e concorrência de operadores em MariaDB exclusivamente descartável."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier

from mariadb_stock_location_acceptance import main as seed_previous_acceptance
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import Cliente, ColetaAgendada, EventoLog, Notification, OrdemServico, Usuario


def verify_channel_control(app):
    from zokyo_test_support import platform_client

    from app.services.collection_notifications import queue_collection_event

    global_client = platform_client(app, 'collection-channel-csrf')
    response = global_client.post('/api/message-templates', json={
        'organization_id': 9001, 'event_type': 'coleta_agendada', 'channel': 'email',
        'body': 'Coleta {{coleta_id}}', 'active': False,
    }, headers={'X-CSRFToken': 'collection-channel-csrf'})
    assert response.status_code == 201
    with app.app_context():
        customer = Cliente.query.filter_by(organization_id=9001).one()
        user = Usuario.query.filter_by(organization_id=9001).one()
        item = ColetaAgendada(organization_id=9001, cliente_id=customer.id,
            usuario_id=user.id, status='agendada')
        db.session.add(item)
        db.session.flush()
        assert [n.channel for n in queue_collection_event(item, 'coleta_agendada')] == ['whatsapp']
        db.session.rollback()
    print('Collection notification channel control MariaDB: global-admin version with active=false suppresses email while preserving WhatsApp passed.')


def main():
    seed_previous_acceptance()
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    app.instance_path = '/tmp/collections-acceptance'
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        customer = Cliente.query.filter_by(organization_id=9001).one()
        customer.email, customer.telefone = 'collection@example.test', '47999999999'
        user_id = Usuario.query.filter_by(organization_id=9001).one().id
        name = customer.nome
        db.session.commit()
    def client():
        browser = app.test_client()
        with browser.session_transaction() as state:
            state.update(usuario_id=user_id, nivel='admin', perfil='admin', _last_active=9999999999,
                _csrf_token='fictitious-collection-csrf')
        return browser
    browser = client()
    payload = {'nome': name, 'telefone': '47999999999', 'data_agendada': '2026-11-20T10:00',
        '_csrf_token': 'fictitious-collection-csrf'}
    assert browser.post('/coleta/agendar', data=payload).status_code == 302
    with app.app_context():
        first_id = ColetaAgendada.query.filter_by(organization_id=9001).one().id
    barrier = Barrier(2)
    def cancel():
        operator = client()
        barrier.wait(timeout=15)
        return operator.post(f'/coletas/{first_id}/cancelar', data={'_csrf_token': 'fictitious-collection-csrf'}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(cancel) for _ in range(2)]
        assert [f.result(timeout=30) for f in futures] == [302, 302]
    with app.app_context():
        assert Notification.query.filter_by(organization_id=9001, event_type='coleta_cancelada').count() == 2
        assert Notification.query.filter_by(organization_id=9001, status='superseded').count() == 2
        assert EventoLog.query.filter_by(organization_id=9001, operacao=f'Coleta #{first_id} cancelada').count() == 1
    assert browser.post('/coleta/agendar', data=payload).status_code == 302
    with app.app_context():
        second_id = ColetaAgendada.query.filter_by(organization_id=9001).order_by(ColetaAgendada.id.desc()).first().id
        before = OrdemServico.query.filter_by(organization_id=9001).count()
    barrier = Barrier(2)
    def complete():
        operator = client()
        image = BytesIO()
        Image.new('RGB', (80, 80), 'white').save(image, format='JPEG')
        image.seek(0)
        barrier.wait(timeout=15)
        return operator.post(f'/coletas/{second_id}/concluir', data={
            '_csrf_token': 'fictitious-collection-csrf', 'tipo_aparelho': 'Notebook',
            'marca': 'Fictícia', 'modelo': 'Teste', 'defeito_alegado': 'Defeito fictício',
            'fotos': (image, 'fictitious.jpg'),
        }).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(complete) for _ in range(2)]
        assert [f.result(timeout=30) for f in futures] == [302, 302]
    with app.app_context():
        collection = db.session.get(ColetaAgendada, second_id)
        assert collection.status == 'concluida' and collection.os_id
        assert OrdemServico.query.filter_by(organization_id=9001).count() == before + 1
        completed = Notification.query.filter_by(organization_id=9001, event_type='coleta_concluida').all()
        assert len(completed) == 2 and all(n.os_id == collection.os_id for n in completed)
        assert Notification.query.filter_by(organization_id=9001, status='superseded').count() == 4
    print('Collection notifications MariaDB: atomic event queue, real JPEG/OS creation, two concurrent cancellations/completions, one OS, one confirmation per channel and obsolete scheduling suppressed passed.')
    verify_channel_control(app)


if __name__ == '__main__':
    main()
