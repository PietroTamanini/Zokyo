"""An import invoked without a request must preserve its administrator's tenant."""
import json

from app import create_app
from app.extensions import db
from app.models import Cliente, Organization, Usuario
from app.services.external_database_importer import FirebirdCredentials, GenericExternalImporter


def test_import_uses_admin_organization_for_duplicates_records_and_log(tmp_path):
    app = create_app("development")
    app.config.update(TESTING=True)
    app.instance_path = str(tmp_path / "instance")
    path = tmp_path / "clientes.csv"
    path.write_text("id,nome\n1,Shared customer\n")
    with app.app_context():
        db.create_all()
        db.session.add_all([Organization(id=1, nome="One", slug="import-one"), Organization(id=2, nome="Two", slug="import-two")])
        db.session.flush()
        admin = Usuario(organization_id=2, nome="Admin", email="scope@example.test", nivel="admin")
        admin.set_senha("Test-password!123")
        db.session.add_all([admin, Cliente(organization_id=1, nome="Shared customer")])
        db.session.commit()
        reader = GenericExternalImporter(FirebirdCredentials(database_path=str(path), source_type="csv", charset="utf-8"))
        result = reader.commit(admin_user="Admin", admin_user_id=admin.id)
        assert result["created"]["clientes"] == 1
        assert Cliente.query.filter_by(organization_id=2, nome="Shared customer").count() == 1
        assert Cliente.query.filter_by(organization_id=1).count() == 1
        logs = list((tmp_path / "instance/import_logs").glob("*.json"))
        assert len(logs) == 1
        assert json.loads(logs[0].read_text())["organization_id"] == 2
        db.session.remove()
        db.drop_all()
