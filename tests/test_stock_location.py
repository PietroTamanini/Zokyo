"""Endereço principal de estoque, compatibilidade e isolamento entre empresas."""
import importlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from test_completion_routes import env as env

from app.extensions import db
from app.models import EventoLog, Organization, Peca
from app.services.stock_location import filter_location, location_values


def api(client, method, path, payload):
    return client.open(path, method=method, json=payload, headers={'X-CSRFToken': 'csrf-pages'})


def test_address_validation_normalization_partial_clear_and_display():
    assert location_values({}) == {}
    assert location_values({'corredor': ' a  1 ', 'prateleira': 'ß', 'posicao': None}) == {
        'corredor': 'A 1', 'prateleira': 'SS', 'posicao': None}
    assert location_values({'corredor': ''}) == {'corredor': None}
    assert location_values({'posicao': 'a' * 50}) == {'posicao': 'A' * 50}
    for invalid in [42, [], {}, True]:
        with pytest.raises(ValueError, match='textos'):
            location_values({'posicao': invalid})
    for invalid in ['a' * 51, 'ß' * 26]:
        with pytest.raises(ValueError, match='50'):
            location_values({'corredor': invalid})
    part = Peca(nome='Peça', localizacao='Legada')
    assert part.localizacao_formatada == 'Legada'
    part.corredor, part.posicao = 'A', '2'
    assert part.localizacao_formatada == 'Corredor A · Posição 2'
    part.localizacao, part.corredor, part.posicao = None, None, None
    assert part.localizacao_formatada == ''


def test_api_address_crud_filters_and_audit_are_tenant_scoped(env):
    app, client, _ = env
    created = api(client, 'POST', '/api/v1/produtos', {'nome': 'Peça endereçada',
        'corredor': ' b ', 'prateleira': 'p1', 'posicao': '02', 'localizacao': 'Antiga'})
    assert created.status_code == 201
    part = created.json
    assert part['corredor'] == 'B' and part['prateleira'] == 'P1' and part['posicao'] == '02'
    assert part['localizacao'] == 'Antiga'
    part_id = part['id']
    with app.app_context():
        db.session.add(Organization(id=2, nome='Outra', slug='stock-location-other'))
        db.session.flush()
        foreign = Peca(organization_id=2, nome='Segredo', corredor='B', prateleira='P1', posicao='02')
        inactive = Peca(organization_id=1, nome='Inativa', corredor='B', ativo=False)
        db.session.add_all([foreign, inactive])
        db.session.commit()
        foreign_id = foreign.id
        assert filter_location(Peca.query, {'corredor': ''}).count() >= 1
    for path in ['/api/pecas', '/api/v1/pecas', '/api/v1/produtos']:
        result = client.get(path + '?corredor=b&prateleira=p1&posicao=02')
        assert result.status_code == 200 and [p['id'] for p in result.json] == [part_id]
    assert client.get('/api/pecas?corredor=B%25').json == []
    assert client.get('/api/pecas?corredor=' + 'X' * 51).status_code == 400
    assert api(client, 'PUT', f'/api/pecas/{foreign_id}', {'corredor': 'X'}).status_code == 404
    assert client.get(f'/api/pecas/{foreign_id}').status_code == 404
    assert api(client, 'PUT', f'/api/pecas/{part_id}', {'posicao': '', 'localizacao': 'Atual'}).status_code == 200
    result = client.get(f'/api/pecas/{part_id}').json
    assert result['corredor'] == 'B' and result['prateleira'] == 'P1' and result['posicao'] is None
    assert result['localizacao'] == 'Atual'
    assert api(client, 'PUT', f'/api/pecas/{part_id}', {'prateleira': None}).status_code == 200
    assert api(client, 'PUT', f'/api/pecas/{part_id}', {'corredor': ['invalid'], 'nome': 'Não gravar'}).status_code == 400
    assert api(client, 'POST', '/api/pecas', {'nome': 'Não criar', 'posicao': 22}).status_code == 400
    with app.app_context():
        assert db.session.get(Peca, part_id).nome == 'Peça endereçada'
        assert Peca.query.filter_by(nome='Não criar').count() == 0
        assert EventoLog.query.filter_by(modulo='estoque', tipo='edicao').count() == 2


def test_web_forms_filters_pagination_csv_and_invalid_input_preserve_data(env):
    app, client, _ = env
    created = client.post('/estoque/nova', data={'nome': 'Estoque B', 'corredor': 'b', 'prateleira': 'p1',
        'posicao': '3', 'localizacao': 'Livre', '_csrf_token': 'csrf-pages'})
    assert created.status_code == 302
    with app.app_context():
        part = Peca.query.filter_by(nome='Estoque B').one()
        part_id = part.id
        assert part.localizacao == 'Livre' and part.corredor == 'B'
        for number in range(32):
            db.session.add(Peca(organization_id=1, nome=f'Peça paginada {number:02d}', corredor='B', prateleira='P1', posicao='3'))
        db.session.commit()
    page = client.get('/estoque?corredor=b&prateleira=p1&posicao=3').get_data(as_text=True)
    assert 'Corredor B · Prateleira P1 · Posição 3' in page
    assert 'corredor=B' in page and 'prateleira=P1' in page and 'posicao=3' in page
    second = client.get('/estoque?page=2&corredor=B&prateleira=P1&posicao=3').get_data(as_text=True)
    assert 'Anterior' in second and 'corredor=B' in second
    assert 'const PECAS_DATA = []' in client.get('/estoque?corredor=X').get_data(as_text=True)
    detail = client.get(f'/produtos/visualizar/{part_id}').get_data(as_text=True)
    assert 'Corredor B' in detail and 'Localização livre: Livre' in detail
    for path in ['/produtos/adicionar', f'/produtos/editar/{part_id}']:
        html = client.get(path).get_data(as_text=True)
        assert 'name="corredor"' in html and 'name="prateleira"' in html and 'name="posicao"' in html
    report = client.get('/relatorios/produtos').get_data(as_text=True)
    assert 'Corredor;Prateleira;Posição' in report and ';B;P1;3' in report
    assert client.get('/estoque?corredor=' + 'x' * 51).status_code == 302
    assert client.post('/estoque/nova', data={'nome': 'Não criar', 'posicao': 'x' * 51, '_csrf_token': 'csrf-pages'}).status_code == 302
    assert client.post(f'/produtos/editar/{part_id}', data={'nome': 'Não gravar', 'corredor': 'x' * 51, '_csrf_token': 'csrf-pages'}).status_code == 302
    assert client.post(f'/produtos/editar/{part_id}', data={'nome': 'Estoque B', 'prateleira': 'P2', '_csrf_token': 'csrf-pages'}).status_code == 302
    with app.app_context():
        part = db.session.get(Peca, part_id)
        assert (part.corredor, part.prateleira, part.posicao) == ('B', 'P2', '3')
        assert part.localizacao == 'Livre'
        assert Peca.query.filter_by(nome='Não criar').count() == 0


def test_location_migration_preserves_legacy_and_refuses_lossy_downgrade():
    migration = importlib.import_module('migrations.versions.20261114_0062_stock_location')
    engine = sa.create_engine('sqlite:///:memory:')
    with engine.begin() as connection:
        connection.execute(sa.text('CREATE TABLE pecas (id INTEGER PRIMARY KEY, organization_id INTEGER, localizacao VARCHAR(100))'))
        connection.execute(sa.text("INSERT INTO pecas VALUES (1, 1, 'Livre original')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            row = connection.execute(sa.text('SELECT localizacao, corredor, prateleira, posicao FROM pecas')).one()
            assert tuple(row) == ('Livre original', None, None, None)
            for field in ('corredor', 'prateleira', 'posicao'):
                connection.execute(sa.text(f"UPDATE pecas SET {field} = 'A'"))
                with pytest.raises(RuntimeError, match='Downgrade'):
                    migration.downgrade()
                connection.execute(sa.text(f'UPDATE pecas SET {field} = NULL'))
            migration.downgrade()
            assert [c['name'] for c in sa.inspect(connection).get_columns('pecas')] == ['id', 'organization_id', 'localizacao']
            assert connection.execute(sa.text('SELECT localizacao FROM pecas')).scalar_one() == 'Livre original'
    engine.dispose()
