"""Importação de bancos externos Firebird para o Zokyo."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from itertools import islice
from pathlib import Path
from typing import Any
from uuid import uuid4

from flask import current_app, g, has_app_context, has_request_context
from sqlalchemy import URL, MetaData, Table, create_engine, inspect, select, text

from app.extensions import db
from app.models import (
    Cliente,
    Fornecedor,
    OrdemServico,
    OSHistorico,
    Peca,
    PurchaseRequest,
    PurchaseRequestLine,
    Transacao,
    Usuario,
    proximo_numero_os,
)
from app.utils.blind_index import blind_index
from app.utils.sanitizers import sanitize_cep, sanitize_phone, sanitize_text
from app.utils.validators import validar_cnpj, validar_cpf

MAX_IMPORT_ROWS = 100_000
MAX_IMPORT_BYTES = 100 * 1024 * 1024
MAX_IMPORT_ARCHIVE_ENTRIES = 500
MAX_IMPORT_MONEY = Decimal("99999999.99")

class ExternalImportError(RuntimeError):
    """Erro amigável de importação de banco externo."""


@dataclass
class FirebirdCredentials:
    database_path: str
    user: str = "SYSDBA"
    password: str = ""
    charset: str = "WIN1252"
    source_type: str = "firebird"
    host: str = ""
    port: int | None = None
    database: str = ""
    profile: str = "auto"
    delimiter: str = ","
    sheet: str = ""


def _digits(value: Any, limit: int | None = None) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits[:limit] if limit else digits


def _json_safe(value: Any):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _to_datetime(value: Any):
    if isinstance(value, datetime):
        try:
            return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
        except (OverflowError, ValueError) as exc:
            raise ExternalImportError("Data de origem fora do intervalo suportado.") from exc
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError as exc:
            raise ExternalImportError("Data de origem inválida. Use ISO 8601, por exemplo 2026-01-31.") from exc
        return _to_datetime(parsed)
    return None


def _import_money(value):
    try:
        number = Decimal(str(value or 0))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ExternalImportError("Valor monetário de origem inválido.") from exc
    if not number.is_finite() or abs(number) > MAX_IMPORT_MONEY:
        raise ExternalImportError("Valor monetário de origem fora dos limites suportados.")
    return float(number)


def _import_quantity(value):
    try:
        number = Decimal(str(value or 0))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ExternalImportError("Quantidade de origem inválida.") from exc
    if not number.is_finite() or not 0 <= number <= 2_147_483_647 or number != number.to_integral_value():
        raise ExternalImportError("Quantidade de origem deve ser inteira e estar nos limites suportados.")
    return int(number)


def _type_name(field_type, subtype, length, precision, scale):
    names = {
        7: "SMALLINT",
        8: "INTEGER",
        10: "FLOAT",
        12: "DATE",
        13: "TIME",
        14: "CHAR",
        16: "NUMERIC" if subtype else "BIGINT",
        27: "DOUBLE",
        35: "TIMESTAMP",
        37: "VARCHAR",
        261: "BLOB",
    }
    base = names.get(field_type, f"TYPE_{field_type}")
    if base in {"CHAR", "VARCHAR"}:
        return f"{base}({length})"
    if base == "NUMERIC":
        return f"NUMERIC({precision or 18},{abs(scale or 0)})"
    if base == "BLOB":
        return f"BLOB{subtype or ''}"
    return base


class ExternalFirebirdImporter:
    def __init__(self, credentials: FirebirdCredentials):
        self.credentials = credentials
        self._driver = None

    def _tenant_query(self, model):
        query = model.query
        organization_id = getattr(self, "_organization_id", None)
        if organization_id is not None:
            query = query.filter(model.organization_id == organization_id)
        return query

    def _connect(self):
        db_path = Path(self.credentials.database_path)
        if not db_path.exists():
            raise ExternalImportError("Arquivo .fdb não encontrado no servidor.")

        errors = []

        try:
            import fdb

            kwargs = {
                "database": str(db_path),
                "user": self.credentials.user or "SYSDBA",
                "password": self.credentials.password or "",
                "charset": self.credentials.charset or "WIN1252",
            }
            fb_library = os.environ.get("FIREBIRD_CLIENT_LIBRARY", "").strip()
            if fb_library:
                kwargs["fb_library_name"] = fb_library
            self._driver = "fdb"
            return fdb.connect(**kwargs)
        except ImportError as exc:
            errors.append(f"fdb não instalado: {exc}")
        except Exception as exc:
            errors.append(str(exc))

        try:
            from firebird.driver import connect, driver_config

            fb_library = os.environ.get("FIREBIRD_CLIENT_LIBRARY", "").strip()
            if fb_library:
                driver_config.fb_client_library.value = fb_library
            self._driver = "firebird-driver"
            return connect(
                str(db_path),
                user=self.credentials.user or "SYSDBA",
                password=self.credentials.password or "",
                charset=self.credentials.charset or "WIN1252",
            )
        except ImportError as exc:
            errors.append(f"firebird-driver não instalado: {exc}")
        except Exception as exc:
            errors.append(str(exc))

        detail = " | ".join(errors) or "Cliente Firebird indisponível."
        raise ExternalImportError(
            "Não foi possível abrir o Firebird. Instale Firebird Client/Server "
            "compatível com o .fdb ou defina FIREBIRD_CLIENT_LIBRARY. Detalhe: "
            f"{detail}"
        )

    def _rows(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._connect() as con:
            cur = con.cursor()
            cur.execute(sql, params)
            columns = [desc[0].strip() for desc in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]

    def _scalar(self, sql: str, params: tuple = ()) -> Any:
        with self._connect() as con:
            cur = con.cursor()
            cur.execute(sql, params)
            row = cur.fetchone()
            return row[0] if row else None

    def test_connection(self) -> dict[str, Any]:
        with self._connect() as con:
            cur = con.cursor()
            cur.execute("""
                SELECT COUNT(*)
                FROM rdb$relations
                WHERE COALESCE(rdb$system_flag, 0) = 0
                  AND rdb$view_blr IS NULL
            """)
            table_count = cur.fetchone()[0]
        return {"success": True, "driver": self._driver, "table_count": table_count}

    def inspect_schema(self) -> dict[str, Any]:
        tables = self._rows("""
            SELECT TRIM(rdb$relation_name) AS table_name
            FROM rdb$relations
            WHERE COALESCE(rdb$system_flag, 0) = 0
              AND rdb$view_blr IS NULL
            ORDER BY rdb$relation_name
        """)
        table_names = [row["TABLE_NAME"] for row in tables]

        schema = {"table_count": len(table_names), "tables": {}}
        for table in table_names:
            cols = self._rows("""
                SELECT TRIM(rf.rdb$field_name) AS field_name,
                       f.rdb$field_type AS field_type,
                       f.rdb$field_sub_type AS field_sub_type,
                       f.rdb$field_length AS field_length,
                       f.rdb$field_precision AS field_precision,
                       f.rdb$field_scale AS field_scale,
                       COALESCE(rf.rdb$null_flag, 0) AS null_flag
                FROM rdb$relation_fields rf
                JOIN rdb$fields f ON f.rdb$field_name = rf.rdb$field_source
                WHERE rf.rdb$relation_name = ?
                ORDER BY rf.rdb$field_position
            """, (table,))
            pks = self._rows("""
                SELECT TRIM(s.rdb$field_name) AS field_name
                FROM rdb$relation_constraints rc
                JOIN rdb$index_segments s ON s.rdb$index_name = rc.rdb$index_name
                WHERE rc.rdb$relation_name = ? AND rc.rdb$constraint_type = 'PRIMARY KEY'
                ORDER BY s.rdb$field_position
            """, (table,))
            fks = self._rows("""
                SELECT TRIM(rc.rdb$constraint_name) AS constraint_name,
                       TRIM(seg.rdb$field_name) AS field_name,
                       TRIM(rc2.rdb$relation_name) AS ref_table,
                       TRIM(seg2.rdb$field_name) AS ref_field
                FROM rdb$relation_constraints rc
                JOIN rdb$ref_constraints refc ON refc.rdb$constraint_name = rc.rdb$constraint_name
                JOIN rdb$relation_constraints rc2 ON rc2.rdb$constraint_name = refc.rdb$const_name_uq
                JOIN rdb$index_segments seg ON seg.rdb$index_name = rc.rdb$index_name
                JOIN rdb$index_segments seg2 ON seg2.rdb$index_name = rc2.rdb$index_name
                    AND seg2.rdb$field_position = seg.rdb$field_position
                WHERE rc.rdb$relation_name = ? AND rc.rdb$constraint_type = 'FOREIGN KEY'
                ORDER BY rc.rdb$constraint_name, seg.rdb$field_position
            """, (table,))
            schema["tables"][table] = {
                "columns": [
                    {
                        "name": c["FIELD_NAME"],
                        "type": _type_name(
                            c["FIELD_TYPE"],
                            c["FIELD_SUB_TYPE"],
                            c["FIELD_LENGTH"],
                            c["FIELD_PRECISION"],
                            c["FIELD_SCALE"],
                        ),
                        "nullable": not bool(c["NULL_FLAG"]),
                    }
                    for c in cols
                ],
                "primary_key": [r["FIELD_NAME"] for r in pks],
                "foreign_keys": [
                    {
                        "name": r["CONSTRAINT_NAME"],
                        "field": r["FIELD_NAME"],
                        "ref_table": r["REF_TABLE"],
                        "ref_field": r["REF_FIELD"],
                    }
                    for r in fks
                ],
            }
        schema["detected_entities"] = self.detect_entities(schema)
        return schema

    def detect_entities(self, schema: dict[str, Any]) -> dict[str, Any]:
        tables = set(schema.get("tables", {}))
        return {
            "clientes": ["CLIENTE"] if "CLIENTE" in tables else [],
            "clientes_auxiliares": [t for t in ("CLIENTEENDERECO", "CONTATOSCLI", "CIDADE", "UF") if t in tables],
            "produtos": [t for t in ("PRODUTO", "PRODUTOESTOQUE", "PRODUTOPRECO", "SECAO", "UNIDADE") if t in tables],
            "fornecedores": [t for t in ("FORNECEDOR",) if t in tables],
            "ordens_servico": [t for t in ("OS_ORDEMSERVICO", "OS_STATUS", "OS_TECNICO", "OS_PRODSERV") if t in tables],
            "laudos_historicos": [t for t in ("OS_LAUDO",) if t in tables],
            "financeiro": [t for t in ("CONTARECEBER", "CONTAPAGAR") if t in tables],
            "vendas": [t for t in ("MOVENDA",) if t in tables],
            "compras": [t for t in ("MOVENTRADA", "MOVENTRADAPROD") if t in tables],
            "compatibilidade": {
                "firebird_assistencia": bool({"CLIENTE", "PRODUTO", "OS_ORDEMSERVICO"} & tables),
                "assistencia_mysql": bool({"clientes", "produtos", "os", "lancamentos"} & tables),
                "ordesk_like": bool({"customers", "orders", "services", "products"} & tables),
                "csv_generico": False,
            },
        }

    def _split_address(self, endereco):
        text = sanitize_text(endereco, max_length=300)
        if not text:
            return None, None, None
        match = re.match(r"^(.*?)[,\s]+(\d+[A-Za-z0-9\-\/]*)$", text)
        if match and len(match.group(1).strip()) >= 3:
            return match.group(1).strip(), match.group(2).strip(), None
        return text, None, "Número da casa não separado com segurança."

    def _map_cliente(self, row):
        cpf = _digits(row.get("CPF"), 11)
        cnpj = _digits(row.get("CNPJ"), 14)
        if cpf and not validar_cpf(cpf):
            cpf = ""
        if cnpj and not validar_cnpj(cnpj):
            cnpj = ""
        endereco, numero, warning = self._split_address(row.get("ENDERECO"))
        return {
            "source_id": str(row.get("CODCLI") or "").strip(),
            "nome": sanitize_text(row.get("NOMECLI"), max_length=150),
            "cpf": cpf or None,
            "cnpj": cnpj or None,
            "telefone": sanitize_phone(row.get("TELEFONE")) or None,
            "email": sanitize_text(row.get("EMAIL"), max_length=254) or None,
            "cep": sanitize_cep(row.get("CEP")) or None,
            "endereco": endereco,
            "numero_casa": numero,
            "cidade": sanitize_text(row.get("CIDADE"), max_length=100) or None,
            "uf": sanitize_text(row.get("ESTADO"), max_length=2).upper() or None,
            "warning": warning,
        }

    def _cliente_duplicate(self, item):
        if item.get("cpf"):
            found = self._tenant_query(Cliente).filter_by(cpf_bidx=blind_index(item["cpf"], "cpf")).first()
            if found:
                return found, "CPF já existe"
        if item.get("cnpj"):
            found = self._tenant_query(Cliente).filter_by(cnpj_bidx=blind_index(item["cnpj"], "cnpj")).first()
            if found:
                return found, "CNPJ já existe"
        if item.get("nome") and item.get("telefone"):
            found = self._tenant_query(Cliente).filter_by(nome=item["nome"], telefone=item["telefone"]).first()
            if found:
                return found, "nome + telefone já existem"
        if item.get("nome") and item.get("endereco"):
            candidates = self._tenant_query(Cliente).filter(
                db.func.lower(Cliente.nome) == item["nome"].lower(),
            ).all()
            for candidate in candidates:
                if (candidate.endereco or "").lower() == item["endereco"].lower():
                    return candidate, "nome + endereço já existem"
        if item.get("nome") and not any(item.get(key) for key in ("cpf", "cnpj", "telefone", "endereco")):
            found = self._tenant_query(Cliente).filter(db.func.lower(Cliente.nome) == item["nome"].lower()).first()
            if found:
                return found, "nome já existe"
        return None, None

    def _cliente_rows(self):
        return self._rows("""
            SELECT CODCLI, NOMECLI, CPF, CNPJ, TELEFONE, EMAIL, CEP, ENDERECO, CIDADE, ESTADO
            FROM CLIENTE
            ORDER BY CODCLI
        """)

    def _produto_rows(self):
        return self._rows("""
            SELECT p.CODPROD, p.CODFORN, p.CODIGO, p.NOMEPROD, p.UNIDADE, p.PRECUSTO, p.OBS, p.FLAGINATIVO,
                   s.NOMESECAO AS CATEGORIA,
                   COALESCE((SELECT SUM(pe.ESTATU) FROM PRODUTOESTOQUE pe WHERE pe.CODPROD = p.CODPROD), 0) AS QUANTIDADE,
                   (SELECT MAX(pp.PRECO) FROM PRODUTOPRECO pp WHERE pp.CODPROD = p.CODPROD) AS PRECO
            FROM PRODUTO p
            LEFT JOIN SECAO s ON s.CODSEC = p.CODSEC
            ORDER BY p.CODPROD
        """)

    def _fornecedor_rows(self):
        return self._rows("""
            SELECT CODFORN, NOMEFORN, CNPJ, TELEFONE, EMAIL, CEP, ENDERECO, CIDADE
            FROM FORNECEDOR
            ORDER BY CODFORN
        """)

    def _map_fornecedor(self, row):
        cnpj = _digits(row.get("CNPJ"), 14)
        if cnpj and not validar_cnpj(cnpj):
            cnpj = ""
        return {
            "source_id": str(row.get("CODFORN") or "").strip(),
            "nome": sanitize_text(row.get("NOMEFORN"), max_length=200),
            "cnpj": cnpj or None,
            "telefone": sanitize_phone(row.get("TELEFONE")) or None,
            "email": sanitize_text(row.get("EMAIL"), max_length=254) or None,
            "cep": sanitize_cep(row.get("CEP")) or None,
            "endereco": sanitize_text(row.get("ENDERECO"), max_length=300) or None,
            "cidade": sanitize_text(row.get("CIDADE"), max_length=100) or None,
        }

    def _fornecedor_duplicate(self, item):
        if item.get("cnpj"):
            found = self._tenant_query(Fornecedor).filter_by(cnpj_bidx=blind_index(item["cnpj"], "cnpj")).first()
            if found:
                return found, "CNPJ já existe"
        if item.get("nome") and item.get("telefone"):
            found = self._tenant_query(Fornecedor).filter_by(nome=item["nome"], telefone=item["telefone"]).first()
            if found:
                return found, "nome + telefone já existem"
        if item.get("nome"):
            found = self._tenant_query(Fornecedor).filter(db.func.lower(Fornecedor.nome) == item["nome"].lower()).first()
            if found:
                return found, "nome já existe"
        return None, None

    def _map_produto(self, row):
        custo = _import_money(row.get("PRECUSTO"))
        preco = _import_money(row.get("PRECO"))
        margem = round(((preco - custo) / custo) * 100, 2) if custo > 0 and preco > 0 else 0
        if not Decimal(str(margem)).is_finite() or abs(margem) > 99_999.99:
            raise ExternalImportError("Margem calculada fora do limite suportado pelo estoque.")
        return {
            "source_id": str(row.get("CODPROD") or "").strip(),
            "source_fornecedor_id": str(row.get("CODFORN") or "").strip(),
            "codigo": sanitize_text(row.get("CODIGO"), max_length=100) or None,
            "nome": sanitize_text(row.get("NOMEPROD"), max_length=200),
            "categoria": sanitize_text(row.get("CATEGORIA"), max_length=100) or None,
            "quantidade": _import_quantity(row.get("QUANTIDADE")),
            "custo": custo,
            "margem": margem,
            "ativo": str(row.get("FLAGINATIVO") or "N").strip().upper() != "Y",
            "ignored": {
                "UNIDADE": row.get("UNIDADE"),
                "OBS": bool(row.get("OBS")),
            },
        }

    def _produto_duplicate(self, item):
        if item.get("codigo"):
            found = self._tenant_query(Peca).filter_by(codigo=item["codigo"]).first()
            if found:
                return found, "código já existe"
        found = self._tenant_query(Peca).filter_by(nome=item["nome"]).first() if item.get("nome") else None
        if found:
            return found, "nome já existe"
        return None, None

    def _os_rows(self):
        return self._rows("""
            SELECT os.CODOS, os.NUMOS, os.CODCLI, os.EQUIPAMENTO, os.IDENTIFICADOR, os.MARCAMODELO,
                   os.TIPO, os.OCORRENCIA, os.OBS, os.SOLUCAO, os.DATA, os.DATSAI,
                   os.GARANTIA, os.CODSTATUS, os.CODTEC, os.STATUS AS STATUS_CODIGO,
                   st.STATUS AS STATUS_NOME,
                   tec.TECNICO AS TECNICO_NOME,
                   COALESCE((SELECT SUM(ps.VALORTOTAL) FROM OS_PRODSERV ps WHERE ps.CODOS = os.CODOS), 0) AS VALOR
            FROM OS_ORDEMSERVICO os
            LEFT JOIN OS_STATUS st ON st.CODSTATUS = os.CODSTATUS
            LEFT JOIN OS_TECNICO tec ON tec.CODTEC = os.CODTEC
            ORDER BY os.CODOS
        """)

    def _laudo_rows(self):
        return self._rows("""
            SELECT l.CODOS, l.CODLAUDO, l.DATA, l.LAUDO,
                   tec.TECNICO AS TECNICO_NOME
            FROM OS_LAUDO l
            LEFT JOIN OS_TECNICO tec ON tec.CODTEC = l.CODTEC
            ORDER BY l.CODOS, l.DATA, l.CODLAUDO
        """)

    def _laudos_by_os(self):
        grouped = {}
        try:
            rows = self._laudo_rows()
        except Exception as exc:
            raise ExternalImportError("Não foi possível ler os laudos históricos; importação interrompida.") from exc
        for row in rows:
            text = row.get("LAUDO")
            if isinstance(text, bytes):
                charset = (self.credentials.charset or "WIN1252").strip()
                if charset.upper() == "WIN1252":
                    charset = "cp1252"
                try:
                    text = text.decode(charset)
                except (LookupError, UnicodeDecodeError) as exc:
                    raise ExternalImportError("Um laudo histórico não pôde ser decodificado com o charset informado.") from exc
            body = sanitize_text(text, max_length=32765)
            if not body:
                continue
            date_label = _to_datetime(row.get("DATA"))
            header = "Laudo histórico CPlus"
            if date_label:
                header += f" — {date_label:%d/%m/%Y %H:%M}"
            technician = sanitize_text(row.get("TECNICO_NOME"), max_length=120)
            if technician:
                header += f" — Técnico: {technician}"
            grouped.setdefault(str(row.get("CODOS") or "").strip(), []).append(f"{header}\n{body}")
        return grouped

    def _os_item_rows(self):
        return self._rows("""
            SELECT ps.CODOS, ps.CODPROD, ps.QUANTIDADE, ps.TIPO, ps.VALORUNITARIO,
                   ps.VALORTOTAL, ps.COMPLEMENTO, p.NOMEPROD
            FROM OS_PRODSERV ps
            LEFT JOIN PRODUTO p ON p.CODPROD = ps.CODPROD
            ORDER BY ps.CODOS, ps.CODPRODSERV
        """)

    def _items_by_os(self):
        grouped = {}
        try:
            rows = self._os_item_rows()
        except Exception as exc:
            raise ExternalImportError("Não foi possível ler os itens da OS; importação interrompida.") from exc
        for row in rows:
            grouped.setdefault(str(row.get("CODOS") or "").strip(), []).append(row)
        return grouped

    def _status_zokyo(self, status_nome):
        s = sanitize_text(status_nome, max_length=60).lower()
        if "pronto" in s and "retir" in s:
            return "pronto"
        if any(k in s for k in ("entreg", "finaliz", "devolv", "retir")):
            return "entregue"
        if "pronto" in s:
            return "pronto"
        if "reprov" in s or "sem conserto" in s or "descartad" in s:
            return "cancelado"
        if "aprovado" in s:
            return "em_reparo"
        if "aprova" in s or "orc" in s:
            return "aguardando_aprovacao"
        if any(k in s for k in ("reparo", "manut", "montag", "peça", "peca", "coleta")):
            return "em_reparo"
        if "avalia" in s or "teste" in s or "anal" in s:
            return "em_analise"
        return "recepcao"

    def _split_marca_modelo(self, value):
        text = sanitize_text(value, max_length=100)
        if not text:
            return None, None
        parts = re.split(r"\s*/\s*|\s+-\s+", text, maxsplit=1)
        if len(parts) == 2:
            return parts[0][:100] or None, parts[1][:100] or None
        return None, text[:100]

    def _map_os(self, row, cliente_by_source):
        marca, modelo = self._split_marca_modelo(row.get("MARCAMODELO"))
        cliente = cliente_by_source.get(str(row.get("CODCLI") or "").strip())
        return {
            "source_id": str(row.get("CODOS") or "").strip(),
            "numero": int(row.get("NUMOS") or 0) or None,
            "cliente": cliente,
            "cliente_source_id": str(row.get("CODCLI") or "").strip(),
            "tipo_aparelho": sanitize_text(row.get("EQUIPAMENTO") or row.get("TIPO"), max_length=100) or None,
            "marca": marca,
            "modelo": modelo,
            "numero_serie": sanitize_text(row.get("IDENTIFICADOR"), max_length=100) or None,
            "defeito_alegado": sanitize_text(row.get("OCORRENCIA"), max_length=5000) or None,
            "solucao": sanitize_text(row.get("SOLUCAO"), max_length=5000) or None,
            "observacoes": sanitize_text(row.get("OBS"), max_length=5000) or None,
            "status_origem": (
                sanitize_text(row.get("STATUS_NOME"), max_length=60)
                or (f"código {sanitize_text(row.get('STATUS_CODIGO'), max_length=12)} sem rótulo" if row.get("STATUS_CODIGO") is not None else None)
            ),
            "status": self._status_zokyo(row.get("STATUS_NOME")),
            "data_entrada": _to_datetime(row.get("DATA")),
            "data_saida": _to_datetime(row.get("DATSAI")),
            "valor_servico": _import_money(row.get("VALOR")),
            "garantia_dias": int(row["GARANTIA"]) if row.get("GARANTIA") not in (None, "") else 90,
            "tecnico_nome": sanitize_text(row.get("TECNICO_NOME"), max_length=120) or None,
        }

    def _os_duplicate(self, item):
        if not item.get("cliente"):
            return None, "cliente ausente"
        if item.get("numero"):
            found = self._tenant_query(OrdemServico).filter_by(numero=item["numero"]).filter(
                OrdemServico.deletado_em.is_(None)
            ).first()
            if found:
                return found, "número de OS já existe"
        q = self._tenant_query(OrdemServico).filter_by(cliente_id=item["cliente"].id).filter(
            OrdemServico.deletado_em.is_(None)
        )
        if item.get("data_entrada"):
            q = q.filter(OrdemServico.data_entrada == item["data_entrada"])
        if item.get("tipo_aparelho"):
            q = q.filter(OrdemServico.tipo_aparelho == item["tipo_aparelho"])
        if item.get("defeito_alegado"):
            q = q.filter(OrdemServico.defeito_alegado == item["defeito_alegado"])
        found = q.first()
        if found:
            return found, "OS semelhante já existe"
        return None, None

    def _contapagar_rows(self):
        return self._rows("""
            SELECT CODCP, CREDOR, VALOR, DATENTR, DATVENC, ORIGEM, LOCAL, OBS,
                   FLAGPAGO, DATPAG, VALORPG
            FROM CONTAPAGAR
            ORDER BY CODCP
        """)

    def _contareceber_rows(self):
        return self._rows("""
            SELECT CODCR, CODCLI, DEVEDOR, VALOR, DATENTR, DATVENC, ORIGEM, LOCAL, OBS,
                   FLAGPAGO, DATPAG, VALORPG
            FROM CONTARECEBER
            ORDER BY CODCR
        """)

    def _sale_rows(self):
        return self._rows("""
            SELECT m.CODMOVENDA, m.DATA, m.VALORTOTALNOTA,
                   COALESCE((SELECT SUM(cx.VALOR) FROM CAIXA cx WHERE cx.CODMOVENDA = m.CODMOVENDA), 0) AS VALOR_RECEBIDO,
                   fp.DESCRICAO AS FORMA_PAGAMENTO,
                   (SELECT FIRST 1 os.CODOS FROM OS_ORDEMSERVICO os WHERE os.CODMOVENDA = m.CODMOVENDA) AS CODOS,
                   m.FLAGCANCELADA
            FROM MOVENDA m
            LEFT JOIN FORMAPAG fp ON fp.CODFP = m.CODFP
            WHERE COALESCE(m.FLAGVENDA, 'Y') = 'Y'
            ORDER BY m.CODMOVENDA
        """)

    def _purchase_rows(self):
        return self._rows("""
            SELECT m.CODMOVENTR, m.CODFORN, m.DATA, m.VALORTOTALNOTA,
                   m.OBS, m.FLAGCANCELADA
            FROM MOVENTRADA m
            ORDER BY m.CODMOVENTR
        """)

    def _purchase_item_rows(self):
        return self._rows("""
            SELECT i.CODMOVENTR, i.CODPROD, i.QUANTIDADE, i.VALORUNITARIO,
                   i.VALORTOTAL, i.COMPLEMENTO, p.NOMEPROD
            FROM MOVENTRADAPROD i
            LEFT JOIN PRODUTO p ON p.CODPROD = i.CODPROD
            ORDER BY i.CODMOVENTR, i.CODMOVEPROD
        """)

    def _purchase_items_by_id(self):
        grouped = {}
        try:
            rows = self._purchase_item_rows()
        except Exception as exc:
            raise ExternalImportError("Não foi possível ler os itens de compras históricas; importação interrompida.") from exc
        for row in rows:
            grouped.setdefault(str(row.get("CODMOVENTR") or "").strip(), []).append(row)
        return grouped

    def _map_purchase(self, row):
        source_id = str(row.get("CODMOVENTR") or "").strip()
        try:
            date_label = _to_datetime(row.get("DATA"))
            total = _import_money(row.get("VALORTOTALNOTA"))
        except ExternalImportError as exc:
            raise ExternalImportError("Data ou valor de compra histórica inválido.") from exc
        if total < 0:
            raise ExternalImportError("Valor de compra histórica não pode ser negativo.")
        if not date_label:
            raise ExternalImportError("Compra histórica sem data de entrada.")
        cancelled = str(row.get("FLAGCANCELADA") or "N").strip().upper() in {"Y", "S", "1", "TRUE"}
        marker = f"Importado do CPlus (entrada #{source_id})"
        note = marker
        source_note = sanitize_text(row.get("OBS"), max_length=200)
        if source_note:
            note = f"{note}: {source_note}"[:300]
        return {
            "source_id": source_id,
            "source_supplier_id": str(row.get("CODFORN") or "").strip(),
            "data": date_label,
            "valor": total,
            "status": "rejected" if cancelled else "received",
            "marker": marker,
            "notes": note,
        }

    def _purchase_duplicate(self, item):
        query = self._tenant_query(PurchaseRequest)
        if self.credentials.source_type != "firebird":
            return query.filter_by(notes=item["notes"]).first()
        marker = item["marker"]
        return query.filter(db.or_(
            PurchaseRequest.notes == marker,
            PurchaseRequest.notes.startswith(f"{marker}: ", autoescape=True),
        )).first()

    def _map_financeiro(self, row, tipo: str):
        paid = str(row.get("FLAGPAGO") or "").strip().upper() == "Y"
        source_id = str(row.get("CODCP") or row.get("CODCR") or "").strip()
        descricao = sanitize_text(row.get("ORIGEM") or row.get("CREDOR") or row.get("DEVEDOR"), max_length=240)
        if not descricao:
            descricao = f"Lançamento importado #{source_id}"
        original = _import_money(row.get("VALOR"))
        paid_amount = _import_money(row.get("VALORPG"))
        if 0 < paid_amount < original:
            descricao = f"{descricao} [pago parcialmente: {paid_amount:.2f} de {original:.2f}]"
        return {
            "source_id": source_id,
            "tipo": tipo,
            "categoria": "fornecedor" if tipo == "despesa" else "servico",
            "descricao": f"{descricao} [origem externa {source_id}]",
            "valor": original,
            "forma_pagamento": sanitize_text(row.get("LOCAL"), max_length=50) or None,
            "status": "pago" if paid else "pendente",
            "data_vencimento": _to_datetime(row.get("DATVENC") or row.get("DATENTR")),
            "data_pagamento": _to_datetime(row.get("DATPAG")) if paid or paid_amount > 0 else None,
        }

    def _map_sale(self, row):
        source_id = str(row.get("CODMOVENDA") or "").strip()
        total = _import_money(row.get("VALORTOTALNOTA"))
        received = _import_money(row.get("VALOR_RECEBIDO"))
        cancelled = str(row.get("FLAGCANCELADA") or "N").strip().upper() in {"Y", "S", "1", "TRUE"}
        marker = f"Venda CPlus #{source_id}"
        description = marker
        if 0 < received < total:
            description += f" [recebido parcialmente: {received:.2f} de {total:.2f}]"
        if received > total:
            description += f" [recebido informado: {received:.2f}; total da venda: {total:.2f}]"
        return {
            "source_id": source_id,
            "os_source_id": str(row.get("CODOS") or "").strip(),
            "marker": marker,
            "tipo": "receita",
            "categoria": "servico" if row.get("CODOS") else "peca",
            "descricao": description,
            "valor": total,
            "forma_pagamento": sanitize_text(row.get("FORMA_PAGAMENTO"), max_length=50) or None,
            "status": "cancelado" if cancelled else ("pago" if received >= total else "pendente"),
            "data_vencimento": _to_datetime(row.get("DATA")),
            "data_pagamento": _to_datetime(row.get("DATA")) if received > 0 and not cancelled else None,
        }

    def _transacao_duplicate(self, item):
        query = self._tenant_query(Transacao).filter_by(tipo=item["tipo"])
        if self.credentials.source_type == "firebird" and item["source_id"]:
            marker = f" [origem externa {item['source_id']}]"
            return query.filter(Transacao.descricao.endswith(marker, autoescape=True)).first()
        return query.filter_by(
            descricao=item["descricao"],
            valor=Decimal(str(item["valor"])),
            data_vencimento=item["data_vencimento"],
        ).first()

    def _sale_duplicate(self, item):
        if self.credentials.source_type != "firebird" or not item["source_id"]:
            return self._transacao_duplicate(item)
        marker = item["marker"]
        return self._tenant_query(Transacao).filter_by(tipo="receita").filter(db.or_(
            Transacao.descricao == marker,
            Transacao.descricao.startswith(f"{marker} [", autoescape=True),
        )).first()

    def preview(self) -> dict[str, Any]:
        schema = self.inspect_schema()
        tables = set(schema["tables"])
        selected = []
        laudos_by_os = {}
        invalid = {"clientes": [], "fornecedores": [], "produtos": [], "ordens_servico": [], "financeiro": [], "vendas": [], "compras": []}
        duplicates = {"clientes": [], "fornecedores": [], "produtos": [], "ordens_servico": [], "financeiro": [], "vendas": [], "compras": []}
        examples = {"clientes": [], "fornecedores": [], "produtos": [], "ordens_servico": [], "financeiro": [], "vendas": [], "compras": []}

        if "CLIENTE" in tables:
            selected.append("CLIENTE")
            for row in self._cliente_rows():
                item = self._map_cliente(row)
                if not item["nome"]:
                    invalid["clientes"].append({"source_id": item["source_id"], "reason": "nome vazio"})
                    continue
                dup, reason = self._cliente_duplicate(item)
                if dup:
                    duplicates["clientes"].append({"source_id": item["source_id"], "reason": reason, "zokyo_id": dup.id})
                if len(examples["clientes"]) < 10:
                    examples["clientes"].append(item)

        if "PRODUTO" in tables:
            selected.extend([t for t in ("PRODUTO", "PRODUTOESTOQUE", "PRODUTOPRECO", "SECAO") if t in tables])
            for row in self._produto_rows():
                item = self._map_produto(row)
                if not item["nome"]:
                    invalid["produtos"].append({"source_id": item["source_id"], "reason": "nome vazio"})
                    continue
                dup, reason = self._produto_duplicate(item)
                if dup:
                    duplicates["produtos"].append({"source_id": item["source_id"], "reason": reason, "zokyo_id": dup.id})
                if len(examples["produtos"]) < 10:
                    examples["produtos"].append(item)

        if "FORNECEDOR" in tables:
            selected.append("FORNECEDOR")
            invalid["fornecedores"] = []
            duplicates["fornecedores"] = []
            examples["fornecedores"] = []
            for row in self._fornecedor_rows():
                item = self._map_fornecedor(row)
                if not item["nome"]:
                    invalid["fornecedores"].append({"source_id": item["source_id"], "reason": "nome vazio"})
                    continue
                dup, reason = self._fornecedor_duplicate(item)
                if dup:
                    duplicates["fornecedores"].append({"source_id": item["source_id"], "reason": reason, "zokyo_id": dup.id})
                if len(examples["fornecedores"]) < 10:
                    examples["fornecedores"].append(item)

        if "OS_ORDEMSERVICO" in tables:
            selected.extend([t for t in ("OS_ORDEMSERVICO", "OS_STATUS", "OS_TECNICO", "OS_PRODSERV", "OS_LAUDO") if t in tables])
            laudos_by_os = self._laudos_by_os() if "OS_LAUDO" in tables else {}
            cliente_by_source = {}
            cliente_name_by_source = {}
            cliente_sources = set()
            for row in self._cliente_rows() if "CLIENTE" in tables else []:
                item = self._map_cliente(row)
                if item.get("nome"):
                    cliente_sources.add(item["source_id"])
                    cliente_name_by_source[item["source_id"]] = item["nome"]
                dup, _ = self._cliente_duplicate(item)
                if dup:
                    cliente_by_source[item["source_id"]] = dup
            for row in self._os_rows():
                item = self._map_os(row, cliente_by_source)
                historical_reports = laudos_by_os.get(item["source_id"], [])
                if historical_reports:
                    report_text = "\n\n".join(historical_reports)
                    item["solucao"] = "\n\n".join(part for part in (item["solucao"], "Histórico importado (sem verificação de assinatura):\n" + report_text) if part)
                if item.get("status_origem"):
                    item["observacoes"] = "\n".join(part for part in (item["observacoes"], f"Status original CPlus: {item['status_origem']}") if part)
                if item["cliente_source_id"] not in cliente_sources:
                    invalid["ordens_servico"].append({"source_id": item["source_id"], "reason": "cliente externo ausente ou sem nome"})
                elif item.get("cliente"):
                    dup, reason = self._os_duplicate(item)
                    if dup:
                        duplicates["ordens_servico"].append({"source_id": item["source_id"], "reason": reason, "zokyo_id": dup.id})
                if len(examples["ordens_servico"]) < 10:
                    copy = dict(item)
                    copy["cliente"] = item["cliente"].id if item.get("cliente") else None
                    copy["cliente_previsto"] = cliente_name_by_source.get(item["cliente_source_id"])
                    examples["ordens_servico"].append(copy)

        if "CONTAPAGAR" in tables:
            selected.append("CONTAPAGAR")
            for row in self._contapagar_rows():
                item = self._map_financeiro(row, "despesa")
                if item["valor"] <= 0:
                    invalid["financeiro"].append({"source_id": item["source_id"], "reason": "valor vazio ou zerado"})
                    continue
                if self._transacao_duplicate(item):
                    duplicates["financeiro"].append({"source_id": item["source_id"], "reason": "lançamento semelhante já existe"})
                if len(examples["financeiro"]) < 10:
                    examples["financeiro"].append(item)

        if "CONTARECEBER" in tables:
            selected.append("CONTARECEBER")
            for row in self._contareceber_rows():
                item = self._map_financeiro(row, "receita")
                if item["valor"] <= 0:
                    invalid["financeiro"].append({"source_id": item["source_id"], "reason": "valor vazio ou zerado"})
                    continue
                if self._transacao_duplicate(item):
                    duplicates["financeiro"].append({"source_id": item["source_id"], "reason": "lançamento semelhante já existe"})
                if len(examples["financeiro"]) < 10:
                    examples["financeiro"].append(item)

        if "MOVENDA" in tables:
            selected.extend([t for t in ("MOVENDA", "CAIXA", "FORMAPAG") if t in tables])
            for row in self._sale_rows():
                try:
                    item = self._map_sale(row)
                except ExternalImportError as exc:
                    invalid["vendas"].append({"source_id": str(row.get("CODMOVENDA") or "").strip(), "reason": str(exc)})
                    continue
                if item["valor"] <= 0:
                    invalid["vendas"].append({"source_id": item["source_id"], "reason": "valor vazio ou zerado"})
                    continue
                if self._sale_duplicate(item):
                    duplicates["vendas"].append({"source_id": item["source_id"], "reason": "venda já existe"})
                if len(examples["vendas"]) < 10:
                    examples["vendas"].append({key: value for key, value in item.items() if key != "marker"})

        if "MOVENTRADA" in tables:
            selected.extend([t for t in ("MOVENTRADA", "MOVENTRADAPROD") if t in tables])
            purchase_items = self._purchase_items_by_id() if "MOVENTRADAPROD" in tables else {}
            supplier_sources = {str(row.get("CODFORN") or "").strip() for row in self._fornecedor_rows()}
            for row in self._purchase_rows():
                try:
                    item = self._map_purchase(row)
                except ExternalImportError as exc:
                    invalid["compras"].append({"source_id": str(row.get("CODMOVENTR") or "").strip(), "reason": str(exc)})
                    continue
                if item["source_supplier_id"] not in supplier_sources:
                    invalid["compras"].append({"source_id": item["source_id"], "reason": "fornecedor externo ausente"})
                if not purchase_items.get(item["source_id"]):
                    invalid["compras"].append({"source_id": item["source_id"], "reason": "compra sem itens"})
                if self._purchase_duplicate(item):
                    duplicates["compras"].append({"source_id": item["source_id"], "reason": "entrada de compra já existe"})
                if len(examples["compras"]) < 10:
                    examples["compras"].append({
                        "source_id": item["source_id"], "supplier_source_id": item["source_supplier_id"],
                        "data": item["data"], "valor": item["valor"], "itens": len(purchase_items.get(item["source_id"], [])),
                        "status": item["status"],
                    })

        return {
            "success": True,
            "dry_run": True,
            "connection": self.test_connection(),
            "schema": schema,
            "selected_tables": sorted(set(selected)),
            "counts": {
                "clientes": self._scalar("SELECT COUNT(*) FROM CLIENTE") if "CLIENTE" in tables else 0,
                "produtos": self._scalar("SELECT COUNT(*) FROM PRODUTO") if "PRODUTO" in tables else 0,
                "ordens_servico": self._scalar("SELECT COUNT(*) FROM OS_ORDEMSERVICO") if "OS_ORDEMSERVICO" in tables else 0,
                "financeiro": (
                    (self._scalar("SELECT COUNT(*) FROM CONTAPAGAR") if "CONTAPAGAR" in tables else 0)
                    + (self._scalar("SELECT COUNT(*) FROM CONTARECEBER") if "CONTARECEBER" in tables else 0)
                ),
                "vendas": self._scalar("SELECT COUNT(*) FROM MOVENDA") if "MOVENDA" in tables else 0,
                "compras": self._scalar("SELECT COUNT(*) FROM MOVENTRADA") if "MOVENTRADA" in tables else 0,
                "itens_compra": self._scalar("SELECT COUNT(*) FROM MOVENTRADAPROD") if "MOVENTRADAPROD" in tables else 0,
                "fornecedores": self._scalar("SELECT COUNT(*) FROM FORNECEDOR") if "FORNECEDOR" in tables else 0,
                "laudos_historicos": sum(len(rows) for rows in laudos_by_os.values()),
                "laudos_vazios": max(
                    0,
                    (self._scalar("SELECT COUNT(*) FROM OS_LAUDO") if "OS_LAUDO" in tables else 0)
                    - sum(len(rows) for rows in laudos_by_os.values()),
                ),
            },
            "mapped_fields": self.mapping_report(),
            "ignored_fields": self.ignored_fields_report(),
            "invalid_records": invalid,
            "probable_duplicates": duplicates,
            "examples": examples,
            "manual_confirmation": self.manual_confirmation_report(),
        }

    def commit(self, admin_user: str | None = None, admin_user_id: int | None = None) -> dict[str, Any]:
        if not admin_user_id:
            raise ExternalImportError("Usuário admin da sessão não identificado.")
        organization_id = getattr(g, "organization_id", None) if has_request_context() else None
        if not organization_id:
            admin_user_obj = db.session.get(
                Usuario, admin_user_id, execution_options={"include_all_tenants": True}
            )
            organization_id = admin_user_obj.organization_id if admin_user_obj else None
        if not organization_id:
            raise ExternalImportError("Organização do usuário admin não identificada.")
        self._organization_id = organization_id
        preview = self.preview()
        tables = set(preview.get("schema", {}).get("tables", {}))
        created = {"clientes": 0, "fornecedores": 0, "produtos": 0, "ordens_servico": 0, "financeiro": 0, "vendas": 0, "compras": 0, "linhas_compra": 0, "itens_os": 0, "laudos_historicos": 0}
        skipped = {"clientes": 0, "fornecedores": 0, "produtos": 0, "ordens_servico": 0, "financeiro": 0, "vendas": 0, "compras": 0, "linhas_compra": 0, "itens_os": 0, "laudos_historicos": 0}
        errors = []
        cliente_by_source = {}
        fornecedor_by_source = {}
        produto_by_source = {}
        os_by_source = {}
        items_by_os = self._items_by_os() if "OS_PRODSERV" in tables else {}
        laudos_by_os = self._laudos_by_os() if "OS_LAUDO" in tables else {}
        purchase_items_by_id = self._purchase_items_by_id() if "MOVENTRADAPROD" in tables else {}

        try:
            for row in self._cliente_rows() if "CLIENTE" in tables else []:
                item = self._map_cliente(row)
                if not item["nome"]:
                    skipped["clientes"] += 1
                    continue
                dup, _ = self._cliente_duplicate(item)
                if dup:
                    cliente_by_source[item["source_id"]] = dup
                    skipped["clientes"] += 1
                    continue
                cliente = Cliente(
                    organization_id=organization_id,
                    nome=item["nome"],
                    cpf=item["cpf"],
                    cnpj=item["cnpj"],
                    telefone=item["telefone"],
                    email=item["email"],
                    cep=item["cep"],
                    endereco=item["endereco"],
                    numero_casa=item["numero_casa"],
                    cidade=item["cidade"],
                    uf=item["uf"],
                )
                db.session.add(cliente)
                db.session.flush()
                cliente_by_source[item["source_id"]] = cliente
                created["clientes"] += 1

            for row in self._fornecedor_rows() if "FORNECEDOR" in tables else []:
                item = self._map_fornecedor(row)
                if not item["nome"]:
                    skipped["fornecedores"] += 1
                    continue
                dup, _ = self._fornecedor_duplicate(item)
                if dup:
                    fornecedor_by_source[item["source_id"]] = dup
                    skipped["fornecedores"] += 1
                    continue
                fornecedor = Fornecedor(
                    organization_id=organization_id,
                    nome=item["nome"],
                    cnpj=item["cnpj"],
                    telefone=item["telefone"],
                    email=item["email"],
                    cep=item["cep"],
                    endereco=item["endereco"],
                    cidade=item["cidade"],
                )
                db.session.add(fornecedor)
                db.session.flush()
                fornecedor_by_source[item["source_id"]] = fornecedor
                created["fornecedores"] += 1

            for row in self._produto_rows() if "PRODUTO" in tables else []:
                item = self._map_produto(row)
                if not item["nome"]:
                    skipped["produtos"] += 1
                    continue
                dup, _ = self._produto_duplicate(item)
                if dup:
                    produto_by_source[item["source_id"]] = dup
                    skipped["produtos"] += 1
                    continue
                peca = Peca(
                    organization_id=organization_id,
                    nome=item["nome"],
                    codigo=item["codigo"],
                    categoria=item["categoria"],
                    quantidade=item["quantidade"],
                    estoque_minimo=0,
                    custo=item["custo"],
                    margem=item["margem"],
                    fornecedor_id=(fornecedor_by_source.get(item["source_fornecedor_id"]).id
                                   if fornecedor_by_source.get(item["source_fornecedor_id"]) else None),
                    ativo=item["ativo"],
                )
                db.session.add(peca)
                db.session.flush()
                produto_by_source[item["source_id"]] = peca
                created["produtos"] += 1

            for row in self._purchase_rows() if "MOVENTRADA" in tables else []:
                item = self._map_purchase(row)
                supplier = fornecedor_by_source.get(item["source_supplier_id"])
                lines = purchase_items_by_id.get(item["source_id"], [])
                if not supplier or not lines:
                    skipped["compras"] += 1
                    skipped["linhas_compra"] += len(lines)
                    continue
                if self._purchase_duplicate(item):
                    skipped["compras"] += 1
                    skipped["linhas_compra"] += len(lines)
                    continue
                purchase = PurchaseRequest(
                    organization_id=organization_id,
                    supplier_id=supplier.id,
                    requested_by_id=admin_user_id,
                    received_by_id=admin_user_id if item["status"] == "received" else None,
                    status=item["status"],
                    notes=item["notes"],
                    created_at=item["data"],
                    received_at=item["data"] if item["status"] == "received" else None,
                )
                db.session.add(purchase)
                db.session.flush()
                grouped_lines = {}
                for line in lines:
                    source_product_id = str(line.get("CODPROD") or "").strip()
                    part = produto_by_source.get(source_product_id)
                    try:
                        quantity = _import_quantity(line.get("QUANTIDADE"))
                        line_total = _import_money(line.get("VALORTOTAL"))
                        unit_cost = _import_money(line.get("VALORUNITARIO"))
                    except ExternalImportError:
                        raise
                    if quantity <= 0 or line_total < 0 or unit_cost < 0:
                        raise ExternalImportError("Item de compra histórica contém quantidade ou custo inválido.")
                    if not part:
                        skipped["linhas_compra"] += 1
                        continue
                    line_total = line_total if line.get("VALORTOTAL") not in (None, "") else unit_cost * quantity
                    aggregate = grouped_lines.setdefault(part.id, {"part": part, "quantity": 0, "total": Decimal("0")})
                    aggregate["quantity"] += quantity
                    aggregate["total"] += Decimal(str(line_total))
                for aggregate in grouped_lines.values():
                    if aggregate["quantity"] > 2_147_483_647 or aggregate["total"] > MAX_IMPORT_MONEY:
                        raise ExternalImportError("Total ou quantidade agregada de compra histórica fora dos limites.")
                    average_cost = (aggregate["total"] / aggregate["quantity"]).quantize(Decimal("0.01"))
                    db.session.add(PurchaseRequestLine(
                        request_id=purchase.id,
                        organization_id=organization_id,
                        part_id=aggregate["part"].id,
                        quantity=aggregate["quantity"],
                        unit_cost=average_cost,
                    ))
                    created["linhas_compra"] += 1
                created["compras"] += 1

            for row in self._os_rows() if "OS_ORDEMSERVICO" in tables else []:
                item = self._map_os(row, cliente_by_source)
                historical_reports = laudos_by_os.get(item["source_id"], [])
                if historical_reports:
                    report_text = "\n\n".join(historical_reports)
                    item["solucao"] = "\n\n".join(part for part in (item["solucao"], "Histórico importado (sem verificação de assinatura):\n" + report_text) if part)
                if item.get("status_origem"):
                    item["observacoes"] = "\n".join(part for part in (item["observacoes"], f"Status original CPlus: {item['status_origem']}") if part)
                if not item.get("cliente"):
                    skipped["ordens_servico"] += 1
                    skipped["laudos_historicos"] += len(historical_reports)
                    continue
                dup, reason = self._os_duplicate(item)
                if dup:
                    os_by_source[item["source_id"]] = dup
                    skipped["ordens_servico"] += 1
                    skipped["laudos_historicos"] += len(historical_reports)
                    continue
                created["laudos_historicos"] += len(historical_reports)
                os_obj = OrdemServico(
                    organization_id=organization_id,
                    numero=item["numero"] or proximo_numero_os(organization_id),
                    cliente_id=item["cliente"].id,
                    usuario_id=admin_user_id,
                    tipo_aparelho=item["tipo_aparelho"],
                    marca=item["marca"],
                    modelo=item["modelo"],
                    numero_serie=item["numero_serie"],
                    defeito_alegado=item["defeito_alegado"],
                    solucao=item["solucao"],
                    observacoes=item["observacoes"],
                    valor_servico=item["valor_servico"],
                    status=item["status"],
                    tecnico_nome=item["tecnico_nome"],
                    garantia_dias=item["garantia_dias"],
                    data_entrada=item["data_entrada"],
                    data_saida=item["data_saida"],
                )
                db.session.add(os_obj)
                db.session.flush()
                os_by_source[item["source_id"]] = os_obj
                valor_pecas = Decimal("0")
                valor_servicos = Decimal("0")
                for item_row in items_by_os.get(item["source_id"], []):
                    try:
                        qty = Decimal(str(item_row.get("QUANTIDADE") or 0))
                        unit = Decimal(str(item_row.get("VALORUNITARIO") or 0))
                        total = Decimal(str(item_row.get("VALORTOTAL") or (qty * unit) or 0))
                    except (InvalidOperation, TypeError, ValueError) as exc:
                        raise ExternalImportError("Quantidade ou valor de item inválido.") from exc
                    if (not all(number.is_finite() for number in (qty, unit, total))
                            or not 0 < qty <= 2_147_483_647
                            or not 0 <= unit <= MAX_IMPORT_MONEY or not 0 <= total <= MAX_IMPORT_MONEY):
                        raise ExternalImportError("Quantidade ou valor de item fora dos limites suportados.")
                    source_prod = str(item_row.get("CODPROD") or "").strip()
                    item_type = str(item_row.get("TIPO") or "").strip().upper()
                    peca = produto_by_source.get(source_prod)
                    if item_type == "P" and peca:
                        if qty != qty.to_integral_value():
                            raise ExternalImportError("Quantidade de peça deve ser inteira.")
                        if (
                            os_obj.organization_id != organization_id
                            or peca.organization_id != organization_id
                        ):
                            raise ExternalImportError(
                                "Item de OS pertence a outra organização."
                            )
                        db.session.execute(
                            text(
                                "INSERT INTO os_pecas "
                                "(os_id, peca_id, quantidade, valor_unitario, "
                                "custo_unitario, link_compra) "
                                "SELECT :o, :p, :q, :v, NULL, NULL "
                                "FROM ordens_servico o, pecas p "
                                "WHERE o.id=:o AND p.id=:p "
                                "AND o.organization_id=:org "
                                "AND p.organization_id=:org"
                            ).bindparams(db.bindparam("v", type_=db.Numeric(10, 2))),
                            {
                                "o": os_obj.id, "p": peca.id,
                                "q": int(qty or 1), "v": unit,
                                "org": organization_id,
                            },
                        )
                        valor_pecas += total
                        created["itens_os"] += 1
                    else:
                        if item_type == "P":
                            valor_pecas += total
                            skipped["itens_os"] += 1
                            item_desc = sanitize_text(item_row.get("NOMEPROD") or item_row.get("COMPLEMENTO"), max_length=200)
                            source_product = sanitize_text(source_prod, max_length=40)
                            note = f"Peça histórica sem cadastro ativo correspondente (código {source_product})"
                            if item_desc:
                                note += f": {item_desc}"
                            os_obj.observacoes = "\n".join(part for part in (os_obj.observacoes, note) if part)
                        else:
                            valor_servicos += total
                        if item_row.get("NOMEPROD") and item_type != "P":
                            extra = sanitize_text(item_row.get("NOMEPROD"), max_length=200)
                            os_obj.observacoes = "\n".join(part for part in [os_obj.observacoes, f"Serviço importado: {extra}"] if part)
                            created["itens_os"] += 1
                if valor_pecas > MAX_IMPORT_MONEY or valor_servicos > MAX_IMPORT_MONEY:
                    raise ExternalImportError("Total da OS fora do limite monetário suportado.")
                if items_by_os.get(item["source_id"]):
                    os_obj.valor_pecas = valor_pecas
                    os_obj.valor_servico = valor_servicos
                db.session.add(OSHistorico(organization_id=organization_id, os_id=os_obj.id, usuario_id=admin_user_id, status_anterior=None, status_novo=os_obj.status))
                created["ordens_servico"] += 1

            for row in self._sale_rows() if "MOVENDA" in tables else []:
                item = self._map_sale(row)
                if item["valor"] <= 0 or self._sale_duplicate(item):
                    skipped["vendas"] += 1
                    continue
                linked_order = os_by_source.get(item["os_source_id"])
                if linked_order and linked_order.organization_id != organization_id:
                    raise ExternalImportError("Venda histórica vinculada a OS de outra organização.")
                db.session.add(Transacao(
                    organization_id=organization_id,
                    os_id=linked_order.id if linked_order else None,
                    tipo=item["tipo"],
                    categoria=item["categoria"],
                    descricao=item["descricao"],
                    valor=item["valor"],
                    forma_pagamento=item["forma_pagamento"],
                    status=item["status"],
                    data_vencimento=item["data_vencimento"],
                    data_pagamento=item["data_pagamento"],
                ))
                created["vendas"] += 1

            for row in self._contapagar_rows() if "CONTAPAGAR" in tables else []:
                item = self._map_financeiro(row, "despesa")
                if item["valor"] <= 0 or self._transacao_duplicate(item):
                    skipped["financeiro"] += 1
                    continue
                db.session.add(Transacao(organization_id=organization_id, **{k: v for k, v in item.items() if k != "source_id"}))
                created["financeiro"] += 1

            for row in self._contareceber_rows() if "CONTARECEBER" in tables else []:
                item = self._map_financeiro(row, "receita")
                if item["valor"] <= 0 or self._transacao_duplicate(item):
                    skipped["financeiro"] += 1
                    continue
                db.session.add(Transacao(organization_id=organization_id, **{k: v for k, v in item.items() if k != "source_id"}))
                created["financeiro"] += 1

            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            errors.append(str(exc))
            raise
        finally:
            self._write_log(admin_user, created, skipped, errors, preview)

        return {
            "success": True,
            "commit": True,
            "created": created,
            "skipped": skipped,
            "errors": errors,
            "preview_summary": {
                "selected_tables": preview["selected_tables"],
                "counts": preview["counts"],
            },
        }

    def mapping_report(self):
        return {
            "clientes": {
                "CLIENTE.NOMECLI": "Cliente.nome",
                "CLIENTE.CPF": "Cliente.cpf",
                "CLIENTE.CNPJ": "Cliente.cnpj",
                "CLIENTE.TELEFONE": "Cliente.telefone",
                "CLIENTE.EMAIL": "Cliente.email",
                "CLIENTE.CEP": "Cliente.cep",
                "CLIENTE.ENDERECO": "Cliente.endereco + Cliente.numero_casa quando separavel",
                "CLIENTE.CIDADE": "Cliente.cidade",
                "CLIENTE.ESTADO": "Cliente.uf",
            },
            "produtos": {
                "PRODUTO.CODIGO": "Peca.codigo",
                "PRODUTO.NOMEPROD": "Peca.nome",
                "SECAO.NOMESECAO": "Peca.categoria",
                "PRODUTOESTOQUE.ESTATU": "Peca.quantidade",
                "PRODUTO.PRECUSTO": "Peca.custo",
                "PRODUTOPRECO.PRECO": "Peca.margem calculada",
                "PRODUTO.FLAGINATIVO": "Peca.ativo",
            },
            "fornecedores": {
                "FORNECEDOR.NOMEFORN": "Fornecedor.nome",
                "FORNECEDOR.CNPJ": "Fornecedor.cnpj (somente dígitos válidos)",
                "FORNECEDOR.TELEFONE/EMAIL/CEP/ENDERECO/CIDADE": "Fornecedor.dados de contato",
                "PRODUTO.CODFORN": "Peca.fornecedor_id",
            },
            "ordens_servico": {
                "OS_ORDEMSERVICO.NUMOS": "OrdemServico.numero",
                "OS_ORDEMSERVICO.CODCLI": "OrdemServico.cliente_id via CLIENTE.CODCLI",
                "OS_ORDEMSERVICO.EQUIPAMENTO": "OrdemServico.tipo_aparelho",
                "OS_ORDEMSERVICO.MARCAMODELO": "OrdemServico.marca/modelo quando separavel",
                "OS_ORDEMSERVICO.IDENTIFICADOR": "OrdemServico.numero_serie",
                "OS_ORDEMSERVICO.OCORRENCIA": "OrdemServico.defeito_alegado",
                "OS_ORDEMSERVICO.SOLUCAO": "OrdemServico.solucao",
                "OS_ORDEMSERVICO.OBS": "OrdemServico.observacoes",
                "OS_STATUS.STATUS": "OrdemServico.status normalizado; rótulo original preservado nas observações",
                "OS_ORDEMSERVICO.DATA": "OrdemServico.data_entrada",
                "OS_ORDEMSERVICO.DATSAI": "OrdemServico.data_saida",
                "OS_PRODSERV.VALORTOTAL": "OrdemServico.valor_pecas ou valor_servico conforme o tipo de item",
                "OS_PRODSERV.TIPO='P'": "Peças vinculadas na OS quando o produto existir",
                "OS_PRODSERV.TIPO!='P'": "Serviços somados em mão de obra e anotados em observações",
                "OS_TECNICO.TECNICO": "OrdemServico.tecnico_nome",
                "OS_LAUDO.LAUDO/DATA/CODTEC": "OrdemServico.solucao (histórico identificado como importado e sem verificação de assinatura)",
            },
            "financeiro": {
                "CONTAPAGAR": "Transacao despesa",
                "CONTARECEBER": "Transacao receita",
                "CONTAPAGAR/CONTARECEBER.VALOR": "Transacao.valor original",
                "VALORPG": "descrição e data do pagamento parcial quando inferior ao valor original",
                "DATVENC": "Transacao.data_vencimento",
                "DATPAG": "Transacao.data_pagamento",
                "FLAGPAGO": "Transacao.status",
            },
            "vendas": {
                "MOVENDA.VALORTOTALNOTA": "Transacao.valor da venda",
                "CAIXA.VALOR": "Transacao recebido; compara com o total para indicar pagamento parcial",
                "OS_ORDEMSERVICO.CODMOVENDA": "Transacao.os_id quando há vínculo com OS importada",
                "MOVENDA.DATA": "Transacao.data_vencimento/data_pagamento",
                "MOVENDA.FLAGCANCELADA": "Transacao.status cancelado",
            },
            "compras": {
                "MOVENTRADA.CODMOVENTR/DATA/CODFORN": "Pedido de compra histórico vinculado a fornecedor e data de recebimento",
                "MOVENTRADAPROD.CODPROD/QUANTIDADE/VALORUNITARIO/VALORTOTAL": "Linhas de compra vinculadas a peças conhecidas",
                "estoque atual": "Não alterado; quantidade atual vem de PRODUTOESTOQUE",
            },
        }

    def ignored_fields_report(self):
        return {
            "clientes": ["CLIENTE.OBS", "CLIENTE.FOTO", "campos fiscais/comerciais sem equivalente direto"],
            "produtos": ["PRODUTO.UNIDADE", "PRODUTO.OBS", "campos fiscais sem equivalente direto"],
            "ordens_servico": ["acessórios sem campo dedicado ficam em observações", "campos de agenda/KM/cupom", "múltiplos laudos históricos são preservados como blocos datados no campo solução"],
            "vendas": ["movimentos de caixa sem vínculo com venda não são classificados automaticamente como receita ou despesa"],
            "compras": ["histórico entra como pedido recebido, sem alterar o saldo atual do estoque"],
        }

    def manual_confirmation_report(self):
        return [
            "Confirmar se todos os status devem seguir a normalização automática.",
            "Confirmar separação marca/modelo quando o campo de origem não contiver '/' ou '-'.",
            "Confirmar se produtos marcados como serviço devem entrar no estoque ou ficar apenas nas observações da OS.",
            "Commit exige usuário admin autenticado para vincular histórico de OS importada.",
        ]

    def _write_log(self, admin_user, created, skipped, errors, preview):
        if not has_app_context():
            return
        folder = Path(current_app.instance_path) / "import_logs"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.chmod(0o700)
        organization_id = getattr(g, "organization_id", None) if has_request_context() else None
        organization_id = getattr(self, "_organization_id", None) or organization_id
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "organization_id": organization_id,
            "admin_user": admin_user,
            "source_type": getattr(self, "source_type", "firebird"),
            "created": created,
            "skipped": skipped,
            "errors": errors,
            "problematic_records": preview.get("invalid_records", {}),
            "probable_duplicates": preview.get("probable_duplicates", {}),
        }
        org_suffix = f"org{organization_id}_" if organization_id else ""
        path = folder / (
            f"external_import_{org_suffix}"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{uuid4().hex}.json"
        )
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, default=_json_safe)


class GenericExternalImporter(ExternalFirebirdImporter):
    """Adaptador para exportações comuns de sistemas de assistência técnica.

    A maioria dos sistemas não expõe um schema público estável. Por isso o
    importador trabalha com tabelas/planilhas e aliases de colunas, mantendo a
    confirmação manual antes de gravar dados no tenant.
    """

    _CLIENT_ALIASES = {
        "CODCLI": ("id", "codigo", "codcli", "customer_id", "client_id"),
        "NOMECLI": ("nome", "name", "cliente", "customer", "nomecli", "razao_social"),
        "CPF": ("cpf", "documento", "cpf_cnpj"),
        "CNPJ": ("cnpj",),
        "TELEFONE": ("telefone", "phone", "celular", "fone"),
        "EMAIL": ("email", "e_mail", "mail"),
        "CEP": ("cep", "postal_code", "zipcode"),
        "ENDERECO": ("endereco", "address", "logradouro", "rua"),
        "CIDADE": ("cidade", "city"),
        "ESTADO": ("estado", "uf", "state"),
    }
    _PRODUCT_ALIASES = {
        "CODPROD": ("id", "codigo_id", "codprod", "product_id", "part_id"),
        "CODFORN": ("codforn", "supplier_id", "vendor_id"),
        "CODIGO": ("codigo", "sku", "ref", "referencia", "part_number"),
        "NOMEPROD": ("nomeprod", "nome", "name", "produto", "product", "descricao", "description"),
        "CATEGORIA": ("categoria", "category", "grupo", "section"),
        "QUANTIDADE": ("quantidade", "quantity", "estoque", "stock", "saldo"),
        "PRECUSTO": ("custo", "cost", "preco_custo", "purchase_price"),
        "PRECO": ("preco", "price", "preco_venda", "sale_price"),
        "UNIDADE": ("unidade", "unit"),
        "OBS": ("observacao", "observacoes", "obs", "notes"),
        "FLAGINATIVO": ("flaginativo", "inactive_flag"),
    }
    _OS_ALIASES = {
        "CODOS": ("id", "codigo", "codos", "os_id", "order_id", "ticket_id"),
        "NUMOS": ("numero", "numero_os", "numos", "number", "order_number"),
        "CODCLI": ("cliente_id", "client_id", "customer_id", "codcli"),
        "EQUIPAMENTO": ("equipamento", "device", "tipo_aparelho", "asset"),
        "IDENTIFICADOR": ("numero_serie", "serial", "serial_number", "imei"),
        "MARCAMODELO": ("marca_modelo", "brand_model", "marcamodelo", "modelo"),
        "OCORRENCIA": ("defeito", "problema", "ocorrencia", "issue", "complaint"),
        "SOLUCAO": ("solucao", "solution", "resolucao", "resolution"),
        "OBS": ("observacao", "observacoes", "obs", "notes"),
        "STATUS_NOME": ("status_nome", "status", "situacao", "state"),
        "DATA": ("data", "data_entrada", "opened_at", "created_at", "entry_date"),
        "DATSAI": ("datsai", "data_saida", "closed_at", "finished_at", "exit_date"),
        "GARANTIA": ("garantia", "warranty_days"),
        "TECNICO_NOME": ("tecnico_nome", "tecnico", "technician", "technician_name", "assigned_to"),
        "VALOR": ("valor", "total", "amount", "price"),
    }
    _FIN_ALIASES = {
        "CODCP": ("id", "codigo", "codcp", "codcr", "transaction_id"),
        "ORIGEM": ("descricao", "description", "origem", "historico", "history"),
        "CREDOR": ("credor", "fornecedor", "supplier", "payee"),
        "DEVEDOR": ("devedor", "cliente", "customer", "payer"),
        "VALOR": ("valor", "amount", "total", "price"),
        "VALORPG": ("valor_pago", "paid_amount"),
        "DATVENC": ("vencimento", "data_vencimento", "due_date"),
        "DATPAG": ("pagamento", "data_pagamento", "paid_at"),
        "FLAGPAGO": ("pago", "status", "paid"),
        "LOCAL": ("forma_pagamento", "payment_method", "local"),
        "TIPO": ("tipo", "type", "kind"),
    }
    _OS_ITEM_ALIASES = {
        "CODOS": ("codos", "os_id", "order_id", "service_order_id"),
        "CODPROD": ("codprod", "product_id", "part_id"),
        "QUANTIDADE": ("quantidade", "quantity", "qty"),
        "TIPO": ("tipo", "type", "kind"),
        "VALORUNITARIO": ("valorunitario", "unit_price", "price"),
        "VALORTOTAL": ("valortotal", "total", "amount"),
        "COMPLEMENTO": ("complemento", "description", "notes"),
        "NOMEPROD": ("nomeprod", "product_name", "name", "produto"),
    }
    _SUPPLIER_ALIASES = {
        "CODFORN": ("codforn", "id", "supplier_id", "vendor_id"),
        "NOMEFORN": ("nomeforn", "nome", "name", "fornecedor", "supplier", "vendor"),
        "CNPJ": ("cnpj", "documento", "tax_id"),
        "TELEFONE": ("telefone", "phone", "celular", "fone"),
        "EMAIL": ("email", "e_mail", "mail"),
        "CEP": ("cep", "postal_code", "zipcode"),
        "ENDERECO": ("endereco", "address", "logradouro", "rua"),
        "CIDADE": ("cidade", "city"),
    }
    _LAUDO_ALIASES = {
        "CODOS": ("codos", "os_id", "order_id", "service_order_id"),
        "CODLAUDO": ("codlaudo", "id", "report_id", "document_id"),
        "DATA": ("data", "created_at", "date"),
        "LAUDO": ("laudo", "texto", "conteudo", "content", "report", "notes"),
        "TECNICO_NOME": ("tecnico_nome", "tecnico", "technician", "technician_name"),
    }
    _SALE_ALIASES = {
        "CODMOVENDA": ("codmovenda", "sale_id", "transaction_id", "id"),
        "DATA": ("data", "date", "sale_date", "created_at"),
        "VALORTOTALNOTA": ("valortotalnota", "total", "amount", "total_amount"),
        "VALOR_RECEBIDO": ("valor_recebido", "received_amount", "paid_amount", "received"),
        "FORMA_PAGAMENTO": ("forma_pagamento", "payment_method", "payment_type"),
        "CODOS": ("codos", "os_source_id", "service_order_id"),
        "FLAGCANCELADA": ("flagcancelada", "cancelled", "canceled"),
    }
    _PURCHASE_ALIASES = {
        "CODMOVENTR": ("codmoventr", "purchase_id", "entry_id", "id"),
        "CODFORN": ("codforn", "supplier_id", "vendor_id"),
        "DATA": ("data", "date", "entry_date", "received_at"),
        "VALORTOTALNOTA": ("valortotalnota", "total", "amount", "total_amount"),
        "OBS": ("obs", "observacao", "notes"),
        "FLAGCANCELADA": ("flagcancelada", "cancelled", "canceled"),
    }
    _PURCHASE_ITEM_ALIASES = {
        "CODMOVENTR": ("codmoventr", "purchase_id", "entry_id"),
        "CODPROD": ("codprod", "product_id", "part_id"),
        "QUANTIDADE": ("quantidade", "quantity", "qty"),
        "VALORUNITARIO": ("valorunitario", "unit_cost", "unit_price", "price"),
        "VALORTOTAL": ("valortotal", "total", "amount"),
        "COMPLEMENTO": ("complemento", "description", "notes"),
        "NOMEPROD": ("nomeprod", "product_name", "name", "produto"),
    }

    def __init__(self, credentials: FirebirdCredentials):
        super().__init__(credentials)
        self._tables_cache: dict[str, list[dict[str, Any]]] | None = None

    @property
    def source_type(self):
        return (self.credentials.source_type or "csv").lower()

    @staticmethod
    def _key(value):
        normalized = unicodedata.normalize("NFKD", str(value or ""))
        normalized = "".join(c for c in normalized if not unicodedata.combining(c))
        return re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")

    def _normal_row(self, row):
        return {self._key(k): v for k, v in row.items() if k is not None}

    @staticmethod
    def _limited_rows(rows):
        result = list(islice(rows, MAX_IMPORT_ROWS + 1))
        if len(result) > MAX_IMPORT_ROWS:
            raise ExternalImportError(f"Tabela excede o limite de {MAX_IMPORT_ROWS} linhas; divida a exportação.")
        return result

    @staticmethod
    def _check_archive_size(archive):
        entries = archive.infolist()
        if len(entries) > MAX_IMPORT_ARCHIVE_ENTRIES or sum(item.file_size for item in entries) > MAX_IMPORT_BYTES:
            raise ExternalImportError("Arquivo expandido excede os limites seguros de importação.")

    def _read_sqlite(self, path):
        if not Path(path).exists():
            raise ExternalImportError("Arquivo SQLite não encontrado no servidor.")
        engine = None
        try:
            database_url = URL.create("sqlite+pysqlite", database=str(Path(path).resolve()))
            engine = create_engine(database_url)
            with engine.connect() as connection:
                names = [name for name in inspect(connection).get_table_names() if not name.startswith("sqlite_")]
                metadata = MetaData()
                tables = {}
                for name in names:
                    table = Table(name, metadata, autoload_with=connection)
                    rows = connection.execute(select(table).limit(MAX_IMPORT_ROWS + 1))
                    tables[name] = self._limited_rows(dict(row._mapping) for row in rows)
                return tables
        except ExternalImportError:
            raise
        except Exception as exc:
            raise ExternalImportError(f"Não foi possível ler o SQLite: {exc}") from exc
        finally:
            if engine is not None:
                engine.dispose()

    def _read_mysql(self):
        engine = None
        try:
            try:
                import pymysql  # noqa: F401
            except ImportError as exc:
                raise ExternalImportError("O driver PyMySQL não está instalado para MySQL/MariaDB.") from exc
            database_url = URL.create(
                "mysql+pymysql",
                username=self.credentials.user,
                password=self.credentials.password,
                host=self.credentials.host or "127.0.0.1",
                port=int(self.credentials.port or 3306),
                database=self.credentials.database,
                query={"charset": self.credentials.charset or "utf8mb4", "connect_timeout": "10"},
            )
            engine = create_engine(database_url, pool_pre_ping=True)
            with engine.connect() as connection:
                names = inspect(connection).get_table_names()
                metadata = MetaData()
                tables = {}
                for name in names:
                    table = Table(name, metadata, autoload_with=connection)
                    rows = connection.execute(select(table).limit(MAX_IMPORT_ROWS + 1))
                    tables[str(name)] = self._limited_rows(dict(row._mapping) for row in rows)
            return tables
        except ExternalImportError:
            raise
        except Exception as exc:
            raise ExternalImportError(f"Não foi possível ler MySQL/MariaDB: {exc}") from exc
        finally:
            if engine is not None:
                engine.dispose()

    def _read_file(self, path):
        if not Path(path).exists():
            raise ExternalImportError("Arquivo de importação não encontrado no servidor.")
        if Path(path).stat().st_size > MAX_IMPORT_BYTES:
            raise ExternalImportError("Arquivo excede o tamanho máximo de importação.")
        suffix = Path(path).suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            try:
                from openpyxl import load_workbook
                with zipfile.ZipFile(path) as archive:
                    self._check_archive_size(archive)
                workbook = load_workbook(path, read_only=True, data_only=True)
            except ImportError as exc:
                raise ExternalImportError("O suporte a XLSX exige o pacote openpyxl.") from exc
            except Exception as exc:
                raise ExternalImportError(f"Não foi possível ler a planilha: {exc}") from exc
            try:
                tables = {}
                for sheet in workbook.worksheets:
                    if self.credentials.sheet and sheet.title != self.credentials.sheet:
                        continue
                    values = sheet.iter_rows(values_only=True)
                    headers = next(values, ())
                    tables[sheet.title] = self._limited_rows(dict(zip(headers, row)) for row in values if any(v is not None for v in row))
                return tables
            finally:
                workbook.close()
        if suffix == ".zip":
            tables = {}
            try:
                with zipfile.ZipFile(path) as archive:
                    self._check_archive_size(archive)
                    for name in archive.namelist():
                        if Path(name).suffix.lower() != ".csv" or name.endswith("/"):
                            continue
                        if Path(name).stem in tables:
                            raise ExternalImportError("ZIP contém tabelas CSV com o mesmo nome.")
                        with archive.open(name) as stream:
                            with io.TextIOWrapper(stream, encoding=self.credentials.charset or "utf-8-sig", errors="strict", newline="") as text_stream:
                                reader = csv.DictReader(text_stream, delimiter=self.credentials.delimiter or ",")
                                tables[Path(name).stem] = self._limited_rows(reader)
            except (OSError, zipfile.BadZipFile, UnicodeError, LookupError, TypeError) as exc:
                raise ExternalImportError(f"Não foi possível ler o ZIP de importação: {exc}") from exc
            return tables
        try:
            with open(path, "r", encoding=self.credentials.charset or "utf-8-sig", newline="") as stream:
                sample = stream.read(4096)
                stream.seek(0)
                delimiter = self.credentials.delimiter or csv.Sniffer().sniff(sample).delimiter
                return {Path(path).stem: self._limited_rows(csv.DictReader(stream, delimiter=delimiter))}
        except (OSError, UnicodeError, csv.Error, LookupError, TypeError) as exc:
            raise ExternalImportError(f"Não foi possível ler o CSV: {exc}") from exc

    def _load_tables(self):
        if self._tables_cache is not None:
            return self._tables_cache
        kind = self.source_type
        if kind == "sqlite":
            tables = self._read_sqlite(self.credentials.database_path)
        elif kind in {"mysql", "mariadb"}:
            tables = self._read_mysql()
        elif kind in {"csv", "xlsx", "xls", "zip"}:
            tables = self._read_file(self.credentials.database_path)
        else:
            raise ExternalImportError(f"Tipo de origem não suportado: {kind}.")
        self._tables_cache = {
            str(name): [self._normal_row(row) for row in rows]
            for name, rows in tables.items()
        }
        if not self._tables_cache:
            raise ExternalImportError("A origem não possui tabelas ou linhas para importar.")
        return self._tables_cache

    def _table_role(self, name):
        key = self._key(name)
        if key in {"os_prodserv", "os_items", "service_order_items", "order_items"}:
            return "itens_os"
        if key in {"fornecedor", "fornecedores", "supplier", "suppliers", "vendor", "vendors"}:
            return "fornecedores"
        if key in {"os_laudo", "laudo", "laudos", "reports", "technical_reports"}:
            return "laudos_historicos"
        if key in {"venda", "vendas", "sales", "sale"}:
            return "vendas"
        if key in {"moventradaprod", "itens_compra", "purchase_items", "purchase_lines"}:
            return "compras_itens"
        if key in {"moventrada", "compra", "compras", "purchases", "purchase", "entries"}:
            return "compras"
        if key in {"cliente", "clientes", "client", "clients", "customer", "customers"} or "cliente" in key or "customer" in key:
            return "clientes"
        if key in {"produto", "produtos", "product", "products", "peca", "pecas", "parts", "inventory", "estoque"} or "produto" in key:
            return "produtos"
        if key in {"os", "ordem_servico", "ordens_servico", "order", "orders", "service_order", "service_orders", "tickets", "chamados"} or "ordem" in key or "ticket" in key:
            return "ordens_servico"
        if key in {"financeiro", "transacoes", "transacao", "lancamentos", "lancamento", "contas_pagar", "contas_receber", "payments"} or "finance" in key:
            return "financeiro"
        return None

    def _tables_for(self, role):
        tables = self._load_tables()
        found = [(name, rows) for name, rows in tables.items() if self._table_role(name) == role]
        if found:
            return found
        profile = self.credentials.profile.lower()
        if len(tables) == 1:
            if profile == role:
                return list(tables.items())
            if profile == "auto":
                name, rows = next(iter(tables.items()))
                keys = set(rows[0]) if rows else set()
                alias_sets = {
                    "clientes": self._CLIENT_ALIASES,
                    "produtos": self._PRODUCT_ALIASES,
                    "fornecedores": self._SUPPLIER_ALIASES,
                    "ordens_servico": self._OS_ALIASES,
                    "financeiro": self._FIN_ALIASES,
                }
                scores = {candidate: len(keys & set(sum((list(v) for v in aliases.values()), [])))
                          for candidate, aliases in alias_sets.items()}
                best = max(scores, key=scores.get)
                if best == role and scores.get(best, 0) >= 1:
                    return [(name, rows)]
        return []

    @staticmethod
    def _pick(row, aliases):
        for alias in aliases:
            value = row.get(alias)
            if value not in (None, ""):
                return value
        return None

    def _canonical_rows(self, role, aliases):
        result = []
        for name, rows in self._tables_for(role):
            for row in rows:
                canonical = {key: self._pick(row, values) for key, values in aliases.items()}
                if role == "financeiro" and (canonical.get("TIPO") is None or not str(canonical["TIPO"]).strip()):
                    canonical["TIPO"] = "despesa" if self._key(name) == "contas_pagar" else "receita"
                result.append(canonical)
        return result

    def _cliente_rows(self):
        return self._canonical_rows("clientes", self._CLIENT_ALIASES)

    def _produto_rows(self):
        return self._canonical_rows("produtos", self._PRODUCT_ALIASES)

    def _fornecedor_rows(self):
        return self._canonical_rows("fornecedores", self._SUPPLIER_ALIASES)

    def _laudo_rows(self):
        return self._canonical_rows("laudos_historicos", self._LAUDO_ALIASES)

    def _sale_rows(self):
        return self._canonical_rows("vendas", self._SALE_ALIASES)

    def _purchase_rows(self):
        return self._canonical_rows("compras", self._PURCHASE_ALIASES)

    def _purchase_item_rows(self):
        return self._canonical_rows("compras_itens", self._PURCHASE_ITEM_ALIASES)

    def _os_rows(self):
        return self._canonical_rows("ordens_servico", self._OS_ALIASES)

    def _items_by_os(self):
        grouped = {}
        for row in self._canonical_rows("itens_os", self._OS_ITEM_ALIASES):
            source_id = str(row.get("CODOS") or "").strip()
            if source_id:
                grouped.setdefault(source_id, []).append(row)
        return grouped

    @staticmethod
    def _is_expense(row):
        value = row.get("TIPO")
        kind = str(value if value is not None else "").strip().lower()
        if kind in {"despesa", "expense", "pagar", "payable"}:
            return True
        if kind in {"", "receita", "income", "receber", "receivable", "revenue"}:
            return False
        raise ExternalImportError("Tipo financeiro desconhecido; revise a coluna tipo antes de importar.")

    def _contapagar_rows(self):
        rows = self._canonical_rows("financeiro", self._FIN_ALIASES)
        result = [row for row in rows if self._is_expense(row)]
        for row in result:
            row["FLAGPAGO"] = "Y" if str(row.get("FLAGPAGO") or "").strip().lower() in {"y", "yes", "sim", "pago", "paid", "1", "true"} else "N"
        return result

    def _contareceber_rows(self):
        rows = self._canonical_rows("financeiro", self._FIN_ALIASES)
        result = [row for row in rows if not self._is_expense(row)]
        for row in result:
            row["FLAGPAGO"] = "Y" if str(row.get("FLAGPAGO") or "").strip().lower() in {"y", "yes", "sim", "pago", "paid", "1", "true"} else "N"
        return result

    def _scalar(self, sql, params=()):
        table = re.search(r"FROM\s+([A-Z0-9_]+)", sql.upper())
        if not table:
            return 0
        mapping = {"CLIENTE": self._cliente_rows, "FORNECEDOR": self._fornecedor_rows, "PRODUTO": self._produto_rows, "OS_ORDEMSERVICO": self._os_rows,
                   "OS_LAUDO": self._laudo_rows, "MOVENDA": self._sale_rows,
                   "MOVENTRADA": self._purchase_rows, "MOVENTRADAPROD": self._purchase_item_rows,
                   "CONTAPAGAR": self._contapagar_rows, "CONTARECEBER": self._contareceber_rows}
        return len(mapping.get(table.group(1), lambda: [])())

    def _rows(self, sql, params=()):
        return []

    def _connect(self):
        self._load_tables()
        return None

    def test_connection(self):
        tables = self._load_tables()
        return {"success": True, "driver": self.source_type, "table_count": len(tables)}

    def inspect_schema(self):
        tables = self._load_tables()
        schema = {"table_count": len(tables), "tables": {}}
        for name, rows in tables.items():
            first = rows[0] if rows else {}
            schema["tables"][name] = {
                "columns": [{"name": key, "type": type(value).__name__.upper(), "nullable": True} for key, value in first.items()],
                "primary_key": [], "foreign_keys": [],
            }
        for canonical, rows in (("CLIENTE", self._cliente_rows()), ("FORNECEDOR", self._fornecedor_rows()), ("PRODUTO", self._produto_rows()),
                                ("OS_ORDEMSERVICO", self._os_rows()), ("OS_LAUDO", self._laudo_rows()), ("MOVENDA", self._sale_rows()),
                                ("MOVENTRADA", self._purchase_rows()), ("MOVENTRADAPROD", self._purchase_item_rows()), ("CONTAPAGAR", self._contapagar_rows()),
                                ("CONTARECEBER", self._contareceber_rows())):
            if rows:
                schema["tables"][canonical] = {"columns": [{"name": key, "type": "MAPPED", "nullable": True} for key in rows[0]], "primary_key": [], "foreign_keys": []}
        schema["detected_entities"] = self.detect_entities(schema)
        return schema

    def detect_entities(self, schema):
        tables = set(schema.get("tables", {}))
        return {
            "clientes": ["CLIENTE"] if "CLIENTE" in tables else [],
            "clientes_auxiliares": [],
            "produtos": ["PRODUTO"] if "PRODUTO" in tables else [],
            "ordens_servico": ["OS_ORDEMSERVICO"] if "OS_ORDEMSERVICO" in tables else [],
            "financeiro": [t for t in ("CONTARECEBER", "CONTAPAGAR") if t in tables],
            "compatibilidade": {
                "sqlite": self.source_type == "sqlite",
                "mysql_mariadb": self.source_type in {"mysql", "mariadb"},
                "csv_planilha": self.source_type in {"csv", "xlsx", "xls", "zip"},
                "perfis_alias": True,
            },
        }

    def mapping_report(self):
        return {
            "clientes": {", ".join(values): f"Cliente.{key.lower()}" for key, values in self._CLIENT_ALIASES.items()},
            "produtos": {", ".join(values): f"Peca.{key.lower()}" for key, values in self._PRODUCT_ALIASES.items()},
            "ordens_servico": {", ".join(values): f"OrdemServico.{key.lower()}" for key, values in self._OS_ALIASES.items()},
            "financeiro": {", ".join(values): f"Transacao.{key.lower()}" for key, values in self._FIN_ALIASES.items()},
        }

    def ignored_fields_report(self):
        return {"geral": ["Colunas sem alias reconhecido são ignoradas.", "Itens de OS/peças exigem exportação separada e ficam para revisão manual."],
                "perfis": ["Use nomes de tabela clientes, produtos, os e lancamentos para detecção automática."]}

    def _write_log(self, admin_user, created, skipped, errors, preview):
        return super()._write_log(admin_user, created, skipped, errors, preview)
