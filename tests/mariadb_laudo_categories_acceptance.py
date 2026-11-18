"""Aceitação HTTP de modelos/fotos em MariaDB isolado, sem tocar ambiente em uso."""
from io import BytesIO

from mariadb_client_portal_acceptance import main as seed_previous_acceptance
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import LaudoTecnico, LaudoTemplate, OrdemServico, Usuario


def main():
    seed_previous_acceptance()
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        user = Usuario.query.filter_by(organization_id=9001).one()
        other_user = Usuario.query.filter_by(organization_id=9002).one()
        order = OrdemServico.query.filter_by(organization_id=9001).order_by(OrdemServico.id).first()
        profiles = []
        for name, org, actor, version, equipment, service in [
            ('Genérico', 9001, user.id, 99, None, None),
            ('Notebook limpeza', 9001, user.id, 1, 'notebook', 'limpeza'),
            ('Outra empresa', 9002, other_user.id, 999, 'notebook', 'limpeza'),
            ('TV', 9001, user.id, 1, 'tv', None),
        ]:
            item = LaudoTemplate(organization_id=org, criado_por_id=actor, nome=name, tipo_laudo='diagnostico',
                versao=version, titulo='Laudo fictício', categoria_equipamento=equipment,
                categoria_servico=service, fotos_obrigatorias=['etiqueta'])
            db.session.add(item)
            profiles.append(item)
        db.session.commit()
        user_id, order_id, specific_id, wrong_id = user.id, order.id, profiles[1].id, profiles[3].id
    browser = app.test_client()
    with browser.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', perfil='admin', usuario_nome='Fictício',
            _last_active=9999999999, _csrf_token='fictitious-report-csrf')
    fields = {'_csrf_token': 'fictitious-report-csrf', 'os_id': order_id, 'tipo': 'diagnostico',
        'categoria_servico': ' LIMPEZA ', 'defeito_relatado': 'Relato fictício', 'inspecao_visual': 'Inspeção fictícia',
        'testes_realizados': 'Teste fictício', 'diagnostico_tecnico': 'Diagnóstico fictício',
        'conclusao_tecnica': 'Conclusão fictícia', 'estado_final': 'Testado'}
    assert browser.get('/laudos/templates').status_code == 200
    assert browser.get(f'/laudos/novo?os_id={order_id}').status_code == 200
    result = browser.post('/laudos/novo', data=fields)
    assert result.status_code == 302
    with app.app_context():
        report = LaudoTecnico.query.filter_by(organization_id=9001).one()
        assert report.template_id == specific_id and report.categoria_servico == 'limpeza'
        report_id = report.id
    assert browser.get(f'/laudos/{report_id}/editar').status_code == 200
    browser.post(f'/laudos/{report_id}/finalizar', data={'_csrf_token': 'fictitious-report-csrf'})
    with app.app_context():
        assert db.session.get(LaudoTecnico, report_id).status == 'draft'
    image = BytesIO()
    Image.new('RGB', (80, 80), 'white').save(image, format='JPEG')
    image.seek(0)
    result = browser.post(f'/laudos/{report_id}/fotos', data={'_csrf_token': 'fictitious-report-csrf',
        'tipo': 'etiqueta', 'foto': (image, 'fictitious.jpg')}, content_type='multipart/form-data')
    assert result.status_code == 302
    assert browser.post(f'/laudos/{report_id}/finalizar', data={'_csrf_token': 'fictitious-report-csrf'}).status_code == 302
    with app.app_context():
        report = db.session.get(LaudoTecnico, report_id)
        assert report.status == 'finalized'
        assert report.template_snapshot['categoria_equipamento'] == 'notebook'
        assert report.template_snapshot['categoria_servico_selecionada'] == 'limpeza'
        assert report.template_snapshot['fotos_obrigatorias'] == ['etiqueta']
    pdf = browser.get(f'/laudos/{report_id}/pdf')
    assert pdf.status_code == 200 and pdf.data.startswith(b'%PDF')
    bad = dict(fields, template_id=wrong_id)
    assert browser.post('/laudos/novo', data=bad).status_code == 302
    with app.app_context():
        assert LaudoTecnico.query.filter_by(organization_id=9001).count() == 1
    print('Laudo categories MariaDB: automatic specificity, tenant scope, incompatible-template denial, photo gate, JPEG upload, frozen classification and real PDF passed.')


if __name__ == '__main__':
    main()
