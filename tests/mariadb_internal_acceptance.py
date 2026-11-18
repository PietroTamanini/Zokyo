"""Aceitação manual em MariaDB descartável; não usar com banco operacional."""
from datetime import date, datetime, timedelta, timezone

from flask_migrate import check, upgrade
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import Cliente, Configuracao, InventoryLot, OrdemServico, Organization, Peca, Usuario
from app.services.equipment import complete_maintenance, link_order, maintenance_due, save_equipment
from app.services.executive_dashboard import stock_expiry


def main():
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        upgrade()
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == '20261114_0062'
        check()
        print('Migration 0062 and metadata comparison passed on clean MariaDB.')
        db.session.add_all([Organization(id=9001, nome='Fictícia A', slug='internal-a'), Organization(id=9002, nome='Fictícia B', slug='internal-b')])
        db.session.flush()
        user = Usuario(organization_id=9001, nome='Fictício', email='internal@example.test', nivel='admin', onboarding_completed=True)
        user.set_senha('Ficticia!123')
        customers = [Cliente(organization_id=9001, nome='Fictício A'), Cliente(organization_id=9002, nome='Fictício B')]
        db.session.add_all([user, *customers, Configuracao(organization_id=9001, nome_empresa='Teste isolado')])
        db.session.flush()
        device = save_equipment(9001, dict(cliente_id=customers[0].id, tipo_aparelho='Notebook', marca='Original',
            proxima_manutencao=date.today().isoformat(), intervalo_manutencao_dias='30'))
        foreign = save_equipment(9002, dict(cliente_id=customers[1].id, tipo_aparelho='Outra', proxima_manutencao=date.today().isoformat()))
        order = OrdemServico(organization_id=9001, cliente_id=customers[0].id, usuario_id=user.id, numero=1,
            tipo_aparelho='Notebook', marca='Entrada original')
        db.session.add(order)
        db.session.flush()
        link_order(device, order.id)
        link_order(device, order.id)
        assert order.equipamento_id == device.id
        assert maintenance_due(9001).count() == maintenance_due(9002).count() == 1
        complete_maintenance(device)
        assert device.proxima_manutencao == date.today() + timedelta(days=30)
        assert device.ultima_manutencao == date.today()
        assert maintenance_due(9001).count() == 0
        assert maintenance_due(9002).count() == 1
        try:
            complete_maintenance(device)
        except ValueError:
            pass
        else:
            raise AssertionError('Repeated completion accepted')
        save_equipment(9001, dict(tipo_aparelho='Notebook', marca='Cadastro atualizado'), device)
        assert order.marca == 'Entrada original'
        part = Peca(organization_id=9001, nome='Fictícia', quantidade=2, estoque_minimo=5)
        db.session.add(part)
        db.session.flush()
        db.session.add(InventoryLot(organization_id=9001, part_id=part.id, code='TEST', quantity=1,
            initial_quantity=1, unit_cost=1, expires_at=datetime.now(timezone.utc) - timedelta(days=1)))
        db.session.commit()
        assert stock_expiry(9001, datetime.now(timezone.utc))['expired'] == 1
        user_id, device_id, foreign_id, order_id = user.id, device.id, foreign.id, order.id
        customer_id = customers[0].id
        print('Real FK checks, tenant isolation, explicit links, entry snapshots, maintenance recurrence/idempotence and expiry passed.')
    client = app.test_client()
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', perfil='admin', usuario_nome='Fictício', _last_active=9999999999, _csrf_token='fictitious-csrf')
    for path in ['/app', '/equipamentos', f'/equipamentos/{device_id}', f'/equipamentos/{device_id}/editar', f'/equipamentos/{device_id}/nova-os', f'/os/{order_id}', '/produtividade', '/relatorios', '/relatorios/gerencial.xlsx', '/relatorios/gerencial.pdf']:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code)
    assert client.get(f'/equipamentos/{foreign_id}').status_code == 404
    response = client.post('/api/os', json={'cliente_id': customer_id, 'tipo_aparelho': 'Notebook', 'equipamento_id': device_id}, headers={'X-CSRFToken': 'fictitious-csrf'})
    assert response.status_code == 201, response.status_code
    assert response.json['equipamento_id'] == device_id
    print('MariaDB-backed dashboard, equipment pages, OS form/detail/API, productivity, report comparisons/exports and cross-tenant HTTP denial passed.')


if __name__ == "__main__":
    main()
