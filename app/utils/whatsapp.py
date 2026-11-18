"""Envio de WhatsApp pela Meta Cloud API com fallback manual seguro."""
import json
import logging
import os
import re
import urllib.parse

import requests
from requests.exceptions import RequestException

logger = logging.getLogger(__name__)

_META_GRAPH_URL = "https://graph.facebook.com"


def _normalizar_numero(numero: str) -> str:
    digits = re.sub(r"\D", "", str(numero or ""))
    if len(digits) in (10, 11):
        digits = "55" + digits
    if not re.fullmatch(r"[1-9][0-9]{9,14}", digits):
        raise ValueError("Informe telefone com DDD ou número internacional com DDI.")
    return digits


def _wa_me_link(numero: str, mensagem: str) -> str:
    return f"https://wa.me/{_normalizar_numero(numero)}?text={urllib.parse.quote(mensagem)}"


def _cloud_config() -> tuple[str, str, str] | None:
    token = os.environ.get("WHATSAPP_CLOUD_API_TOKEN", "").strip()
    phone_id = os.environ.get("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "").strip()
    version = os.environ.get("WHATSAPP_CLOUD_API_VERSION", "").strip()
    if not token or not phone_id or not re.fullmatch(r"v\d+\.\d+", version):
        return None
    if not re.fullmatch(r"[0-9]+", phone_id):
        return None
    return token, phone_id, version


def cloud_template(event_type: str, context: dict) -> dict | None:
    """Mapeia eventos para templates BODY posicionais aprovados na Meta."""
    if not isinstance(context, dict):
        raise ValueError("Contexto do template inválido.")
    mappings = json.loads(os.environ.get("WHATSAPP_CLOUD_TEMPLATES") or "{}")
    if not isinstance(mappings, dict):
        raise ValueError("WHATSAPP_CLOUD_TEMPLATES deve ser um objeto JSON.")
    config = mappings.get(event_type)
    if config is None:
        return None
    if not isinstance(config, dict):
        raise ValueError("Mapeamento de template inválido.")
    name, language = config.get("name", ""), config.get("language", "pt_BR")
    variables = config.get("variables", [])
    from app.services.message_templates import ALLOWED_VARIABLES
    if (not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]{1,512}", name)
            or not isinstance(language, str) or not re.fullmatch(r"[a-z]{2,3}(?:_[A-Z]{2})?", language)
            or not isinstance(variables, list)
            or any(not isinstance(v, str) or v not in ALLOWED_VARIABLES for v in variables)):
        raise ValueError("Nome, idioma ou variáveis do template inválidos.")
    parameters = []
    for variable in variables:
        value = str(context.get(variable, "")).strip()
        if not value or len(value) > 1024:
            raise ValueError("Variável de template ausente ou extensa demais.")
        parameters.append({"type": "text", "text": value})
    template = {"name": name, "language": {"code": language}}
    if parameters:
        template["components"] = [{"type": "body", "parameters": parameters}]
    return template


def _send_cloud_api(numero: str, mensagem: str, link: str, template=None) -> dict:
    token, phone_id, version = _cloud_config()
    body = {
        "messaging_product": "whatsapp", "recipient_type": "individual",
        "to": _normalizar_numero(numero),
    }
    if template:
        body.update(type="template", template=template)
    else:
        body.update(type="text", text={"preview_url": False, "body": mensagem})
    try:
        response = requests.post(
            f"{_META_GRAPH_URL}/{version}/{phone_id}/messages",
            json=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=10,
            allow_redirects=False,
        )
        if response.status_code in (200, 201):
            payload = response.json()
            messages = payload.get("messages") if isinstance(payload, dict) else None
            message_id = messages[0].get("id") if isinstance(messages, list) and messages and isinstance(messages[0], dict) else None
            if not isinstance(message_id, str) or not message_id:
                return {"modo": "whatsapp_cloud", "sucesso": False, "link": link,
                        "retryable": False, "erro": "Resposta da Meta sem identificador; confira antes de reenviar."}
            return {"modo": "whatsapp_cloud", "sucesso": True, "link": link, "message_id": message_id}
        try:
            payload = response.json()
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            code = error.get("code") if isinstance(error, dict) else None
        except ValueError:
            code = None
        logger.error("[WhatsApp Cloud] Falha HTTP %s", response.status_code)
        return {
            "modo": "whatsapp_cloud", "sucesso": False, "link": link,
            "error_code": code if isinstance(code, int) else None,
            "retryable": response.status_code == 429 or response.status_code >= 500,
            "erro": f"WhatsApp Cloud API retornou HTTP {response.status_code}"
                    + (f" (código Meta {code})." if isinstance(code, int) else "."),
        }
    except (RequestException, ValueError, TypeError) as exc:
        logger.warning("[WhatsApp Cloud] Envio indisponivel: %s", type(exc).__name__)
        return {
            "modo": "fallback", "sucesso": False, "link": link,
            "requires_manual_review": True,
            "aviso": "Sem confirmação da Meta. Confira o envio antes de reenviar manualmente.",
        }


def enviar_whatsapp(numero: str, mensagem: str, *, template=None) -> dict:
    if not isinstance(mensagem, str):
        return {"modo": "invalido", "sucesso": False, "link": "", "retryable": False,
                "erro": "Mensagem inválida."}
    try:
        link = _wa_me_link(numero, mensagem)
    except ValueError as exc:
        return {"modo": "invalido", "sucesso": False, "link": "", "retryable": False, "erro": str(exc)}
    if not template and (not isinstance(mensagem, str) or not mensagem.strip() or len(mensagem) > 4096):
        return {"modo": "invalido", "sucesso": False, "link": link, "retryable": False,
                "erro": "A mensagem deve conter entre 1 e 4096 caracteres."}
    if _cloud_config():
        return _send_cloud_api(numero, mensagem, link, template)
    return {
        "modo": "simulacao",
        "sucesso": False,
        "link": link,
        "aviso": "Meta WhatsApp Cloud API não configurada. Use o link para envio manual.",
    }


def status_wpp() -> dict:
    if _cloud_config():
        return {"status": "configurado", "modo": "whatsapp_cloud"}
    return {"status": "desconectado", "modo": "simulacao"}


def check_cloud_connection() -> dict:
    """Consulta somente metadados do remetente, sem enviar mensagens ou expor PII."""
    config = _cloud_config()
    if not config:
        return {"ok": False, "erro": "Configure token, phone number ID e versão da Graph API."}
    token, phone_id, version = config
    try:
        response = requests.get(
            f"{_META_GRAPH_URL}/{version}/{phone_id}",
            params={"fields": "id,quality_rating,code_verification_status"},
            headers={"Authorization": f"Bearer {token}"}, timeout=10, allow_redirects=False,
        )
        if response.status_code != 200:
            return {"ok": False, "erro": f"Consulta Meta retornou HTTP {response.status_code}."}
        payload = response.json()
        if not isinstance(payload, dict) or str(payload.get("id", "")) != phone_id:
            return {"ok": False, "erro": "Resposta Meta não corresponde ao remetente configurado."}
        return {"ok": True, "aviso": "Credencial aceita para consulta. Entrega exige homologação de template e webhook."}
    except (RequestException, ValueError, TypeError):
        return {"ok": False, "erro": "Não foi possível consultar a Meta."}


def mensagem_os_pronta(os) -> str:
    total        = float(os.valor_total or 0)
    aparelho     = f"{os.marca or ''} {os.modelo or ''}".strip() or "Aparelho"
    solucao      = os.solucao or "Reparo concluído"
    cliente_nome = os.cliente.nome if os.cliente else "Cliente"
    codigo_os = getattr(os, "codigo_os", f"{os.id:04d}")

    try:
        from app.models import Configuracao
        cfg = Configuracao.get()
    except Exception:
        cfg = None

    return (
        f"Olá, *{cliente_nome}*!\n\n"
        f"Seu aparelho está *pronto* para retirada.\n\n"
        f"OS *#{codigo_os}*\n"
        f"Aparelho: {aparelho}\n"
        f"Serviço: {solucao}\n"
        f"Total: *R$ {total:.2f}*\n\n"
        f"*{cfg.nome_empresa if cfg else 'Zokyo Platform'} — Joinville SC*\n"
        f"Seg–Sex 9h–18h | Sáb 9h–13h"
    )
