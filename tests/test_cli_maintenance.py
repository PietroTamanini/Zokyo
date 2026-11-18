"""Administrative maintenance stays tenant scoped and repeatable in disposable data."""
import pytest
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import (
    Cliente,
    Configuracao,
    Equipamento,
    Fornecedor,
    OrdemServico,
    Organization,
    Peca,
    Plan,
    Transacao,
    Usuario,
)


@pytest.fixture
def app():
    app = create_app("development")
    app.config.update(TESTING=True)
    with app.app_context():
        db.create_all()
        db.session.execute(text("PRAGMA foreign_keys=ON"))
    yield app
    with app.app_context():
        db.session.remove()
        db.session.execute(text("PRAGMA foreign_keys=OFF"))
        db.drop_all()


def test_demo_seed_is_idempotent_and_reset_preserves_other_tenants(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["seed-system"]).exit_code == 0
    assert runner.invoke(args=["seed-system"]).exit_code == 0
    with app.app_context():
        unrelated = Organization(nome="Keep", slug="unrelated-to-demo")
        db.session.add(unrelated)
        db.session.flush()
        db.session.add(Cliente(organization_id=unrelated.id, nome="Keep customer"))
        db.session.commit()
    for _ in range(2):
        result = runner.invoke(args=["seed-demo"], env={"FLASK_ENV": "development"})
        assert result.exit_code == 0, repr(result.exception)
    with app.app_context():
        assert Plan.query.count() == 3
        assert Organization.query.count() == 3
        assert Cliente.query.count() == 41
        assert Fornecedor.query.count() == 12
        assert Peca.query.count() == 20
        assert OrdemServico.query.count() == 60
        assert Transacao.query.count() == 76
    with app.app_context():
        for customer in [Cliente.query.filter_by(nome="Keep customer").one(),
            Cliente.query.join(Organization).filter(Organization.slug == "demo-tecmais").first()]:
            device = Equipamento(organization_id=customer.organization_id,
                cliente_id=customer.id, tipo_aparelho="Notebook")
            db.session.add(device)
            db.session.flush()
            order = OrdemServico.query.filter_by(cliente_id=customer.id).first()
            if order:
                order.equipamento_id = device.id
        db.session.commit()
    result = runner.invoke(args=["seed-demo", "--reset"], env={"FLASK_ENV": "development"})
    assert result.exit_code == 0, repr(result.exception)
    with app.app_context():
        assert Cliente.query.filter_by(nome="Keep customer").count() == 1
        assert Equipamento.query.count() == 1
        assert Equipamento.query.one().cliente.nome == "Keep customer"
        assert Cliente.query.count() == 41
        assert OrdemServico.query.count() == 60
        assert Transacao.query.count() == 76
        assert db.session.execute(text("PRAGMA foreign_key_check")).all() == []


def test_seed_recreates_missing_demo_owner(app):
    runner = app.test_cli_runner()
    with app.app_context():
        db.session.add(Organization(nome="Demo", slug="demo-tecmais"))
        db.session.commit()
    result = runner.invoke(args=["seed-demo"], env={"FLASK_ENV": "development"})
    assert result.exit_code == 0, repr(result.exception)
    with app.app_context():
        assert Usuario.query.count() == 2


def test_encrypt_and_reindex_commands_process_all_tenants_without_plaintext_output(app):
    with app.app_context():
        db.session.add_all([Organization(id=1, nome="One", slug="maintenance-one"), Organization(id=2, nome="Two", slug="maintenance-two")])
        db.session.flush()
        for organization_id in [1, 2]:
            user = Usuario(organization_id=organization_id, nome="Admin", email=f"maintenance-{organization_id}@example.test", nivel="admin")
            user.set_senha("Test-password!123")
            db.session.add_all([user, Cliente(organization_id=organization_id, nome="Private", endereco="Private address"), Configuracao(organization_id=organization_id, pix_chave="private-payment"), Fornecedor(organization_id=organization_id, nome="Supplier", endereco="Private address")])
        db.session.commit()
    runner = app.test_cli_runner()
    for command in ["encrypt-sensitive-fields", "rebuild-blind-indexes"]:
        result = runner.invoke(args=[command])
        assert result.exit_code == 0, repr(result.exception)
        assert "Private" not in result.output
        assert "private-payment" not in result.output
    with app.app_context():
        values = db.session.execute(text("SELECT endereco FROM clientes")).scalars().all()
        assert len(values) == 2
        assert all(value.startswith("zokyo-fernet:v1:") for value in values)
