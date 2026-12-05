import os
import tempfile
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import IntegrityError

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

from app import create_app
from app.extensions import db
from app.models import Cliente, Configuracao, LaudoFoto, LaudoTemplate, OrdemServico, Organization, Usuario
from app.models.laudo import LAUDO_FOTOS_OBRIGATORIAS
from app.services.laudos import (
    adicionar_foto,
    arquivos_orfaos,
    atualizar_laudo,
    can_manage_laudo,
    cancelar_laudo,
    criar_rascunho,
    duplicar_laudo,
    finalizar_laudo,
    gerar_comprovante_cancelamento,
    gerar_pdf_laudo,
    limpar_arquivos_orfaos,
    reordenar_fotos,
    safe_file_path,
    snapshot_cliente,
    snapshot_equipamento,
    validar_imagem_upload,
)


def make_app():
    app = create_app("development")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        REPORTS_UPLOAD_FOLDER=tempfile.mkdtemp(prefix="zokyo-reports-"),
        WTF_CSRF_ENABLED=False,
    )
    return app


def seed_base():
    organization = db.session.get(Organization, 1)
    if not organization:
        organization = Organization(id=1, nome="Teste", slug="test")
        db.session.add(organization)
    usuario = Usuario(nome="Tecnico", email="tec@example.com", nivel="operacional", ativo=True)
    usuario.set_senha("Senha!123")
    cliente = Cliente(nome="Cliente Teste", cpf="52998224725", telefone="47999999999")
    db.session.add_all([usuario, cliente])
    db.session.flush()
    os_obj = OrdemServico(
        cliente_id=cliente.id,
        usuario_id=usuario.id,
        tipo_aparelho="Notebook",
        marca="Dell",
        modelo="XPS",
        numero_serie="ABC123",
        defeito_alegado="Nao liga",
        defeito_encontrado="Fonte em curto",
        solucao="Substituir fonte",
        tecnico_nome="Tecnico",
    )
    db.session.add(os_obj)
    db.session.commit()
    return usuario, cliente, os_obj


def test_cria_rascunho_preenchido_por_os():
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, cliente, os_obj = seed_base()

        laudo = criar_rascunho(os_obj.id, usuario)
        db.session.commit()

        assert laudo.id is not None
        assert laudo.status == "draft"
        assert laudo.cliente_id == cliente.id
        assert laudo.defeito_relatado == "Nao liga"
        assert laudo.diagnostico_tecnico == "Fonte em curto"


def test_edita_rascunho_e_bloqueia_finalizado():
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Carcaca integra",
            "testes_realizados": "Teste de fonte",
            "diagnostico_tecnico": "Fonte em curto",
            "conclusao_tecnica": "Reparo recomendado",
            "estado_final": "Aguardando aprovacao",
        }, usuario)
        assert laudo.inspecao_visual == "Carcaca integra"

        laudo.status = "finalized"
        try:
            atualizar_laudo(laudo, {"conclusao_tecnica": "Alteracao indevida"}, usuario)
        except ValueError as exc:
            assert "não podem ser editados" in str(exc)
        else:
            raise AssertionError("Laudo finalizado aceitou edicao")


def test_tecnico_nao_finaliza_laudo_de_outro_usuario_pela_rota():
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        outro = Usuario(nome="Outro tecnico", email="outro@example.com", nivel="operacional", ativo=True)
        outro.set_senha("Senha!123")
        db.session.add(outro)
        db.session.flush()
        laudo = criar_rascunho(os_obj.id, usuario)
        db.session.commit()
        laudo_id = laudo.id
        outro_id = outro.id

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_id"] = outro_id
        sess["nivel"] = "operacional"
        sess["_csrf_token"] = "token"
        sess["_last_active"] = 9999999999

    response = client.post(
        f"/laudos/{laudo_id}/finalizar",
        data={"_csrf_token": "token"},
    )

    assert response.status_code == 403


def test_usuario_de_outra_organizacao_nao_acessa_laudo_por_id():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        outra_org = Organization(nome="Outra", slug="outra")
        db.session.add(outra_org)
        db.session.flush()
        intruso = Usuario(
            nome="Intruso", email="intruso@example.com", nivel="admin", ativo=True,
            organization_id=outra_org.id,
        )
        intruso.set_senha("Senha!123")
        db.session.add(intruso)
        db.session.commit()
        laudo_id = laudo.id
        intruso_id = intruso.id

    client = app.test_client()
    with client.session_transaction() as session:
        session["usuario_id"] = intruso_id
        session["nivel"] = "admin"
        session["_last_active"] = 9999999999
    assert client.get(f"/laudos/{laudo_id}").status_code == 404


@pytest.mark.parametrize("preassigned", [False, True])
def test_finaliza_gera_pdf_hash_e_numero(preassigned):
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Carcaca integra",
            "testes_realizados": "Teste de fonte",
            "diagnostico_tecnico": "Fonte em curto",
            "conclusao_tecnica": "Reparo recomendado",
            "estado_final": "Aguardando aprovacao",
        }, usuario)
        db.session.flush()
        for ordem, tipo in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id,
                tipo=tipo,
                ordem=ordem,
                storage_key=f"1/{laudo.public_uuid}/missing-{tipo}.jpg",
                mime_type="image/jpeg",
                tamanho_bytes=1,
                sha256="0" * 64,
                usuario_id=usuario.id,
            ))
        db.session.commit()

        if preassigned:
            laudo.numero = "LAU-2026-000999"
            laudo.ano = 2026
        finalizar_laudo(laudo, usuario)
        pdf = safe_file_path(laudo.pdf_path).read_bytes()

        assert laudo.status == "finalized"
        assert laudo.numero.startswith("LAU-")
        if preassigned:
            assert laudo.numero == "LAU-2026-000999"
        assert len(laudo.pdf_sha256) == 64
        assert pdf.startswith(b"%PDF")


def test_verificacao_publica_pode_ser_desativada():
    app = make_app()
    app.config["REPORTS_PUBLIC_VERIFICATION"] = False
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Carcaca integra",
            "testes_realizados": "Teste de fonte",
            "diagnostico_tecnico": "Fonte em curto",
            "conclusao_tecnica": "Reparo recomendado",
            "estado_final": "Aguardando aprovacao",
        }, usuario)
        db.session.flush()
        for ordem, tipo in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id,
                tipo=tipo,
                ordem=ordem,
                storage_key=f"1/{laudo.public_uuid}/missing-{tipo}.jpg",
                mime_type="image/jpeg",
                tamanho_bytes=1,
                sha256="0" * 64,
                usuario_id=usuario.id,
            ))
        db.session.commit()
        finalizar_laudo(laudo, usuario)
        token = laudo.verification_token
        assert laudo.verificacao_publica is False

    response = app.test_client().get(f"/laudos/verificar/{token}")
    assert response.status_code == 404


def _image_file(fmt="PNG"):
    from PIL import Image
    image = Image.new("RGB", (80, 80), color=(30, 90, 120))
    data = BytesIO()
    image.save(data, format=fmt)
    data.seek(0)
    return data


@pytest.mark.parametrize("mirror", [False, True])
def test_upload_foto_valida_grava_metadados(monkeypatch, mirror):
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        db.session.commit()

        from werkzeug.datastructures import FileStorage
        sent = {}
        if mirror:
            def put(key, body, mime):
                sent[key] = (body if isinstance(body, bytes) else body.read(), mime)

            monkeypatch.setattr("app.services.object_storage.enabled", lambda: True)
            monkeypatch.setattr("app.services.object_storage.put", put)
        foto = adicionar_foto(
            laudo,
            FileStorage(stream=_image_file(), filename="frontal.png", content_type="image/png"),
            "frontal",
            "Frente do equipamento",
            1,
            usuario,
        )
        db.session.commit()

        assert foto.id is not None
        assert foto.mime_type == "image/png"
        assert foto.largura == 80
        assert foto.altura == 80
        assert len(foto.sha256) == 64
        assert safe_file_path(foto.storage_key).exists()
        assert foto.thumbnail_key
        assert safe_file_path(foto.thumbnail_key).exists()
        if mirror:
            assert sent[foto.storage_key][1] == "image/png"
            assert sent[foto.thumbnail_key][0].startswith(b"\xff\xd8")
            assert sent[foto.thumbnail_key][1] == "image/jpeg"


def test_upload_foto_rejeita_imagem_que_cresce_apos_normalizacao(monkeypatch):
    from werkzeug.datastructures import FileStorage

    from app.services.laudos import validar_imagem_upload

    image = _image_file()
    monkeypatch.setattr("app.services.laudos.MAX_FOTO_BYTES", len(image.getvalue()))
    with pytest.raises(ValueError, match="após o processamento"):
        validar_imagem_upload(FileStorage(image, filename="foto.png", content_type="image/png"))


def test_upload_foto_rejeita_png_com_dados_de_pixels_truncados():
    from PIL import Image
    from werkzeug.datastructures import FileStorage

    from app.services.laudos import validar_imagem_upload

    truncated = _image_file().getvalue()[:45]
    with Image.open(BytesIO(truncated)) as identifiable:
        assert identifiable.format == "PNG"
    with pytest.raises(ValueError, match="Arquivo não é uma imagem válida"):
        validar_imagem_upload(FileStorage(BytesIO(truncated), filename="foto.png", content_type="image/png"))


def test_upload_foto_rejeita_mime_falso():
    app = make_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        db.session.commit()

        from werkzeug.datastructures import FileStorage
        try:
            adicionar_foto(
                laudo,
                FileStorage(stream=BytesIO(b"<script>alert(1)</script>"), filename="foto.png", content_type="image/png"),
                "frontal",
                "",
                1,
                usuario,
            )
        except ValueError as exc:
            assert "imagem válida" in str(exc)
        else:
            raise AssertionError("Upload falso foi aceito")


def test_storage_rejeita_path_traversal_e_detecta_orfao():
    app = make_app()
    with app.app_context():
        db.create_all()
        try:
            safe_file_path("../fora.pdf")
        except ValueError:
            pass
        else:
            raise AssertionError("Path traversal foi aceito")
        orfao = safe_file_path("1/orfao.txt")
        orfao.parent.mkdir(parents=True, exist_ok=True)
        orfao.write_text("sem referencia", encoding="utf-8")
        assert orfao in arquivos_orfaos()


def test_reordena_fotos_com_lista_completa():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        primeira = adicionar_foto(laudo, _file_storage("a.png"), "frontal", "A", 0, usuario)
        segunda = adicionar_foto(laudo, _file_storage("b.png"), "traseira", "B", 1, usuario)
        db.session.flush()
        reordenar_fotos(laudo, [segunda.id, primeira.id], usuario)
        assert segunda.ordem == 0
        assert primeira.ordem == 1


def _file_storage(filename):
    from werkzeug.datastructures import FileStorage
    return FileStorage(stream=_image_file(), filename=filename, content_type="image/png")


def test_revisao_formal_cria_rascunho_vinculado_e_preserva_original():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        original = criar_rascunho(os_obj.id, usuario)
        original.status = "finalized"
        original.numero = "LAU-2026-000001"
        original.conclusao_tecnica = "Conteudo original"
        revisao = duplicar_laudo(original, usuario, revisao=True)
        db.session.flush()

        assert revisao.status == "draft"
        assert revisao.tipo == "revisao"
        assert revisao.laudo_origem_id == original.id
        assert revisao.versao == 2
        assert revisao.numero is None
        assert revisao.conclusao_tecnica == "Conteudo original"
        assert original.numero == "LAU-2026-000001"


def test_cancelamento_gera_comprovante_sem_substituir_pdf_original():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        laudo.status = "finalized"
        laudo.numero = "LAU-2026-000001"
        laudo.pdf_path = "1/original.pdf"
        laudo.pdf_sha256 = "a" * 64
        laudo.empresa_snapshot = {"nome_empresa": "Empresa <Teste>"}
        laudo.cliente_snapshot = {"nome": "Cliente & Filhos"}
        cancelar_laudo(laudo, "Documento emitido com dados tecnicos incorretos.", usuario)

        comprovante = gerar_comprovante_cancelamento(laudo).read()

        assert comprovante.startswith(b"%PDF")
        assert laudo.pdf_path == "1/original.pdf"
        assert laudo.pdf_sha256 == "a" * 64
        assert laudo.status == "cancelled"


def test_comprovante_rejeita_laudo_nao_cancelado():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        try:
            gerar_comprovante_cancelamento(laudo)
        except ValueError as exc:
            assert "somente para laudos cancelados" in str(exc)
        else:
            raise AssertionError("Comprovante foi gerado para laudo ativo")


def test_override_negativo_bloqueia_download_de_pdf():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        usuario.permissoes_negadas = ["laudos.download_pdf"]
        laudo = criar_rascunho(os_obj.id, usuario)
        laudo.status = "finalized"
        laudo.numero = "LAU-2026-000001"
        target = safe_file_path("1/teste-download.pdf")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"%PDF-test")
        laudo.pdf_path = "1/teste-download.pdf"
        db.session.commit()
        usuario_id = usuario.id
        laudo_id = laudo.id

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_id"] = usuario_id
        sess["nivel"] = "operacional"
        sess["_last_active"] = 9999999999
    assert client.get(f"/laudos/{laudo_id}/pdf").status_code == 403


def test_exportacao_csv_respeita_tenant_filtros_e_neutraliza_formula():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        visivel = criar_rascunho(os_obj.id, usuario)
        visivel.numero = "=FORMULA"

        outra_org = Organization(nome="Outra", slug="outra-export")
        db.session.add(outra_org)
        db.session.flush()
        outro_usuario = Usuario(
            nome="Outro", email="outro-export@example.com", nivel="admin", ativo=True,
            organization_id=outra_org.id,
        )
        outro_usuario.set_senha("Senha!123")
        outro_cliente = Cliente(nome="Cliente Oculto", telefone="47999999998", organization_id=outra_org.id)
        db.session.add_all([outro_usuario, outro_cliente])
        db.session.flush()
        outra_os = OrdemServico(
            cliente_id=outro_cliente.id, usuario_id=outro_usuario.id, tipo_aparelho="Celular",
            marca="Marca Oculta", modelo="Modelo Oculto", defeito_alegado="Teste",
            organization_id=outra_org.id,
        )
        db.session.add(outra_os)
        db.session.flush()
        oculto = criar_rascunho(outra_os.id, outro_usuario)
        oculto.numero = "LAU-OCULTO"
        db.session.commit()
        usuario_id = usuario.id

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_id"] = usuario_id
        sess["nivel"] = "operacional"
        sess["_last_active"] = 9999999999
    response = client.get("/laudos/exportar.csv?status=draft")
    text = response.data.decode("utf-8-sig")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "'=FORMULA" in text
    assert "LAU-OCULTO" not in text
    assert "Cliente Oculto" not in text


def test_upload_rejeita_arquivo_excessivo_antes_de_processar_imagem():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        from werkzeug.datastructures import FileStorage

        from app.services.laudos import MAX_FOTO_BYTES
        oversized = FileStorage(
            stream=BytesIO(b"x" * (MAX_FOTO_BYTES + 1)),
            filename="grande.jpg",
            content_type="image/jpeg",
        )
        try:
            adicionar_foto(laudo, oversized, "frontal", "", 0, usuario)
        except ValueError as exc:
            assert "excede 8 MB" in str(exc)
        else:
            raise AssertionError("Arquivo excessivo foi aceito")


def test_upload_respeita_limite_total_de_fotos():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        db.session.flush()
        for index in range(20):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id, tipo="adicional", ordem=index,
                storage_key=f"1/{laudo.public_uuid}/{index}.jpg", mime_type="image/jpeg",
                tamanho_bytes=1, sha256=f"{index:064x}", usuario_id=usuario.id,
            ))
        db.session.flush()
        try:
            adicionar_foto(laudo, _file_storage("extra.png"), "adicional", "", 20, usuario)
        except ValueError as exc:
            assert "Limite de fotos" in str(exc)
        else:
            raise AssertionError("Limite total de fotos nao foi aplicado")


def test_falha_de_pdf_reverte_finalizacao_e_nao_deixa_arquivo(monkeypatch):
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Integro", "testes_realizados": "Teste",
            "diagnostico_tecnico": "Diagnostico", "conclusao_tecnica": "Conclusao",
            "estado_final": "Aguardando",
        }, usuario)
        db.session.flush()
        for ordem, tipo in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id, tipo=tipo, ordem=ordem,
                storage_key=f"1/{laudo.public_uuid}/missing-{tipo}.jpg", mime_type="image/jpeg",
                tamanho_bytes=1, sha256="0" * 64, usuario_id=usuario.id,
            ))
        db.session.commit()
        laudo_id = laudo.id

        def fail_pdf(_laudo):
            raise RuntimeError("falha simulada")

        monkeypatch.setattr("app.services.laudos.gerar_pdf_laudo", fail_pdf)
        try:
            finalizar_laudo(laudo, usuario)
        except RuntimeError as exc:
            assert "falha simulada" in str(exc)
        else:
            raise AssertionError("Falha simulada nao interrompeu a finalizacao")

        persisted = db.session.get(type(laudo), laudo_id)
        assert persisted.status == "draft"
        assert persisted.numero is None
        assert persisted.pdf_path is None
        assert not [path for path in safe_file_path(f"1/{persisted.public_uuid}").rglob("*.pdf")]


def test_snapshot_e_pdf_nao_mudam_apos_alterar_cadastros():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, cliente, os_obj = seed_base()
        cfg = Configuracao.get()
        cfg.nome_empresa = "Empresa Original"
        laudo = criar_rascunho(os_obj.id, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Integro", "testes_realizados": "Teste",
            "diagnostico_tecnico": "Diagnostico", "conclusao_tecnica": "Conclusao",
            "estado_final": "Finalizado",
        }, usuario)
        db.session.flush()
        for ordem, tipo in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id, tipo=tipo, ordem=ordem,
                storage_key=f"1/{laudo.public_uuid}/missing-{tipo}.jpg", mime_type="image/jpeg",
                tamanho_bytes=1, sha256="0" * 64, usuario_id=usuario.id,
            ))
        db.session.commit()
        finalizar_laudo(laudo, usuario)
        original_pdf = safe_file_path(laudo.pdf_path).read_bytes()
        original_hash = laudo.pdf_sha256

        cliente.nome = "Cliente Alterado"
        cfg.nome_empresa = "Empresa Alterada"
        os_obj.modelo = "Modelo Alterado"
        db.session.commit()

        assert laudo.cliente_snapshot["nome"] == "Cliente Teste"
        assert laudo.empresa_snapshot["nome_empresa"] == "Empresa Original"
        assert laudo.equipamento_snapshot["modelo"] == "XPS"
        assert safe_file_path(laudo.pdf_path).read_bytes() == original_pdf
        assert laudo.pdf_sha256 == original_hash


def test_template_define_fotos_e_e_congelado_na_finalizacao():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        template = LaudoTemplate(
            organization_id=usuario.organization_id, nome="Diagnostico simples", tipo_laudo="diagnostico",
            versao=1, titulo="Relatorio de diagnostico", declaracao_final="Declaracao original",
            rodape="Rodape original", fotos_obrigatorias=["frontal"], criado_por_id=usuario.id,
        )
        db.session.add(template)
        db.session.flush()
        laudo = criar_rascunho(os_obj.id, usuario, template_id=template.id)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Integro", "testes_realizados": "Teste",
            "diagnostico_tecnico": "Diagnostico", "conclusao_tecnica": "Conclusao",
            "estado_final": "Finalizado",
        }, usuario)
        db.session.flush()
        db.session.add(LaudoFoto(
            laudo_id=laudo.id, tipo="frontal", ordem=0,
            storage_key=f"1/{laudo.public_uuid}/missing.jpg", mime_type="image/jpeg",
            tamanho_bytes=1, sha256="0" * 64, usuario_id=usuario.id,
        ))
        db.session.commit()

        finalizar_laudo(laudo, usuario)
        template.titulo = "Titulo alterado posteriormente"
        template.fotos_obrigatorias = list(LAUDO_FOTOS_OBRIGATORIAS)
        db.session.commit()

        assert laudo.template_snapshot["titulo"] == "Relatorio de diagnostico"
        assert laudo.template_snapshot["fotos_obrigatorias"] == ["frontal"]
        assert laudo.pdf_template_version == f"template-{template.id}-v1"


def test_rota_admin_cria_nova_versao_do_template():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, _os_obj = seed_base()
        usuario.nivel = "admin"
        db.session.commit()
        usuario_id = usuario.id

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_id"] = usuario_id
        sess["nivel"] = "admin"
        sess["_last_active"] = 9999999999
        sess["_csrf_token"] = "token"
    payload = {
        "nome": "Padrao oficina", "tipo_laudo": "diagnostico", "titulo": "Laudo personalizado",
        "declaracao_final": "Declaracao", "rodape": "Rodape", "fotos_obrigatorias": "frontal",
        "_csrf_token": "token",
    }
    assert client.post("/laudos/templates", data=payload).status_code == 302
    assert client.post("/laudos/templates", data=payload).status_code == 302
    with app.app_context():
        versions = [item.versao for item in LaudoTemplate.query.order_by(LaudoTemplate.versao).all()]
        assert versions == [1, 2]


def test_permissoes_snapshots_e_criacao_cobrem_erros_de_negocio():
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        consulta = Usuario(nome="Consulta", email="consulta@example.com", nivel="consulta", ativo=True)
        consulta.set_senha("Senha!123")
        outra_org = Organization(nome="Outra", slug="outra-laudo-service")
        db.session.add_all([consulta, outra_org])
        db.session.flush()
        intruso = Usuario(
            nome="Intruso Service",
            email="intruso-service@example.com",
            nivel="admin",
            ativo=True,
            organization_id=outra_org.id,
        )
        intruso.set_senha("Senha!123")
        db.session.add(intruso)
        db.session.commit()

        assert can_manage_laudo(None, laudo) is False
        assert can_manage_laudo(usuario, None) is False
        assert can_manage_laudo(intruso, laudo) is False
        assert can_manage_laudo(consulta, laudo) is False
        assert snapshot_cliente(None) == {}
        assert snapshot_equipamento(None) == {}

        with pytest.raises(ValueError, match="Ordem de serviço não encontrada"):
            criar_rascunho(999999, usuario)
        with pytest.raises(ValueError, match="Ordem de serviço não encontrada"):
            criar_rascunho(os_obj.id, intruso)
        with pytest.raises(ValueError, match="Template de laudo não encontrado"):
            criar_rascunho(os_obj.id, usuario, template_id=999999)


def test_validacao_de_imagem_cobre_ausente_import_formato_e_dimensoes(monkeypatch):
    app = make_app()
    with app.app_context():
        db.create_all()
        with pytest.raises(ValueError, match="Arquivo ausente"):
            validar_imagem_upload(None)

        from werkzeug.datastructures import FileStorage

        png_preparado = _image_file()
        original_import = __import__

        def import_sem_pillow(name, *args, **kwargs):
            if name == "PIL":
                raise ImportError("sem pillow")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr("builtins.__import__", import_sem_pillow)
        with pytest.raises(ValueError, match="Pillow não está instalado"):
            validar_imagem_upload(FileStorage(stream=png_preparado, filename="foto.png", content_type="image/png"))
        monkeypatch.setattr("builtins.__import__", original_import)

        with pytest.raises(ValueError, match="Formato de imagem não permitido"):
            validar_imagem_upload(FileStorage(stream=_image_file("GIF"), filename="foto.gif", content_type="image/gif"))

        from PIL import Image

        small = BytesIO()
        Image.new("RGB", (10, 10), color=(10, 10, 10)).save(small, format="PNG")
        small.seek(0)
        with pytest.raises(ValueError, match="Dimensoes"):
            validar_imagem_upload(FileStorage(stream=small, filename="small.png", content_type="image/png"))


def test_validacao_limita_foto_normalizada(monkeypatch):
    from werkzeug.datastructures import FileStorage

    from app.services import laudos

    raw = _image_file().getvalue()
    upload = FileStorage(stream=BytesIO(raw), filename="foto.png", content_type="image/png")
    normalized, *_ = validar_imagem_upload(upload)
    assert len(normalized) > len(raw)
    monkeypatch.setattr(laudos, "MAX_FOTO_BYTES", len(raw))
    with pytest.raises(ValueError, match="após o processamento"):
        validar_imagem_upload(upload)


def test_fotos_orfaos_reordenacao_e_pdf_com_imagens(monkeypatch):
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        primeira = adicionar_foto(laudo, _file_storage("a.png"), "frontal", "A", 0, usuario)
        segunda = adicionar_foto(laudo, _file_storage("b.png"), "traseira", "B", 1, usuario)
        terceira = adicionar_foto(laudo, _file_storage("c.png"), "etiqueta", "C", 2, usuario)
        db.session.flush()

        laudo.status = "finalized"
        with pytest.raises(ValueError, match="reordenar"):
            reordenar_fotos(laudo, [primeira.id, segunda.id, terceira.id], usuario)
        with pytest.raises(ValueError, match="remover fotos"):
            from app.services.laudos import remover_foto

            remover_foto(primeira, usuario)
        laudo.status = "draft"
        with pytest.raises(ValueError, match="inválida ou incompleta"):
            reordenar_fotos(laudo, [primeira.id], usuario)

        pdf = gerar_pdf_laudo(laudo)
        assert pdf.startswith(b"%PDF")

        laudo.pdf_path = f"1/{laudo.public_uuid}/referenciado.pdf"
        safe_file_path(laudo.pdf_path).parent.mkdir(parents=True, exist_ok=True)
        safe_file_path(laudo.pdf_path).write_bytes(b"%PDF-ref")
        orphan = safe_file_path(f"1/{laudo.public_uuid}/solto.txt")
        orphan.write_text("orfao", encoding="utf-8")
        db.session.commit()
        assert orphan in arquivos_orfaos()
        assert limpar_arquivos_orfaos() >= 1
        assert not orphan.exists()

        def fail_path(_storage_key):
            raise OSError("falha planejada")

        monkeypatch.setattr("app.services.laudos.safe_file_path", fail_path)
        remover_foto = __import__("app.services.laudos", fromlist=["remover_foto"]).remover_foto
        remover_foto(segunda, usuario)


def test_guardas_de_foto_pdf_finalizacao_e_cancelamento(monkeypatch):
    app = make_app()
    with app.app_context():
        db.create_all()
        usuario, _cliente, os_obj = seed_base()
        laudo = criar_rascunho(os_obj.id, usuario)
        laudo.status = "finalized"
        with pytest.raises(ValueError, match="alterar fotos"):
            adicionar_foto(laudo, _file_storage("finalizado.png"), "frontal", "", 0, usuario)
        with pytest.raises(ValueError, match="Somente rascunhos"):
            finalizar_laudo(laudo, usuario)

        laudo.status = "draft"
        laudo.pdf_path = "1/final.pdf"
        laudo.pdf_sha256 = "a" * 64
        laudo.status = "finalized"
        assert finalizar_laudo(laudo, usuario) is laudo

        laudo.status = "draft"
        laudo.pdf_path = None
        laudo.pdf_sha256 = None
        with pytest.raises(ValueError, match="Preencha os campos"):
            finalizar_laudo(laudo, usuario)
        atualizar_laudo(laudo, {
            "inspecao_visual": "Integro",
            "testes_realizados": "Teste",
            "diagnostico_tecnico": "Diagnostico",
            "conclusao_tecnica": "Conclusao",
            "estado_final": "Final",
        }, usuario)
        with pytest.raises(ValueError, match="Fotos obrigatorias"):
            finalizar_laudo(laudo, usuario)

        for ordem, tipo in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(
                laudo_id=laudo.id,
                tipo=tipo,
                ordem=ordem,
                storage_key=f"1/{laudo.public_uuid}/missing-{tipo}.jpg",
                mime_type="image/jpeg",
                tamanho_bytes=1,
                sha256="0" * 64,
                usuario_id=usuario.id,
            ))
        db.session.commit()

        monkeypatch.setattr(
            "app.services.laudos.gerar_numero_laudo",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(IntegrityError("stmt", "params", "orig")),
        )
        with pytest.raises(ValueError, match="Falha ao reservar número"):
            finalizar_laudo(laudo, usuario)
        db.session.rollback()

        monkeypatch.setattr("app.services.laudos.gerar_numero_laudo", lambda *_args, **_kwargs: ("LAU-2026-999999", 2026))

        final_pdf = None

        def fail_commit():
            nonlocal final_pdf
            final_pdf = safe_file_path(laudo.pdf_path)
            assert final_pdf.is_file()
            raise IntegrityError("stmt", "params", "orig")

        with monkeypatch.context() as patch:
            patch.setattr("app.services.laudos.gerar_pdf_laudo", lambda *_: b"%PDF-test")
            patch.setattr(db.session, "commit", fail_commit)
            with pytest.raises(ValueError, match="Falha ao reservar número"):
                finalizar_laudo(laudo, usuario)
        assert not final_pdf.exists()
        assert not final_pdf.parent.exists()
        assert laudo.status == "draft"

        with monkeypatch.context() as patch:
            uploaded = Mock()
            deleted = Mock(side_effect=OSError("fixture object storage unavailable"))
            warning = Mock()
            patch.setattr("app.services.laudos.gerar_pdf_laudo", lambda *_: b"%PDF-test")
            patch.setattr("app.services.object_storage.enabled", lambda: True)
            patch.setattr("app.services.object_storage.put", uploaded)
            patch.setattr("app.services.object_storage.delete", deleted)
            patch.setattr("app.services.laudos.logger.warning", warning)

            def fail_remote_commit():
                key = uploaded.call_args.args[0]
                assert safe_file_path(key).is_file()
                raise IntegrityError("stmt", "params", "orig")

            patch.setattr(db.session, "commit", fail_remote_commit)
            with pytest.raises(ValueError, match="Falha ao reservar número"):
                finalizar_laudo(laudo, usuario)
            key = uploaded.call_args.args[0]
            deleted.assert_called_once_with(key)
            assert warning.call_args.args[1] == "OSError"
        assert not safe_file_path(key).exists()
        assert safe_file_path(key) != final_pdf

        def move_and_fail(src, dst):
            Path(dst).write_bytes(b"%PDF-final")
            raise RuntimeError(f"falha movendo {src} para {dst}")

        failed_move = Mock(side_effect=move_and_fail)

        def fail_replace(src, dst):
            return failed_move(src, dst)

        monkeypatch.setattr(Path, "replace", fail_replace)
        with pytest.raises(RuntimeError, match="falha movendo"):
            finalizar_laudo(laudo, usuario)
        assert not Path(failed_move.call_args.args[1]).exists()
        assert not Path(failed_move.call_args.args[1]).parent.exists()

        with pytest.raises(RuntimeError, match="Erro ao gerar PDF"):
            monkeypatch.setattr("app.services.laudos._pdf_via_reportlab", lambda _laudo: (_ for _ in ()).throw(RuntimeError("pdf ruim")))
            gerar_pdf_laudo(laudo)

        laudo.status = "cancelled"
        cancelar_laudo(laudo, "Motivo suficientemente detalhado.", usuario)
        with pytest.raises(ValueError, match="dados completos"):
            laudo.motivo_cancelamento = ""
            gerar_comprovante_cancelamento(laudo)


def test_cleanup_failure_logs_without_masking_original_error(monkeypatch, tmp_path):

    app = make_app()
    app.config["REPORTS_UPLOAD_FOLDER"] = str(tmp_path)
    with app.app_context():
        db.create_all()
        usuario, _, order = seed_base()
        laudo = criar_rascunho(order.id, usuario)
        atualizar_laudo(laudo, {"inspecao_visual": "Integro", "testes_realizados": "Teste", "diagnostico_tecnico": "Diagnostico", "conclusao_tecnica": "Conclusao", "estado_final": "Aguardando"}, usuario)
        db.session.flush()
        for index, kind in enumerate(LAUDO_FOTOS_OBRIGATORIAS):
            db.session.add(LaudoFoto(laudo_id=laudo.id, tipo=kind, ordem=index, storage_key=f"1/{laudo.public_uuid}/{kind}.jpg", mime_type="image/jpeg", tamanho_bytes=1, sha256="0" * 64, usuario_id=usuario.id))
        db.session.commit()
        record_id = laudo.id
        monkeypatch.setattr("app.services.laudos.gerar_pdf_laudo", lambda *_: b"synthetic-pdf")
        def fail_upload(*_):
            raise RuntimeError("upstream unavailable")
        monkeypatch.setattr("app.services.object_storage.put", fail_upload)
        warning = Mock()
        monkeypatch.setattr("app.services.laudos.logger.warning", warning)
        original = Path.unlink
        def fail_cleanup(path, *args, **kwargs):
            if path.suffix == ".pdf":
                raise OSError("filesystem unavailable")
            return original(path, *args, **kwargs)
        monkeypatch.setattr(Path, "unlink", fail_cleanup)
        with pytest.raises(RuntimeError, match="upstream unavailable"):
            finalizar_laudo(laudo, usuario)
        warning.assert_called_once()
        assert "Falha ao limpar PDF apos rollback" in warning.call_args.args[0]
        db.session.expire_all()
        assert db.session.get(type(laudo), record_id).status == "draft"
        db.session.remove()
        db.drop_all()
