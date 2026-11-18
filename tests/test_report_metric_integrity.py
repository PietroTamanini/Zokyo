"""Reproduções de lucro superestimado e duração negativa nos relatórios."""
from datetime import datetime, timedelta
from io import BytesIO

from flask import template_rendered
from openpyxl import load_workbook
from test_completion_routes import env as env

from app.extensions import db
from app.models import OrdemServico, Organization, Peca, Transacao, os_pecas


def capture_report(app, client, period):
    contexts = []
    def capture(sender, template, context, **kwargs):
        if template.name == 'pages/relatorios.html':
            contexts.append(context['dados'])
    with template_rendered.connected_to(capture, app):
        response = client.get('/relatorios' + period)
    assert response.status_code == 200
    return response.get_data(as_text=True), contexts[-1]


def test_report_profit_uses_historical_cost_labor_discounts_paid_commissions_and_scope(env):
    app, client, order_id = env
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada, order.valor_servico, order.valor_pecas, order.desconto = start, 150, 100, 50
        order.horas_trabalho, order.custo_hora = 2, 10
        part = Peca.query.one()
        part.custo = 999
        db.session.execute(os_pecas.insert().values(os_id=order_id, peca_id=part.id,
            quantidade=2, valor_unitario=50, custo_unitario=15))
        payment = Transacao.query.one()
        payment.os_id, payment.tipo, payment.status, payment.comissao_valor = order_id, 'receita', 'pago', 15
        db.session.add(Organization(id=2, nome='Outra', slug='report-metric-other'))
        db.session.flush()
        for org, kind, status in [(1, 'receita', 'pendente'), (1, 'receita', 'cancelado'),
            (1, 'despesa', 'pago'), (2, 'receita', 'pago')]:
            db.session.add(Transacao(organization_id=org, os_id=order_id, tipo=kind,
                status=status, valor=1, comissao_valor=900))
        for number, org, status, deleted, entered in [(2, 1, 'cancelado', None, start),
            (3, 1, 'entregue', start, start), (4, 2, 'entregue', None, start),
            (5, 1, 'entregue', None, start + timedelta(days=1))]:
            db.session.add(OrdemServico(organization_id=org, numero=number, cliente_id=order.cliente_id,
                usuario_id=order.usuario_id, status=status, deletado_em=deleted,
                data_entrada=entered, valor_servico=9999))
        db.session.commit()
    period = f'?inicio={start.date()}&fim={start.date()}'
    html, data = capture_report(app, client, period)
    assert data['faturamento_projetado'] == 200
    assert data['custos_pecas'] == 30
    assert data['custos_mao_obra'] == 20
    assert data['comissoes_pagas'] == 15
    assert data['margem_estimada'] == 135
    assert data['margem_percentual'] == 67.5
    assert 'Lucro projetado das OS' in html and '67.50%' in html
    workbook = load_workbook(BytesIO(client.get('/relatorios/gerencial.xlsx' + period).data), data_only=True)
    values = dict(workbook['Resumo'].iter_rows(min_row=1, values_only=True))
    assert values['Lucro projetado das OS'] == 135
    assert values['Custo de mão de obra'] == 20
    assert values['Comissões pagas'] == 15
    assert values['Margem projetada (%)'] == 67.5
    assert client.get('/relatorios/gerencial.pdf' + period).data.startswith(b'%PDF')


def test_report_average_counts_only_delivered_orders_with_valid_actual_dates(env):
    app, client, order_id = env
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with app.app_context():
        order = db.session.get(OrdemServico, order_id)
        order.data_entrada, order.data_saida, order.status = start, start + timedelta(hours=4), 'entregue'
        for number, status, departure in [(2, 'entregue', start + timedelta(hours=8)),
            (3, 'entregue', start - timedelta(hours=100)), (4, 'entregue', None),
            (5, 'cancelado', start + timedelta(hours=200)), (6, 'em_reparo', start + timedelta(hours=300)),
            (7, 'pronto', start + timedelta(hours=400))]:
            db.session.add(OrdemServico(organization_id=1, numero=number, cliente_id=order.cliente_id,
                usuario_id=order.usuario_id, status=status, data_entrada=start, data_saida=departure))
        db.session.commit()
    period = f'?inicio={start.date()}&fim={start.date()}'
    html, data = capture_report(app, client, period)
    assert data['tempo_medio_horas'] == 6
    assert data['concluidas_com_tempo'] == 2
    assert '2 OS entregues com datas válidas' in html
    assert data['margem_percentual'] == 100
    _, empty = capture_report(app, client, '?inicio=2000-01-01&fim=2000-01-01')
    assert empty['tempo_medio_horas'] == empty['concluidas_com_tempo'] == empty['margem_percentual'] == 0
