#!/usr/bin/env python3
"""Send a minimal operational email when a host backup unit fails."""
from __future__ import annotations

import argparse
import os
import re
import smtplib
import socket
import ssl
from email.message import EmailMessage
from pathlib import Path

try:
    from scripts.backup_database import load_env_file
except ModuleNotFoundError:  # direct execution from scripts/
    from backup_database import load_env_file

ALLOWED_UNITS = {
    "zokyo-backup-database.service",
    "zokyo-backup-storage.service",
    "zokyo-backup-freshness.service",
}


def send_backup_failure_alert(env_file: Path, unit_name: str, *, test_mode: bool = False) -> None:
    if unit_name not in ALLOWED_UNITS or not re.fullmatch(r"[a-z0-9-]+\.service", unit_name):
        raise ValueError("Unidade de backup inválida.")
    values = load_env_file(env_file)
    recipient = values.get("ALERT_EMAIL", "").strip()
    host = values.get("SMTP_HOST", "").strip()
    sender = values.get("MAIL_FROM", "").strip()
    username = values.get("SMTP_USERNAME", "").strip()
    password = values.get("SMTP_PASSWORD", "")
    if not recipient or not host or not sender:
        raise ValueError("Canal de alerta SMTP não está configurado.")
    try:
        port = int(values.get("SMTP_PORT", "587"))
    except ValueError as exc:
        raise ValueError("SMTP_PORT inválida.") from exc

    message = EmailMessage()
    message["Subject"] = (
        "Zokyo: teste do alerta de backup" if test_mode else "Zokyo: falha no backup automático"
    )
    message["From"] = sender
    message["To"] = recipient
    if test_mode:
        body = (
            "Este é um teste do canal de alertas de backup do Zokyo. "
            "Nenhuma falha real foi detectada.\n\n"
            f"Serviço de referência: {unit_name}\nHost: {socket.gethostname()}\n"
        )
    else:
        body = (
            "Uma rotina de backup do Zokyo falhou.\n\n"
            f"Serviço: {unit_name}\n"
            f"Host: {socket.gethostname()}\n"
            "Consulte o journal do systemd para o horário e o erro. "
            "Os backups anteriores não foram removidos por esta falha.\n"
        )
    message.set_content(body)

    starttls = values.get("SMTP_STARTTLS", "true").strip().lower() in {"1", "true", "yes", "on"}
    if not starttls:
        raise ValueError("O alerta de backup exige SMTP_STARTTLS habilitado.")
    with smtplib.SMTP(host, port, timeout=20) as client:
        client.ehlo()
        client.starttls(context=ssl.create_default_context())
        client.ehlo()
        if username:
            client.login(username, password)
        if client.send_message(message):
            raise RuntimeError("O servidor SMTP recusou parte dos destinatários do alerta de backup.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", required=True)
    parser.add_argument("--unit", default=os.environ.get("ZOKYO_BACKUP_UNIT", ""))
    parser.add_argument("--test", action="store_true", help="Envie mensagem de teste sem indicar falha real.")
    args = parser.parse_args()
    try:
        send_backup_failure_alert(Path(args.env_file), args.unit, test_mode=args.test)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Falha ao enviar alerta de backup ({type(exc).__name__}).\n")
    print("Teste do canal de alertas de backup enviado." if args.test else "Alerta de falha de backup enviado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
