"""MariaDB acceptance for the internal purchase approval and receipt workflow."""
from decimal import Decimal

from flask_migrate import check, upgrade

from app import create_app
from app.extensions import db
from app.models import Fornecedor, InventoryLot, InventoryMovement, Organization, Peca, Usuario
from app.services.purchase_requests import create_purchase_request, decide_purchase_request, receive_purchase_request


def main():
    app = create_app("development")
    app.config.update(TESTING=True, RATE_LIMIT_ENABLED=False)
    with app.app_context():
        assert db.engine.url.database == "zokyo_validation" and db.engine.url.host == "db"
        upgrade()
        check()
        org = Organization(id=9911, nome="Compra teste", slug="purchase-flow")
        user = Usuario(organization_id=9911, nome="Compras", email="purchase@example.test", nivel="admin")
        user.set_senha("SenhaFicticia!123")
        supplier = Fornecedor(organization_id=9911, nome="Fornecedor local")
        part = Peca(organization_id=9911, nome="Peça de teste", codigo="PUR-1", quantidade=2, custo=Decimal("4.00"))
        db.session.add_all([org, user, supplier, part])
        db.session.flush()
        purchase = create_purchase_request(9911, user.id, supplier.id, part.id, 3, "5.25", "Teste MariaDB")
        request_id, user_id, part_id = purchase.id, user.id, part.id
        assert part.quantidade == 2
        db.session.commit()

        purchase = decide_purchase_request(request_id, 9911, user_id, True)
        db.session.commit()
        assert purchase.status == "approved"
        purchase, lots = receive_purchase_request(request_id, 9911, user_id)
        db.session.commit()
        assert purchase.status == "received" and len(lots) == 1
        assert lots[0].supplier_id == supplier.id and lots[0].unit_cost == Decimal("5.25")
        assert Peca.query.filter_by(id=part_id).one().quantidade == 5
        assert InventoryLot.query.filter_by(part_id=part_id).count() == 1
        assert InventoryMovement.query.filter_by(lot_id=lots[0].id, movement_type="lot_receipt").count() == 1

        try:
            receive_purchase_request(request_id, 9911, user_id)
        except ValueError as exc:
            assert "aprovados" in str(exc)
            db.session.rollback()
        else:
            raise AssertionError("duplicate receipt must be rejected")

    print("Purchase workflow MariaDB: migration metadata, no premature stock mutation, approval, lot receipt, movement and duplicate receipt guard passed.")


if __name__ == "__main__":
    main()
