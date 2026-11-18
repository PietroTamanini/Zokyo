"""Aceitação manual da área web do cliente; exclusivamente em MariaDB descartável."""
from datetime import datetime, timedelta

from mariadb_internal_acceptance import main as seed_disposable_database

from app import create_app
from app.extensions import db
from app.models import Cliente, OrdemServico, PortalToken, Transacao, Usuario
from app.services.portal import criar_link_portal


def main():
    seed_disposable_database()
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        customer = Cliente.query.filter_by(organization_id=9001).one()
        other = Cliente.query.filter_by(organization_id=9002).one()
        order = OrdemServico.query.filter_by(organization_id=9001).order_by(OrdemServico.id).first()
        issuer = Usuario.query.filter_by(organization_id=9001).one()
        raw = criar_link_portal(order, issuer, 'client')
        legacy = [criar_link_portal(order, issuer, purpose) for purpose in ('tracking', 'budget')]
        foreign_user = Usuario(organization_id=9002, nome='Fictício B', email='web-b@example.test', nivel='admin')
        foreign_user.set_senha('Ficticia!123')
        db.session.add(foreign_user)
        db.session.flush()
        foreign = OrdemServico(organization_id=9002, cliente_id=other.id, usuario_id=foreign_user.id,
            numero=1, tipo_aparelho='NAO MOSTRAR OUTRA EMPRESA')
        db.session.add(foreign)
        db.session.flush()
        db.session.add_all([
            Transacao(organization_id=9001, os_id=order.id, tipo='receita', status='pendente', valor=27,
                data_vencimento=datetime.now() - timedelta(days=1)),
            Transacao(organization_id=9001, os_id=order.id, tipo='despesa', status='pendente', valor=100,
                descricao='NAO MOSTRAR DESPESA INTERNA'),
        ])
        db.session.commit()
        customer_id, order_id, foreign_id = customer.id, order.id, foreign.id
        token_id = PortalToken.query.filter_by(purpose='client').one().id
    browser = app.test_client()
    response = browser.get(f'/cliente/acesso/{raw}')
    assert response.status_code == 200
    assert response.headers['Referrer-Policy'] == 'no-referrer'
    with browser.session_transaction() as state:
        csrf = state['_csrf_token']
        assert raw not in str(dict(state))
    response = browser.post('/cliente/entrar', data={'chave': raw, '_csrf_token': csrf})
    assert response.status_code == 302 and response.location.endswith('/cliente')
    for path in ['/cliente', '/cliente/cobrancas', f'/cliente/os/{order_id}', f'/cliente/os/{order_id}/comprovante', '/cliente/solicitar']:
        response = browser.get(path)
        assert response.status_code == 200, (path, response.status_code)
        assert response.headers['Cache-Control'] == 'no-store, private'
        assert raw.encode() not in response.data
        assert b'NAO MOSTRAR' not in response.data
    for old_key in legacy:
        response = browser.get('/api/v1/client/os', headers={'Authorization': f'Bearer {old_key}'})
        assert response.status_code == 401 and response.headers['Cache-Control'] == 'no-store, private'
    response = browser.get('/api/v1/client/os', headers={'Authorization': f'Bearer {raw}'})
    assert response.status_code == 200
    assert browser.get(f'/cliente/os/{foreign_id}').status_code == 404
    assert browser.get(f'/cliente/os/{foreign_id}/comprovante').status_code == 404
    with browser.session_transaction() as state:
        csrf = state['_csrf_token']
        assert state['client_portal']['customer_id'] == customer_id
        assert 'usuario_id' not in state
    response = browser.post('/cliente/solicitar', data={'descricao': 'Portal fictício', 'cliente_id': 999999,
        'organization_id': 9002, '_csrf_token': csrf})
    assert response.status_code == 302
    with app.app_context():
        new = OrdemServico.query.filter_by(tipo_aparelho='Portal fictício').one()
        assert new.organization_id == 9001 and new.cliente_id == customer_id and new.numero is not None
        token = db.session.get(PortalToken, token_id)
        token.revogado_em = datetime.now()
        db.session.commit()
    assert browser.get(f'/cliente/os/{order_id}').status_code == 302
    assert 'Fictício A' not in browser.get('/cliente').get_data(as_text=True)
    print('Client portal MariaDB: explicit access, private session, explicit API purpose, history/payments/PDF, tenant denial, request numbering and revocation passed.')


if __name__ == '__main__':
    main()
