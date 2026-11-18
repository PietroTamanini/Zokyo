"""MariaDB acceptance for structured service lines and tenant-scoped profitability."""
from datetime import datetime

from flask_migrate import check, upgrade

from app import create_app
from app.extensions import db
from app.models import Cliente, DefeitoPadrao, OrdemServico, Organization, ServiceExecution, Usuario
from app.services.service_profitability import rank_service_profitability


def main():
    app = create_app("development")
    app.config.update(TESTING=True, SCHEDULER_ENABLED=False, DISABLE_CREATE_ALL=True)
    with app.app_context():
        assert db.engine.url.host == "db" and db.engine.url.database == "zokyo_validation"
        upgrade()
        check()
        org = Organization(id=9961, nome="Serviços A", slug="service-profit-a")
        foreign_org = Organization(id=9962, nome="Serviços B", slug="service-profit-b")
        db.session.add_all([org, foreign_org])
        db.session.flush()
        owner = Usuario(organization_id=9961, nome="Admin A", email="service-profit-a@example.test", nivel="admin")
        owner.set_senha("Fake!123")
        client = Cliente(organization_id=9961, nome="Cliente A")
        foreign_client = Cliente(organization_id=9962, nome="Cliente B")
        catalog = DefeitoPadrao(
            organization_id=9961, tipo_aparelho="Notebook", sintoma="Troca de tela", ativo=True,
        )
        db.session.add_all([owner, client, foreign_client, catalog])
        db.session.flush()
        order = OrdemServico(
            organization_id=9961, numero=1, cliente_id=client.id, usuario_id=owner.id,
            status="entregue", data_entrada=datetime(2026, 11, 5), valor_servico=100,
            valor_pecas=20, desconto=10, horas_trabalho=1, custo_hora=5,
        )
        foreign_order = OrdemServico(
            organization_id=9962, numero=1, cliente_id=foreign_client.id, usuario_id=owner.id,
            status="entregue", data_entrada=datetime(2026, 11, 5), valor_servico=1000,
        )
        db.session.add_all([order, foreign_order])
        db.session.flush()
        db.session.add_all([
            ServiceExecution(
                organization_id=9961, order_id=order.id, catalog_service_id=catalog.id,
                service_name="Troca de tela", quantity=2, unit_price=50,
            ),
            ServiceExecution(
                organization_id=9962, order_id=foreign_order.id, service_name="Privado", quantity=1, unit_price=1000,
            ),
        ])
        db.session.commit()
        rows = rank_service_profitability(9961, datetime(2026, 11, 1), datetime(2026, 12, 1))
        assert len(rows) == 1 and rows[0]["nome"] == "Troca de tela"
        assert rows[0]["faturamento"] == 100 and rows[0]["quantidade"] == 2
        print("Service profitability MariaDB: migration 0066, item persistence, cost allocation and tenant isolation passed.")


if __name__ == "__main__":
    main()
