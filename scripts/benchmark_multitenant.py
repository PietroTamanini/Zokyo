#!/usr/bin/env python3
"""Fluxo de carga multiempresa em schema MySQL/MariaDB local descartável.

O comando exige URI explícita, prefixo de schema descartável e schema vazio.
Nunca usa DATABASE_URL como fallback e não cria/remove o schema do servidor.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import secrets
import statistics
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ENV_KEYS = (
    "DATABASE_URL", "SECRET_KEY", "ENCRYPTION_SALT", "BLIND_INDEX_KEY", "PYTHON_DOTENV_DISABLED",
    "SCHEDULER_ENABLED", "RATE_LIMIT_ENABLED", "REDIS_URL", "SMTP_HOST", "SMTP_PORT",
    "SMTP_STARTTLS", "SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_FROM", "WPP_SERVER_URL",
    "WHATSAPP_APP_SECRET", "WHATSAPP_WEBHOOK_VERIFY_TOKEN", "WHATSAPP_CLOUD_API_TOKEN",
    "WHATSAPP_CLOUD_API_VERSION", "WHATSAPP_CLOUD_PHONE_NUMBER_ID", "WHATSAPP_CLOUD_TEMPLATES",
    "ASAAS_API_KEY", "ASAAS_TOKEN", "ASAAS_ACCESS_TOKEN", "ASAAS_WEBHOOK_TOKEN", "BILLING_SANDBOX_SECRET",
    "S3_BUCKET", "S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY",
    "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ZONE_ID", "SENTRY_DSN", "BACKUP_ENCRYPTION_KEY",
    "BACKUP_ENCRYPTION_KEY_FILE", "ALERT_WEBHOOK_ALLOWED_HOSTS", "APP_DB_PASSWORD", "MYSQL_ROOT_PASSWORD",
    "ALERT_EMAIL", "ALERT_WEBHOOK_URL", "METRICS_TOKEN", "REPORTS_UPLOAD_FOLDER", "SITES_UPLOAD_FOLDER",
    "TENANT_BASE_DOMAIN", "TENANT_DNS_MODE", "TENANT_DNS_TARGET", "REQUIRE_ADMIN_2FA",
    "PLATFORM_ADMIN_EMAILS", "FIREBIRD_CLIENT_LIBRARY", "ZOKYO_BACKUP_UNIT", "ZOKYO_TEST_MODE",
    "AUDIT_ANCHOR_DIR", "SENTRY_TRACES_SAMPLE_RATE", "ASAAS_BASE_URL", "ASAAS_SANDBOX",
    "ASAAS_TIMEOUT", "ASAAS_USER_AGENT", "APP_DB_USER", "DB_ISOLATION_LEVEL", "DB_MAX_OVERFLOW", "DB_POOL_RECYCLE",
    "DB_POOL_SIZE", "DB_POOL_TIMEOUT", "MYSQL_DATABASE", "MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER",
    "FLASK_ENV", "LOG_DIR", "LAUDO_CONCURRENCY_RESERVATIONS", "LAUDO_CONCURRENCY_TEST_YEAR",
    "LAUDO_CONCURRENCY_WORKERS",
)


def validate_database_url(database_url: str | None, disposable_schema_prefix: str | None):
    """Return a parsed local MySQL/MariaDB URL or reject ambiguous targets."""
    from sqlalchemy.engine import make_url

    if not database_url or not database_url.strip():
        raise ValueError("--database-url é obrigatório; DATABASE_URL não é fallback")
    if not disposable_schema_prefix or not disposable_schema_prefix.startswith("zokyo_bench_"):
        raise ValueError("--disposable-schema-prefix deve começar com zokyo_bench_")
    try:
        url = make_url(database_url)
    except Exception as exc:
        raise ValueError("URI MySQL/MariaDB inválida") from exc
    if url.drivername not in {
        "mysql", "mysql+pymysql", "mysql+mysqldb",
        "mariadb", "mariadb+pymysql", "mariadb+mysqldb",
    }:
        raise ValueError("São aceitas apenas URIs MySQL/MariaDB")
    if not url.host or url.host.lower() not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Por segurança, a conexão deve apontar para MySQL/MariaDB local em loopback")
    if not url.database or not url.database.startswith(disposable_schema_prefix):
        raise ValueError("O schema precisa começar com o prefixo descartável explícito")
    suffix = url.database.removeprefix(disposable_schema_prefix)
    if len(suffix) < 8 or not suffix.replace("_", "").isalnum():
        raise ValueError("Use um prefixo zokyo_bench_ e sufixo exclusivo de pelo menos 8 caracteres")
    if not url.username or not url.password:
        raise ValueError("A URI precisa informar usuário e senha")
    if url.query:
        raise ValueError("Parâmetros extras de conexão não são aceitos")

    configured_url = os.environ.get("DATABASE_URL")
    if configured_url:
        try:
            configured = make_url(configured_url)
        except Exception:
            configured = None
        if configured and (
            configured.host == url.host
            and (configured.port or 3306) == (url.port or 3306)
            and configured.database == url.database
        ):
            raise ValueError("O alvo coincide com DATABASE_URL; escolha um schema descartável separado")
    return url


def percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) - 1) * quantile)))
    return ordered[index]


def summarize(samples: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for sample in samples:
        grouped[sample["operation"]].append(sample)
    rows = []
    for operation, items in sorted(grouped.items()):
        durations = [item["duration_ms"] for item in items]
        errors = sum(not item["ok"] for item in items)
        rows.append({
            "operation": operation,
            "requests": len(items),
            "errors": errors,
            "error_rate": errors / len(items),
            "mean_ms": statistics.fmean(durations),
            "p50_ms": percentile(durations, 0.50),
            "p95_ms": percentile(durations, 0.95),
            "max_ms": max(durations),
        })
    return rows


def _request(client, method, operation, path, *, csrf_token, json_body=None, expected_statuses=None):
    started = time.perf_counter()
    try:
        response = client.open(
            path, method=method, json=json_body,
            headers={"X-CSRFToken": csrf_token},
        )
        payload = response.get_json(silent=True)
        ok = (
            response.status_code in expected_statuses
            if expected_statuses is not None
            else 200 <= response.status_code < 300
        )
        detail = "" if ok else f"HTTP {response.status_code}"
        if not ok and isinstance(payload, dict):
            detail = str(payload.get("erro") or payload.get("message") or detail)[:200]
        return {
            "sample": {
                "operation": operation,
                "status": response.status_code,
                "duration_ms": (time.perf_counter() - started) * 1000,
                "ok": ok,
                "detail": detail,
            },
            "payload": payload,
        }
    except Exception as exc:  # Keep workers running and count each failed request.
        return {
            "sample": {
                "operation": operation,
                "status": 0,
                "duration_ms": (time.perf_counter() - started) * 1000,
                "ok": False,
                "detail": f"{type(exc).__name__}: {exc}"[:200],
            },
            "payload": None,
        }


def _login(client, user, csrf_token):
    with client.session_transaction() as state:
        state.update(
            usuario_id=user["id"], usuario_nome=user["name"], nivel="admin", perfil="admin",
            security_version=user["security_version"], _last_active=4_102_444_800,
            _csrf_token=csrf_token,
        )


def _validated_list_sample(result, operation, forbidden_names):
    payload = result["payload"]
    names = {
        str(item.get("nome", "")) for item in payload if isinstance(item, dict)
    } if isinstance(payload, list) else set()
    leaked = names & forbidden_names
    return {
        **result["sample"],
        "operation": operation,
        "ok": result["sample"]["ok"] and not leaked,
        "detail": f"Lista contém nome de outro tenant: {sorted(leaked)}" if leaked else result["sample"]["detail"],
    }


def _worker(app, user, part_id, iterations):
    client = app.test_client()
    csrf_token = secrets.token_urlsafe(32)
    _login(client, user, csrf_token)

    def request(*args, **kwargs):
        return _request(client, *args, csrf_token=csrf_token, **kwargs)
    samples = []
    foreign_customer_names = {
        f"Cliente Base {tenant_no}"
        for tenant_no in range(1, user["tenant_count"] + 1)
        if tenant_no != user["tenant"]
    }
    foreign_part_names = {
        f"Peça Base {tenant_no}"
        for tenant_no in range(1, user["tenant_count"] + 1)
        if tenant_no != user["tenant"]
    }

    for iteration in range(iterations):
        for operation, path in (
            ("page_customers", "/clientes"),
            ("page_orders", "/os"),
            ("page_stock", "/estoque"),
            ("page_finance", "/financeiro"),
            ("api_order_list", "/api/v1/os?per_page=20"),
        ):
            samples.append(request("GET", operation, path)["sample"])

        customer_list = request("GET", "api_customer_list", "/api/v1/clientes?limit=100")
        samples.append(customer_list["sample"])
        samples.append(_validated_list_sample(
            customer_list, "api_customer_list_isolated", foreign_customer_names,
        ))
        part_list = request("GET", "api_part_list", "/api/v1/produtos?limit=100")
        samples.append(part_list["sample"])
        samples.append(_validated_list_sample(part_list, "api_part_list_isolated", foreign_part_names))

        samples.append(request(
            "GET", "cross_tenant_customer_404",
            f"/api/v1/clientes/{user['foreign_customer_id']}", expected_statuses=(404,),
        )["sample"])
        samples.append(request(
            "GET", "cross_tenant_order_404",
            f"/api/v1/os/{user['foreign_order_id']}", expected_statuses=(404,),
        )["sample"])

        suffix = f"t{user['tenant']}u{user['number']}i{iteration}"
        customer_result = request("POST", "api_customer_create", "/api/v1/clientes", json_body={
            "nome": f"Carga {suffix}",
            "telefone": f"4799{(user['tenant'] * 100000 + user['number'] * 1000 + iteration):07d}",
        })
        samples.append(customer_result["sample"])
        customer = customer_result["payload"]
        customer_id = customer.get("id") if isinstance(customer, dict) else None
        if not customer_id and isinstance(customer, dict):
            customer_id = (customer.get("cliente") or {}).get("id")
        if not customer_result["sample"]["ok"] or not customer_id:
            continue

        order_result = request("POST", "api_order_create", "/api/v1/os", json_body={
            "cliente_id": customer_id, "tipo_aparelho": "Benchmark",
            "defeito_alegado": "Carga automatizada", "valor_servico": 100,
        })
        samples.append(order_result["sample"])
        order = order_result["payload"]
        order_id = order.get("id") if isinstance(order, dict) else None
        if not order_result["sample"]["ok"] or not order_id:
            continue

        samples.append(request("GET", "api_order_detail", f"/api/v1/os/{order_id}")["sample"])
        samples.append(request("PUT", "api_order_update", f"/api/v1/os/{order_id}", json_body={
            "observacoes": f"Atualização sintética {suffix}",
        })["sample"])
        service_result = request(
            "POST", "api_service_add", f"/api/v1/os/{order_id}/servicos",
            json_body={"descricao": f"Serviço {suffix}", "valor": 25, "quantidade": 1},
        )
        samples.append(service_result["sample"])
        samples.append(request("GET", "api_service_list", f"/api/v1/os/{order_id}/servicos")["sample"])

        part_result = request("POST", "api_order_part_add", f"/api/v1/os/{order_id}/pecas", json_body={
            "peca_id": part_id, "quantidade": 1, "valor_unitario": 20,
        })
        samples.append(part_result["sample"])
        if part_result["sample"]["ok"]:
            samples.append(request(
                "DELETE", "api_order_part_remove",
                f"/api/v1/os/{order_id}/pecas/{part_id}",
            )["sample"])
    return samples


def _seed(app, tenants, users_per_tenant):
    from app.extensions import db
    from app.models import Cliente, Configuracao, OrdemServico, Organization, Peca, Usuario

    users = []
    part_ids = {}
    tenant_records = []
    with app.app_context():
        for tenant_no in range(1, tenants + 1):
            organization = Organization(
                nome=f"Empresa Sintética {tenant_no}", slug=f"carga-{tenant_no}", ativo=True,
                next_os_number=2,
            )
            db.session.add(organization)
            db.session.flush()
            db.session.add(Configuracao(organization_id=organization.id, nome_empresa=organization.nome))
            base_client = Cliente(
                organization_id=organization.id, nome=f"Cliente Base {tenant_no}",
                telefone=f"4798{tenant_no:07d}",
            )
            part = Peca(
                organization_id=organization.id, nome=f"Peça Base {tenant_no}",
                quantidade=users_per_tenant * 200, custo=10, margem=30,
            )
            db.session.add_all([base_client, part])
            db.session.flush()
            part_ids[organization.id] = part.id
            primary_user = None
            for user_no in range(1, users_per_tenant + 1):
                user = Usuario(
                    organization_id=organization.id,
                    nome=f"Operador {tenant_no}-{user_no}",
                    email=f"carga-{tenant_no}-{user_no}@example.test",
                    nivel="admin", ativo=True, onboarding_completed=True,
                )
                user.set_senha("Carga!12345")
                db.session.add(user)
                db.session.flush()
                users.append({
                    "id": user.id, "name": user.nome, "tenant": tenant_no,
                    "number": user_no, "organization_id": organization.id,
                    "part_id": part.id, "security_version": user.security_version,
                })
                if primary_user is None:
                    primary_user = user
            order = OrdemServico(
                organization_id=organization.id, numero=1,
                cliente_id=base_client.id, usuario_id=primary_user.id,
                tipo_aparelho="Benchmark", defeito_alegado="Registro de isolamento", status="recepcao",
            )
            db.session.add(order)
            db.session.flush()
            tenant_records.append({
                "client_id": base_client.id, "order_id": order.id, "part_id": part.id,
            })
        for user in users:
            foreign = tenant_records[user["tenant"] % tenants]
            user.update(
                tenant_count=tenants,
                foreign_customer_id=foreign["client_id"],
                foreign_order_id=foreign["order_id"],
            )
        db.session.commit()
    return users, part_ids


def run(args):
    url = validate_database_url(args.database_url, args.disposable_schema_prefix)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = Path(args.output_dir or ROOT / "backups" / f"multitenant-benchmark-{timestamp}").resolve()
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    output_dir.chmod(0o700)

    old_environment = {key: os.environ.get(key) for key in ENV_KEYS}
    app = None
    schema_claimed = False
    samples = []
    try:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ.update({
            "DATABASE_URL": args.database_url,
            "SECRET_KEY": secrets.token_urlsafe(48),
            "PYTHON_DOTENV_DISABLED": "true",
            "SCHEDULER_ENABLED": "false", "RATE_LIMIT_ENABLED": "false", "REDIS_URL": "",
        })
        from sqlalchemy import inspect, text

        from app import create_app
        from app.extensions import db

        app = create_app("development")
        app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI=args.database_url,
            SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_size": args.concurrency, "max_overflow": 0},
            WTF_CSRF_ENABLED=False, REDIS_URL=None, SCHEDULER_ENABLED=False,
            RATE_LIMIT_ENABLED=False, ALLOW_LEGACY_SESSIONS=True,
        )
        if app.config["SQLALCHEMY_DATABASE_URI"] != args.database_url:
            raise RuntimeError("A URI efetiva diverge da URI explícita validada")

        with app.app_context():
            with db.engine.connect() as connection:
                schema = connection.execute(text("SELECT DATABASE()")).scalar_one()
                server_version = connection.execute(text("SELECT VERSION()")).scalar_one()
                if schema != url.database:
                    raise RuntimeError("O servidor conectou a um schema diferente do nome informado")
                if not any(engine in server_version.lower() for engine in ("mysql", "mariadb")):
                    raise RuntimeError("O servidor não se identificou como MySQL/MariaDB")
                inspector = inspect(connection)
                if inspector.get_table_names() or inspector.get_view_names():
                    raise RuntimeError("O schema descartável precisa estar vazio; tabelas/views existentes não serão tocadas")
            # create_all/drop_all are allowed only after explicit prefix validation and empty-schema proof.
            schema_claimed = True
            db.create_all()
            users, part_ids = _seed(app, args.tenants, args.users_per_tenant)

        with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            futures = [
                executor.submit(_worker, app, user, part_ids[user["organization_id"]], args.iterations)
                for user in users
            ]
            for future in as_completed(futures):
                samples.extend(future.result())

        rows = summarize(samples)
        result = {
            "timestamp_utc": timestamp,
            "database": {
                "engine": "MySQL/MariaDB", "host": url.host, "schema": url.database,
                "schema_prefix": args.disposable_schema_prefix, "credentials": "redacted",
            },
            "schema_cleanup": "tables dropped only from the explicitly prefixed schema after run",
            "providers": "disabled; no external requests",
            "tenants": args.tenants,
            "users_per_tenant": args.users_per_tenant,
            "concurrency": args.concurrency,
            "iterations_per_user": args.iterations,
            "simulated_users": args.tenants * args.users_per_tenant,
            "http_samples": len(samples),
            "errors": sum(not item["ok"] for item in samples),
            "operations": rows,
            "failure_samples": [
                {key: item[key] for key in ("operation", "status", "detail")}
                for item in samples if not item["ok"]
            ][:100],
        }
        json_path = output_dir / "results.json"
        csv_path = output_dir / "operations.csv"
        json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        fields = list(rows[0]) if rows else [
            "operation", "requests", "errors", "error_rate", "mean_ms", "p50_ms", "p95_ms", "max_ms",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        for path in (json_path, csv_path):
            path.chmod(0o600)
        print(json.dumps({**result, "output_dir": str(output_dir)}, ensure_ascii=False, indent=2))
        return 1 if result["errors"] else 0
    finally:
        if app is not None:
            from app.extensions import db
            with app.app_context():
                try:
                    if schema_claimed:
                        db.drop_all()
                finally:
                    db.session.remove()
                    db.engine.dispose()
        for key, value in old_environment.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenants", type=int, default=3)
    parser.add_argument("--users-per-tenant", type=int, default=2)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--disposable-schema-prefix", required=True)
    parser.add_argument("--output-dir")
    args = parser.parse_args()
    if not 2 <= args.tenants <= 20:
        parser.error("--tenants deve ficar entre 2 e 20")
    if not 1 <= args.users_per_tenant <= 20:
        parser.error("--users-per-tenant deve ficar entre 1 e 20")
    if not 1 <= args.concurrency <= 40:
        parser.error("--concurrency deve ficar entre 1 e 40")
    if not 1 <= args.iterations <= 100:
        parser.error("--iterations deve ficar entre 1 e 100")
    if args.tenants * args.users_per_tenant * args.iterations > 2000:
        parser.error("A rodada excede 2.000 ciclos sintéticos; reduza usuários ou iterações")
    try:
        raise SystemExit(run(args))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
