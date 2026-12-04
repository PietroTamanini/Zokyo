import io
import zipfile

import pytest
from werkzeug.datastructures import FileStorage
from zokyo_test_support import platform_client

from app import create_app
from app.extensions import db
from app.models import Configuracao, EventoLog, MessageTemplate, Organization, Peca, Plan, TenantSite, Usuario
from app.services.tenant_site_bundle import SiteBundleError, publish_bundle


@pytest.fixture
def setup(tmp_path):
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False, SITES_UPLOAD_FOLDER=str(tmp_path / 'sites'))
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome='Um', slug='um', subdomain='um'),
                            Organization(id=2, nome='Dois', slug='dois', subdomain='dois')])
        first = Usuario(organization_id=1, nome='Primeiro', email='um@example.test', nivel='admin', ativo=True)
        other = Usuario(organization_id=2, nome='Segundo', email='dois@example.test', nivel='admin', ativo=True)
        first.set_senha('Senha!123')
        other.set_senha('Senha!123')
        db.session.add_all([first, other, Configuracao(organization_id=1, nome_empresa='Um')])
        db.session.commit()
        ids = (first.id, other.id, first.security_version)
    yield app, platform_client(app, 'sweep-csrf'), ids
    with app.app_context():
        db.session.remove()
        db.drop_all()


def post(client, path, data):
    return client.post(path, data=data, headers={'X-CSRFToken': 'sweep-csrf'})


def test_plan_edit_delete_and_global_audit_scope(setup):
    app, client, _ = setup
    assert post(client, '/platform/plans', {'code': 'edit-me', 'nome': 'Plano', 'preco_mensal': '10'}).status_code == 302
    with app.app_context():
        plan_id = Plan.query.one().id
        assert EventoLog.query.filter_by(tipo='criacao', modulo='platform').one().organization_id is None
    assert post(client, f'/platform/plans/{plan_id}', {'code': 'edit-me', 'nome': 'Atualizado',
                'preco_mensal': '20', 'ciclo': 'YEARLY', 'ativo': 'on'}).status_code == 302
    with app.app_context():
        plan = db.session.get(Plan, plan_id)
        assert plan.nome == 'Atualizado' and float(plan.preco_mensal) == 20 and plan.ciclo == 'YEARLY'
    assert post(client, f'/platform/plans/{plan_id}/delete', {}).status_code == 302
    with app.app_context():
        assert db.session.get(Plan, plan_id) is None


@pytest.mark.parametrize('field,value', [('preco_mensal', 'nan'), ('preco_mensal', 'inf'),
                                      ('preco_mensal', '1e300'),
                                      ('preco_mensal', 'abc'), ('hospedagem_percentual', 'nan'),
                                      ('hospedagem_percentual', 'abc')])
def test_plan_invalid_numbers_do_not_create_or_change_data(setup, field, value):
    app, client, _ = setup
    assert post(client, '/platform/plans', {'code': 'bad', 'nome': 'Inválido', field: value}).status_code == 400
    with app.app_context():
        assert Plan.query.count() == 0


def test_permissions_editor_is_scoped_to_selected_company(setup):
    app, client, (first_id, other_id, _) = setup
    path = '/platform/companies/1/settings/permissions'
    response = client.get(path)
    assert response.status_code == 200
    assert b'um@example.test' in response.data and b'dois@example.test' not in response.data
    assert post(client, f'{path}/{other_id}', {'permissoes_extra': 'logs.view'}).status_code == 404
    assert post(client, f'{path}/{first_id}', {'permissoes_extra': 'logs.view'}).status_code == 302
    with app.app_context():
        assert db.session.get(Usuario, first_id).permissoes_extra == ['logs.view']
        assert not db.session.get(Usuario, other_id).permissoes_extra
        assert EventoLog.query.filter_by(modulo='permissoes').one().organization_id == 1


def test_template_versions_cannot_deactivate_other_company(setup):
    app, client, _ = setup
    for org_id in (1, 2, 1):
        response = client.post('/api/message-templates', json={'organization_id': org_id,
            'event_type': 'os_status_pronto', 'channel': 'whatsapp', 'body': 'Teste'},
            headers={'X-CSRFToken': 'sweep-csrf'})
        assert response.status_code == 201
    assert client.get('/api/message-templates').status_code == 400
    listing = client.get('/api/message-templates?organization_id=1').json
    assert len(listing) == 2 and sum(item['active'] for item in listing) == 1
    with app.app_context():
        other = MessageTemplate.query.filter_by(organization_id=2).one()
        assert other.version == 1 and other.active


def test_global_admin_can_enroll_required_2fa_and_cannot_revoke_foreign_session(setup):
    from datetime import datetime, timedelta, timezone

    import pyotp

    from app.models import UserSession
    from app.services.two_factor import decrypt_secret
    app, client, (_, other_id, _) = setup
    app.config['REQUIRE_ADMIN_2FA'] = True
    response = client.get('/platform')
    assert response.status_code == 302 and response.location.endswith('/seguranca/2fa')
    assert client.get('/seguranca/2fa').status_code == 200
    with client.session_transaction() as state:
        admin_id = state['usuario_id']
    with app.app_context():
        admin = db.session.get(Usuario, admin_id)
        secret = decrypt_secret(admin.totp_secret_encrypted)
        other = db.session.get(Usuario, other_id)
        record = UserSession(organization_id=2, user_id=other.id, token_hash='b' * 64,
                             security_version=other.security_version,
                             expires_at=datetime.now(timezone.utc) + timedelta(days=1))
        db.session.add(record)
        db.session.commit()
        record_id = record.id
    assert post(client, '/seguranca/2fa', {'codigo': pyotp.TOTP(secret).now()}).status_code == 200
    assert client.get('/platform').status_code == 200
    assert client.get('/seguranca/sessoes').status_code == 200
    assert post(client, f'/seguranca/sessoes/{record_id}/revogar', {}).status_code == 404
    with app.app_context():
        assert db.session.get(UserSession, record_id).revoked_at is None
        assert db.session.get(Usuario, admin_id).totp_enabled


@pytest.mark.parametrize('payload', [[], ['bad'], 7, 'bad', {'_csrf_token': 123}])
def test_malformed_json_and_csrf_return_400_instead_of_500(setup, payload):
    _, client, _ = setup
    assert client.post('/api/whatsapp/conexao', json=payload).status_code == 400


@pytest.mark.parametrize('value', ['nan', 'inf', '-inf'])
def test_non_finite_stock_values_are_rejected(setup, value):
    app, _, (user_id, _, version) = setup
    client = app.test_client()
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', security_version=version,
                     _last_active=9999999999, _csrf_token='sweep-csrf')
    response = client.post('/api/pecas', json={'nome': 'Inválida', 'custo': value, 'margem': 10},
                           headers={'X-CSRFToken': 'sweep-csrf'})
    assert response.status_code == 400
    with app.app_context():
        assert Peca.query.count() == 0


@pytest.mark.parametrize('files', [
    [('/index.html', 'bad')], [('index.html', 'good'), ('../secret', 'bad')],
    [('dist/index.html', 'good'), ('README.txt', 'mixed-root')],
    [('index.html', 'one'), ('index.html', 'two')],
    [('index.html', 'good'), ('x' * 300 + '.css', 'bad')],
    [('index.html', 'good'), ('backup.sqlite3', 'private')],
    [('index.html', 'good'), ('assets/id_ed25519', 'private')],
])
def test_unsafe_or_ambiguous_zip_is_rejected_and_cleaned(setup, files):
    app, _, _ = setup
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name, body in files:
            archive.writestr(name, body)
    stream.seek(0)
    with app.app_context():
        site = TenantSite(organization_id=1, site_enabled=True)
        db.session.add(site)
        with pytest.raises(SiteBundleError):
            publish_bundle(site, FileStorage(stream=stream, filename='test.zip'))
        from pathlib import Path
        assert not list((Path(app.config['SITES_UPLOAD_FOLDER']) / '1').iterdir())


def test_corrupt_zip_cleanup_and_uppercase_entrypoint(setup):
    app, client, _ = setup
    with app.app_context():
        site = TenantSite(organization_id=1, site_enabled=True)
        db.session.add(site)
        with pytest.raises(SiteBundleError):
            publish_bundle(site, FileStorage(stream=io.BytesIO(b'not zip'), filename='bad.zip'))
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('dist/INDEX.HTML', '<h1>Uppercase entrypoint</h1>')
            archive.writestr('dist/style.css', 'body{color:red}')
        stream.seek(0)
        publish_bundle(site, FileStorage(stream=stream, filename='valid.zip'))
        db.session.commit()
    response = app.test_client().get('/', headers={'Host': 'um.tamanini.dev.br'})
    assert response.status_code == 200 and b'Uppercase entrypoint' in response.data
