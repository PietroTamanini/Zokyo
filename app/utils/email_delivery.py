"""Entrega SMTP sem expor credenciais ou detalhes internos ao usuário."""
import html
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from flask import current_app

from app.utils.validators import validar_email


def _html_body(body: str) -> str:
    """Renderiza texto simples em um layout consistente e seguro para HTML."""
    escaped = html.escape(body.strip())
    escaped = re.sub(
        r"(https?://[^\s&lt;&gt;]+)",
        r'<a href="\1" style="color:#2547a5;text-decoration:underline">\1</a>',
        escaped,
    )
    paragraphs = "".join(
        f'<p style="margin:0 0 16px;line-height:1.65;color:#344054">{part.replace(chr(10), "<br>")}</p>'
        for part in re.split(r"\n\s*\n", escaped)
        if part
    )
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:32px 12px;background:#f3f5fa;font-family:Arial,Helvetica,sans-serif;color:#1d2939">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden">
    <tr><td style="padding:24px 32px;background:#20449a;color:#fff;font-size:24px;font-weight:700;letter-spacing:-.4px">Zokyo</td></tr>
    <tr><td style="padding:32px">{paragraphs}</td></tr>
    <tr><td style="padding:18px 32px;background:#f8f9fc;border-top:1px solid #eaecf0;color:#667085;font-size:12px;line-height:1.5">Mensagem automática enviada pelo Zokyo.<br>Se precisar de ajuda, fale com a equipe da sua assistência técnica.</td></tr>
  </table>
</body></html>"""


def send_email(recipient: str, subject: str, body: str) -> dict:
    if (
        not validar_email(recipient) or "\r" in recipient or "\n" in recipient
        or not isinstance(subject, str) or "\r" in subject or "\n" in subject
        or not isinstance(body, str)
    ):
        return {"sucesso": False, "modo": "validacao", "retryable": False, "erro": "Dados de e-mail inválidos."}
    recipient = recipient.strip()
    if current_app.testing:
        current_app.extensions.setdefault("email_outbox", []).append({"to": recipient, "subject": subject, "body": body, "html": _html_body(body)})
        return {"sucesso": True, "modo": "testing"}
    host = current_app.config.get("SMTP_HOST")
    sender = current_app.config.get("MAIL_FROM")
    if not host or not sender:
        return {"sucesso": False, "modo": "simulacao", "aviso": "SMTP não configurado"}
    if not validar_email(sender) or "\r" in sender or "\n" in sender:
        return {"sucesso": False, "modo": "configuracao", "retryable": False, "erro": "Remetente SMTP inválido."}
    username = current_app.config.get("SMTP_USERNAME")
    starttls = current_app.config.get("SMTP_STARTTLS", True)
    if username and not starttls:
        return {
            "sucesso": False,
            "modo": "configuracao",
            "retryable": False,
            "erro": "A autenticação SMTP exige STARTTLS.",
        }
    try:
        message = EmailMessage()
        message["Subject"] = subject[:200]
        message["From"] = formataddr((current_app.config.get("MAIL_FROM_NAME", "Zokyo"), sender.strip()))
        message["To"] = recipient
        message.set_content(body)
        message.add_alternative(_html_body(body), subtype="html")
    except (TypeError, ValueError):
        return {"sucesso": False, "modo": "validacao", "retryable": False, "erro": "Dados de e-mail inválidos."}
    try:
        with smtplib.SMTP(host, current_app.config.get("SMTP_PORT", 587), timeout=15) as smtp:
            if starttls:
                smtp.starttls(context=ssl.create_default_context())
            if username:
                smtp.login(username, current_app.config.get("SMTP_PASSWORD", ""))
            smtp.send_message(message)
        return {"sucesso": True, "modo": "smtp"}
    except (OSError, smtplib.SMTPException) as exc:
        current_app.logger.warning("Falha de entrega SMTP: %s", type(exc).__name__)
        return {"sucesso": False, "modo": "fallback", "erro": "Falha temporária de e-mail"}
