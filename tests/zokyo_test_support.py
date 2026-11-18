"""Fixtures explícitas para a separação entre contas globais e assistências."""
from sqlalchemy import null

from app.extensions import db
from app.models import Usuario


def publish_test_bundle(site, html, assets=None):
    import io
    import zipfile

    from werkzeug.datastructures import FileStorage

    from app.services.tenant_site_bundle import publish_bundle
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("index.html", html)
        for name, value in (assets or {}).items():
            archive.writestr(name, value)
    buffer.seek(0)
    publish_bundle(site, FileStorage(stream=buffer, filename="site.zip"))
    db.session.commit()


def platform_client(app, csrf):
    with app.app_context():
        user = Usuario(organization_id=null(), nome="Plataforma", email="sweep-platform@example.test",
                       nivel="admin", ativo=True, is_platform_admin=True)
        user.set_senha("Senha!123")
        db.session.add(user)
        db.session.commit()
        user_id, version = user.id, user.security_version
    client = app.test_client()
    with client.session_transaction() as state:
        state.update(usuario_id=user_id, nivel="admin", perfil="admin", usuario_nome="Plataforma",
                     _last_active=9999999999, _csrf_token=csrf, security_version=version)
    return client
