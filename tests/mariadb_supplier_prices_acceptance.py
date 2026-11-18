"""MariaDB acceptance for tenant-scoped historical supplier price comparison."""
from datetime import datetime, timedelta, timezone

from flask_migrate import check, upgrade

from app import create_app
from app.extensions import db
from app.models import Fornecedor, InventoryLot, Organization, Peca, Usuario
from app.services.supplier_prices import latest_supplier_prices


def main():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == "zokyo_validation" and db.engine.url.host == "db"
        upgrade()
        check()
        first = Organization(id=9901, nome="Assistência de teste", slug="supplier-price-a")
        second = Organization(id=9902, nome="Outra assistência", slug="supplier-price-b")
        user = Usuario(organization_id=9901, nome="Relatórios", email="prices@example.test", nivel="admin")
        user.set_senha("SenhaFicticia!123")
        local_part = Peca(organization_id=9901, nome="Bateria local", codigo="BAT-1")
        foreign_part = Peca(organization_id=9902, nome="Bateria privada", codigo="BAT-2")
        local_supplier = Fornecedor(organization_id=9901, nome="Fornecedor local")
        second_supplier = Fornecedor(organization_id=9901, nome="Segundo fornecedor")
        foreign_supplier = Fornecedor(organization_id=9902, nome="Fornecedor privado")
        db.session.add_all([first, second, user, local_part, foreign_part,
            local_supplier, second_supplier, foreign_supplier])
        db.session.flush()
        now = datetime.now(timezone.utc)
        db.session.add_all([
            InventoryLot(organization_id=9901, part_id=local_part.id, supplier_id=local_supplier.id,
                code="OLD", quantity=1, initial_quantity=1, unit_cost=12, received_at=now - timedelta(days=5)),
            InventoryLot(organization_id=9901, part_id=local_part.id, supplier_id=local_supplier.id,
                code="LATEST", quantity=2, initial_quantity=2, unit_cost=10, received_at=now),
            InventoryLot(organization_id=9901, part_id=local_part.id, supplier_id=second_supplier.id,
                code="ALTERNATE", quantity=1, initial_quantity=1, unit_cost=8, received_at=now),
            InventoryLot(organization_id=9902, part_id=foreign_part.id, supplier_id=foreign_supplier.id,
                code="PRIVATE", quantity=1, initial_quantity=1, unit_cost=1, received_at=now),
        ])
        db.session.commit()
        user_id = user.id
        total, results = latest_supplier_prices(9901)
        assert total == 2 and {lot.code for lot, _, _ in results} == {"LATEST", "ALTERNATE"}

    client = app.test_client()
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel="admin", perfil="admin", usuario_nome="Relatórios",
            organization_id=9901, _last_active=9999999999)
    response = client.get("/relatorios/precos-fornecedores")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "LATEST" in body and "OLD" not in body and "ALTERNATE" in body
    assert "Fornecedor privado" not in body and "PRIVATE" not in body
    print("Supplier prices MariaDB: window-function latest receipt, tenant isolation, report route and metadata check passed.")


if __name__ == "__main__":
    main()
