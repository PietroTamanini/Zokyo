"""Endereços físicos em MariaDB exclusivamente descartável, com fluxos anteriores."""
from mariadb_report_metrics_acceptance import main as seed_previous_acceptance

from app import create_app
from app.extensions import db
from app.models import Peca, Usuario


def main():
    seed_previous_acceptance()
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        user_id = Usuario.query.filter_by(organization_id=9001).one().id
        foreign = Peca(organization_id=9002, nome='Outra empresa', corredor='A', prateleira='P1', posicao='2')
        db.session.add(foreign)
        db.session.commit()
        foreign_id = foreign.id
    browser = app.test_client()
    with browser.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', perfil='admin', _last_active=9999999999,
            _csrf_token='fictitious-stock-csrf')
    created = browser.post('/api/v1/produtos', json={'nome': 'Endereço fictício', 'corredor': ' a ',
        'prateleira': 'p1', 'posicao': '2', 'localizacao': 'Livre preservada'}, headers={'X-CSRFToken': 'fictitious-stock-csrf'})
    assert created.status_code == 201
    part_id = created.json['id']
    assert created.json['corredor'] == 'A' and created.json['prateleira'] == 'P1'
    filtered = browser.get('/api/pecas?corredor=a&prateleira=p1&posicao=2')
    assert [row['id'] for row in filtered.json] == [part_id]
    assert browser.get(f'/api/pecas/{foreign_id}').status_code == 404
    assert browser.get('/estoque?corredor=a&prateleira=p1&posicao=2').status_code == 200
    assert browser.get(f'/produtos/editar/{part_id}').status_code == 200
    assert 'Livre preservada' in browser.get(f'/produtos/visualizar/{part_id}').get_data(as_text=True)
    assert ';A;P1;2' in browser.get('/relatorios/produtos').get_data(as_text=True)
    updated = browser.put(f'/api/pecas/{part_id}', json={'posicao': None}, headers={'X-CSRFToken': 'fictitious-stock-csrf'})
    assert updated.status_code == 200 and updated.json['posicao'] is None
    assert updated.json['corredor'] == 'A' and updated.json['localizacao'] == 'Livre preservada'
    print('Stock address MariaDB: normalization, optional fields, partial update/clear, legacy text, filters, tenant denial, forms and CSV passed.')


if __name__ == '__main__':
    main()
