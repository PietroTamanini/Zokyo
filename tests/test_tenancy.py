import os

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from flask import g

from app import create_app
from app.extensions import db
from app.models import Cliente, Configuracao, OrdemServico, Organization, Peca, ServiceExecution, Usuario
from app.utils import tenancy


def test_central_scope_registers_every_model_with_organization_id():
    app = create_app("development")
    with app.app_context():
        expected = {
            mapper.class_.__name__
            for mapper in db.Model.registry.mappers
            if "organization_id" in mapper.columns
        }
        assert expected <= tenancy._tenant_model_names


def test_escopo_central_isola_configuracao_e_estoque():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        user_one = Usuario(id=10, organization_id=1, nome="Usuário Um", email="tenant-user-one@example.test", nivel="admin")
        user_two = Usuario(id=20, organization_id=2, nome="Usuário Dois", email="tenant-user-two@example.test", nivel="admin")
        user_one.set_senha("Tenant!123")
        user_two.set_senha("Tenant!123")
        db.session.add_all([
            Organization(id=1, nome="Um", slug="um"),
            Organization(id=2, nome="Dois", slug="dois"),
            Configuracao(organization_id=1, nome_empresa="Empresa Um"),
            Configuracao(organization_id=2, nome_empresa="Empresa Dois"),
            Peca(organization_id=1, nome="Peca Um"),
            Peca(organization_id=2, nome="Peca Dois"),
            Cliente(id=10, organization_id=1, nome="Cliente Um"),
            Cliente(id=20, organization_id=2, nome="Cliente Dois"),
            user_one,
            user_two,
        ])
        db.session.commit()

        order_one = OrdemServico(organization_id=1, numero=1, cliente_id=10, usuario_id=10)
        order_two = OrdemServico(organization_id=2, numero=1, cliente_id=20, usuario_id=20)
        db.session.add_all([order_one, order_two])
        db.session.flush()
        foreign_execution = ServiceExecution(
            organization_id=1, order_id=order_one.id, service_name="Privado", quantity=1, unit_price=1,
        )
        db.session.add(foreign_execution)
        db.session.commit()

        with app.test_request_context("/"):
            g.organization_id = 2
            assert Configuracao.get().nome_empresa == "Empresa Dois"
            assert [item.nome for item in Peca.query.all()] == ["Peca Dois"]
            assert ServiceExecution.query.count() == 0
            own_execution = ServiceExecution(
                order_id=order_two.id, service_name="Local", quantity=1, unit_price=2,
            )
            db.session.add(own_execution)
            db.session.flush()
            assert own_execution.organization_id == 2
            assert [item.service_name for item in ServiceExecution.query.all()] == ["Local"]
            nova = Peca(nome="Nova no tenant")
            db.session.add(nova)
            db.session.flush()
            assert nova.organization_id == 2


def test_escopo_central_bloqueia_mutacao_de_outro_tenant():
    app = create_app("development")
    app.config.update(TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:")
    with app.app_context():
        db.create_all()
        db.session.add_all([
            Organization(id=1, nome="Um", slug="um-mutacao"),
            Organization(id=2, nome="Dois", slug="dois-mutacao"),
            Peca(organization_id=1, nome="Peca protegida"),
        ])
        db.session.commit()

        with app.test_request_context("/"):
            g.organization_id = 2
            foreign_part = (
                Peca.query.execution_options(include_all_tenants=True)
                .filter_by(nome="Peca protegida")
                .one()
            )
            foreign_part.nome = "Tentativa indevida"
            with pytest.raises(ValueError, match="Operacao entre tenants bloqueada"):
                db.session.flush()
            db.session.rollback()
