"""Reject oversized/ambiguous sources instead of silently dropping financial data."""
import sqlite3
import zipfile
from datetime import date, datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.services import external_database_importer as module
from app.services.external_database_importer import (
    ExternalImportError,
    FirebirdCredentials,
    GenericExternalImporter,
    _to_datetime,
)


def reader(path, kind="csv"):
    return GenericExternalImporter(FirebirdCredentials(database_path=str(path), source_type=kind, charset="utf-8"))


@pytest.mark.parametrize("kind", ["csv", "sqlite", "zip", "xlsx"])
def test_row_limit_rejects_source_instead_of_truncating(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(module, "MAX_IMPORT_ROWS", 2)
    path = tmp_path / ("clientes." + kind)
    if kind == "sqlite":
        with sqlite3.connect(path) as connection:
            connection.execute("CREATE TABLE clientes (id INTEGER, nome TEXT)")
            connection.executemany("INSERT INTO clientes VALUES (?, ?)", [(1, "One"), (2, "Two"), (3, "Three")])
    elif kind == "zip":
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("clientes.csv", "id,nome\n1,One\n2,Two\n3,Three\n")
    elif kind == "xlsx":
        from openpyxl import Workbook
        workbook = Workbook()
        workbook.active.title = "clientes"
        for row in [("id", "nome"), (1, "One"), (2, "Two"), (3, "Three")]:
            workbook.active.append(row)
        workbook.save(path)
        workbook.close()
    else:
        path.write_text("id,nome\n1,One\n2,Two\n3,Three\n")
    with pytest.raises(ExternalImportError, match="limite de 2 linhas"):
        reader(path, kind)._load_tables()


def test_mysql_detects_extra_row_and_disposes_connection(tmp_path, monkeypatch):
    from sqlalchemy import create_engine

    monkeypatch.setattr(module, "MAX_IMPORT_ROWS", 2)
    source_path = tmp_path / "source.sqlite"
    source_engine = create_engine(f"sqlite:///{source_path}")
    with source_engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE clientes (id INTEGER)")
        connection.exec_driver_sql("INSERT INTO clientes VALUES (1), (2), (3)")
    engine_factory = MagicMock(return_value=source_engine)
    monkeypatch.setattr(module, "create_engine", engine_factory)
    with pytest.raises(ExternalImportError, match="limite de 2 linhas"):
        reader("", "mysql")._load_tables()
    engine_factory.assert_called_once()
    source_engine.dispose()


def test_expanded_archive_and_entry_count_have_limits(tmp_path, monkeypatch):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("clientes.csv", "id,nome\n" + "1," + "x" * 50000)
    monkeypatch.setattr(module, "MAX_IMPORT_BYTES", 1024)
    with pytest.raises(ExternalImportError, match="expandido"):
        reader(path, "zip")._load_tables()
    monkeypatch.setattr(module, "MAX_IMPORT_BYTES", 100000)
    monkeypatch.setattr(module, "MAX_IMPORT_ARCHIVE_ENTRIES", 0)
    with pytest.raises(ExternalImportError, match="expandido"):
        reader(path, "zip")._load_tables()


def test_large_plaintext_source_is_rejected_before_parsing(tmp_path, monkeypatch):
    path = tmp_path / "clientes.csv"
    path.write_bytes(b"x" * 10)
    monkeypatch.setattr(module, "MAX_IMPORT_BYTES", 5)
    with pytest.raises(ExternalImportError, match="tamanho"):
        reader(path)._load_tables()


def test_duplicate_zip_table_stems_are_rejected(tmp_path):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("one/clientes.csv", "id,nome\n1,One\n")
        archive.writestr("two/clientes.csv", "id,nome\n2,Two\n")
    with pytest.raises(ExternalImportError, match="mesmo nome"):
        reader(path, "zip")._load_tables()


@pytest.mark.parametrize("value,expected", [("2026-01-02", datetime(2026, 1, 2)), ("2026-01-02T10:00:00-03:00", datetime(2026, 1, 2, 13)), (datetime(2026, 1, 2, tzinfo=timezone.utc), datetime(2026, 1, 2)), (date(2026, 1, 2), datetime(2026, 1, 2)), ("", None), (None, None)])
def test_dates_preserve_source_value_in_utc(value, expected):
    assert _to_datetime(value) == expected


@pytest.mark.parametrize("value", ["invalid", "31/01/2026", "0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00"])
def test_invalid_dates_require_review_instead_of_becoming_empty(value):
    with pytest.raises(ExternalImportError):
        _to_datetime(value)


def test_zip_encoding_errors_do_not_replace_personal_text_silently(tmp_path):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("clientes.csv", b"id,nome\n1,\xff\n")
    with pytest.raises(ExternalImportError, match="ZIP"):
        reader(path, "zip")._load_tables()


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e100", "invalid"])
@pytest.mark.parametrize("entity", ["finance", "product", "order"])
def test_invalid_money_is_controlled_before_database_access(value, entity):
    from app.services.external_database_importer import ExternalFirebirdImporter
    instance = ExternalFirebirdImporter(FirebirdCredentials("unused.fdb"))
    with pytest.raises(ExternalImportError):
        if entity == "finance":
            instance._map_financeiro({"VALOR": value}, "receita")
        elif entity == "product":
            instance._map_produto({"PRECUSTO": value})
        else:
            instance._map_os({"VALOR": value}, {})


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "1.5", str(2**31), "invalid"])
def test_product_quantity_cannot_be_truncated_or_overflow(value):
    from app.services.external_database_importer import ExternalFirebirdImporter
    instance = ExternalFirebirdImporter(FirebirdCredentials("unused.fdb"))
    with pytest.raises(ExternalImportError):
        instance._map_produto({"QUANTIDADE": value})


def test_unrepresentable_calculated_margin_requires_review():
    from app.services.external_database_importer import ExternalFirebirdImporter
    instance = ExternalFirebirdImporter(FirebirdCredentials("unused.fdb"))
    with pytest.raises(ExternalImportError, match="Margem"):
        instance._map_produto({"PRECUSTO": "1e-300", "PRECO": "99999999"})


def test_zip_csv_preserves_quoted_line_breaks(tmp_path):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("clientes.csv", 'id,nome,endereco\n1,Customer,"First line\nSecond line"\n')
    rows = reader(path, "zip")._load_tables()["clientes"]
    assert rows[0]["endereco"] == "First line\nSecond line"
