"""Verifica métricas gerenciais em banco MariaDB exclusivamente descartável."""
from datetime import datetime, timedelta
from io import BytesIO

from flask import template_rendered
from mariadb_laudo_categories_acceptance import main as seed_previous_acceptance
from openpyxl import load_workbook

from app import create_app
from app.extensions import db
from app.models import OrdemServico, Peca, Transacao, Usuario, os_pecas


def main():
    seed_previous_acceptance()
    app = create_app('development')
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with app.app_context():
        assert db.engine.url.database == 'zokyo_validation' and db.engine.url.host == 'db'
        order = OrdemServico.query.filter_by(organization_id=9001, numero=1).one()
        order.valor_servico, order.valor_pecas, order.desconto = 150, 100, 50
        order.horas_trabalho, order.custo_hora = 2, 10
        order.status, order.data_entrada, order.data_saida = 'entregue', start, start + timedelta(hours=6)
        part = Peca.query.filter_by(organization_id=9001).one()
        part.custo = 999
        db.session.execute(os_pecas.insert().values(os_id=order.id, peca_id=part.id,
            quantidade=2, valor_unitario=50, custo_unitario=15))
        db.session.add(Transacao(organization_id=9001, os_id=order.id, tipo='receita', status='pago',
            valor=200, comissao_valor=15))
        user_id = Usuario.query.filter_by(organization_id=9001).one().id
        db.session.commit()
    browser = app.test_client()
    with browser.session_transaction() as state:
        state.update(usuario_id=user_id, nivel='admin', perfil='admin', _last_active=9999999999)
    period = f'?inicio={start.date()}&fim={start.date()}'
    contexts = []
    def capture(sender, template, context, **kwargs):
        if template.name == 'pages/relatorios.html':
            contexts.append(context['dados'])
    with template_rendered.connected_to(capture, app):
        assert browser.get('/relatorios' + period).status_code == 200
    metrics = contexts[-1]
    assert metrics['faturamento_projetado'] == 200
    assert metrics['margem_estimada'] == 135
    assert metrics['custos_pecas'] == 30
    assert metrics['custos_mao_obra'] == 20
    assert metrics['comissoes_pagas'] == 15
    assert metrics['margem_percentual'] == 67.5
    assert metrics['tempo_medio_horas'] == 6
    assert metrics['concluidas_com_tempo'] == 1
    workbook = load_workbook(BytesIO(browser.get('/relatorios/gerencial.xlsx' + period).data), data_only=True)
    assert dict(workbook['Resumo'].iter_rows(values_only=True))['Lucro projetado das OS'] == 135
    assert browser.get('/relatorios/gerencial.pdf' + period).data.startswith(b'%PDF')
    print('Report metrics MariaDB: historical costs, labor, discount, paid commissions, profit/margin, actual duration and HTML/XLSX/PDF passed.')


if __name__ == '__main__':
    main()
