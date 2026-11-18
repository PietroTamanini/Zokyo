"""MariaDB integration and concurrency check for anonymous feedback aggregates."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from flask_migrate import check, upgrade
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    Configuracao,
    EventoLog,
    FeedbackAggregate,
    OrdemServico,
    Organization,
    PortalToken,
    Usuario,
)
from app.services.customer_feedback import satisfaction_summary
from app.services.portal import criar_link_portal


def _browser(app):
    client = app.test_client()
    with client.session_transaction() as state:
        state['_csrf_token'] = 'fictitious-feedback-csrf'
    return client


def main():
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        upgrade()
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == '20261116_0063'
        check()
        organizations = [Organization(id=9001, nome='Fictícia A', slug='feedback-a'),
            Organization(id=9002, nome='Fictícia B', slug='feedback-b')]
        db.session.add_all(organizations)
        db.session.flush()
        user = Usuario(organization_id=9001, nome='Atendente fictício', email='feedback@example.test', nivel='admin')
        user.set_senha('SenhaFicticia!123')
        customer = Cliente(organization_id=9001, nome='Cliente fictício')
        db.session.add_all([user, customer, Configuracao(organization_id=9001, nome_empresa='Assistência fictícia')])
        db.session.flush()
        user_id = user.id
        orders = [OrdemServico(organization_id=9001, cliente_id=customer.id, usuario_id=user.id,
            numero=index, status='entregue', tipo_aparelho='Notebook') for index in (1, 2)]
        db.session.add_all(orders)
        db.session.flush()
        raw_tokens = [criar_link_portal(order, user, 'feedback') for order in orders]
        db.session.commit()

    barrier = Barrier(2)
    def submit():
        client = _browser(app)
        barrier.wait(timeout=15)
        return client.post(f'/portal/os/{raw_tokens[0]}', data={
            'servico': '5', 'comunicacao': '4', 'recomendaria': 'sim',
            '_csrf_token': 'fictitious-feedback-csrf',
        }).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = [future.result(timeout=30) for future in (pool.submit(submit), pool.submit(submit))]
    assert sorted(statuses) == [302, 409], statuses

    client = _browser(app)
    second = client.post(f'/portal/os/{raw_tokens[1]}', data={
        'servico': '3', 'comunicacao': '5', 'recomendaria': 'nao',
        '_csrf_token': 'fictitious-feedback-csrf',
    })
    assert second.status_code == 302
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', perfil='admin', usuario_nome='Atendente fictício',
            _last_active=9999999999, organization_id=9001)
    report = client.get('/relatorios')
    assert report.status_code == 200
    assert 'Respostas recebidas nos últimos 12 meses; médias ocultas' in report.get_data(as_text=True)
    with app.app_context():
        aggregate = FeedbackAggregate.query.filter_by(organization_id=9001).one()
        assert (aggregate.response_count, aggregate.service_score_sum) == (2, 8)
        assert (aggregate.communication_score_sum, aggregate.recommend_count) == (9, 1)
        assert FeedbackAggregate.query.filter_by(organization_id=9002).count() == 0
        summary = satisfaction_summary(9001)
        assert summary['responses'] is None and summary['suppressed'] is True
        assert PortalToken.query.filter_by(purpose='feedback', usado_em=None).count() == 0
        columns = set(FeedbackAggregate.__table__.columns.keys())
        assert not {'os_id', 'cliente_id', 'comment', 'service_score'}.intersection(columns)
        events = EventoLog.query.execution_options(include_all_tenants=True).filter_by(modulo='feedback').all()
        assert all(event.operacao == 'Avaliação de satisfação recebida' and not event.descricao for event in events)
    print('Feedback MariaDB: migration 0063, metadata comparison, anonymous tenant aggregates, atomic upsert and concurrent one-time response passed.')


if __name__ == '__main__':
    main()
