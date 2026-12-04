"""Read external formats in isolated fixtures, including quoted SQLite names."""
import sqlite3
import zipfile
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine

from app.services import external_database_importer as importer_module
from app.services.external_database_importer import ExternalImportError, FirebirdCredentials, GenericExternalImporter


def importer(path, source_type="csv", **kwargs):
    return GenericExternalImporter(FirebirdCredentials(database_path=str(path), source_type=source_type, charset="utf-8-sig", **kwargs))


def test_sqlite_reads_tables_and_escaped_identifiers(tmp_path):
    path = tmp_path / "source.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute('CREATE TABLE "customer" (id INTEGER, nome TEXT)')
        connection.execute('INSERT INTO customer VALUES (1, ?)', ("Ana",))
        connection.execute('CREATE TABLE "odd""name" (id INTEGER)')
        connection.execute('INSERT INTO "odd""name" VALUES (2)')
        hostile_name = 'odd"; DROP TABLE customer;--'
        escaped_name = hostile_name.replace('"', '""')
        connection.execute(f'CREATE TABLE "{escaped_name}" (id INTEGER)')
        connection.execute(f'INSERT INTO "{escaped_name}" VALUES (3)')
    tables = importer(path, "sqlite")._load_tables()
    assert tables == {
        "customer": [{"id": 1, "nome": "Ana"}],
        'odd"name': [{"id": 2}],
        hostile_name: [{"id": 3}],
    }


@pytest.mark.parametrize("kind", ["sqlite", "csv"])
def test_missing_source_has_controlled_error(tmp_path, kind):
    with pytest.raises(ExternalImportError, match="não encontrado"):
        importer(tmp_path / "missing", kind)._load_tables()


def test_invalid_sqlite_has_controlled_error(tmp_path):
    path = tmp_path / "source.sqlite"
    path.write_bytes(b"not a database")
    with pytest.raises(ExternalImportError, match="SQLite"):
        importer(path, "sqlite")._load_tables()


def test_csv_delimiter_inference_and_cache(tmp_path):
    path = tmp_path / "clientes.csv"
    path.write_text("ID;Nome;Telefone\n1;Ana;123\n", encoding="utf-8")
    reader = importer(path, delimiter="")
    assert reader._load_tables() == {"clientes": [{"id": "1", "nome": "Ana", "telefone": "123"}]}
    path.unlink()
    assert reader._load_tables()["clientes"][0]["nome"] == "Ana"


def test_zip_reads_csv_members_and_ignores_other_files(tmp_path):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("nested/", "")
        archive.writestr("nested/clientes.csv", "id,nome\n1,Ana\n")
        archive.writestr("readme.txt", "ignore")
    assert importer(path, "zip")._load_tables() == {"clientes": [{"id": "1", "nome": "Ana"}]}


@pytest.mark.parametrize("suffix", [".zip", ".csv"])
def test_corrupt_input_has_controlled_error(tmp_path, suffix):
    path = tmp_path / ("source" + suffix)
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ExternalImportError):
        importer(path, "zip" if suffix == ".zip" else "csv")._load_tables()


def test_xlsx_selects_sheet_and_skips_empty_rows(tmp_path):
    from openpyxl import Workbook
    path = tmp_path / "source.xlsx"
    workbook = Workbook()
    workbook.active.title = "ignored"
    sheet = workbook.create_sheet("clientes")
    sheet.append(["ID", "Nome"])
    sheet.append([1, "Ana"])
    sheet.append([None, None])
    workbook.save(path)
    workbook.close()
    assert importer(path, "xlsx", sheet="clientes")._load_tables() == {"clientes": [{"id": 1, "nome": "Ana"}]}


def test_invalid_workbook_has_controlled_error(tmp_path):
    path = tmp_path / "source.xlsx"
    path.write_text("invalid")
    with pytest.raises(ExternalImportError, match="planilha"):
        importer(path, "xlsx")._load_tables()


@pytest.mark.parametrize("kind", ["unknown", "empty"])
def test_unsupported_or_empty_source(tmp_path, kind):
    path = tmp_path / "empty.zip"
    with zipfile.ZipFile(path, "w"):
        pass
    with pytest.raises(ExternalImportError):
        importer(path, "zip" if kind == "empty" else kind)._load_tables()


@pytest.mark.parametrize("name,role", [("clientes", "clientes"), ("customers", "clientes"), ("produtos", "produtos"), ("parts", "produtos"), ("service_orders", "ordens_servico"), ("tickets", "ordens_servico"), ("OS_PRODSERV", "itens_os"), ("OS_LAUDO", "laudos_historicos"), ("supplier", "fornecedores"), ("suppliers", "fornecedores"), ("vendas", "vendas"), ("compras", "compras"), ("itens_compra", "compras_itens"), ("financeiro", "financeiro"), ("payments", "financeiro"), ("other", None)])
def test_table_role_aliases(name, role):
    assert importer("")._table_role(name) == role


@pytest.mark.parametrize("fails", [False, True])
def test_mysql_read_uses_reflected_identifiers_and_disposes_engine(tmp_path, monkeypatch, fails):
    source_path = tmp_path / "mysql-source.sqlite"
    source_engine = create_engine(f"sqlite:///{source_path}")
    with source_engine.begin() as connection:
        connection.exec_driver_sql('CREATE TABLE "odd`name" (id INTEGER)')
        connection.exec_driver_sql('INSERT INTO "odd`name" VALUES (1)')
    engine_factory = MagicMock(return_value=source_engine)
    if fails:
        engine_factory.side_effect = OSError("offline")
    monkeypatch.setattr(importer_module, "create_engine", engine_factory)
    reader = importer("", "mysql")
    if fails:
        with pytest.raises(ExternalImportError, match="MySQL"):
            reader._load_tables()
    else:
        assert reader._load_tables() == {"odd`name": [{"id": 1}]}
    source_engine.dispose()


def test_normalizes_accents_and_ignores_empty_column_names():
    reader = importer("")
    assert reader._normal_row({"Código": 1, None: "ignore"}) == {"codigo": 1}
    assert reader._pick({"first": "", "second": 0}, ["first", "second"]) == 0
    assert reader._pick({}, ["missing"]) is None


@pytest.mark.parametrize("package,kind,message", [("pymysql", "mysql", "PyMySQL"),
    ("openpyxl", "xlsx", "openpyxl")])
def test_missing_optional_reader_dependency_fails_before_connecting(tmp_path, monkeypatch, package, kind, message):
    import builtins

    path = tmp_path / ("source." + kind)
    path.write_bytes(b"")
    original_import = builtins.__import__

    def without_dependency(name, *args, **kwargs):
        if name == package:
            raise ImportError("Optional dependency unavailable")
        return original_import(name, *args, **kwargs)

    with monkeypatch.context() as patcher:
        patcher.setattr(builtins, "__import__", without_dependency)
        with pytest.raises(ExternalImportError, match=message):
            importer(path, kind)._load_tables()


def test_unknown_table_can_be_mapped_by_explicit_profile(tmp_path):
    path = tmp_path / "exportacao.csv"
    path.write_text("id,nome\n1,Ana\n", encoding="utf-8")
    reader = importer(path, profile="clientes")
    rows = reader._cliente_rows()
    assert [(row["CODCLI"], row["NOMECLI"]) for row in rows] == [("1", "Ana")]
    assert reader._produto_rows() == []
    assert reader._os_rows() == []


def test_empty_unknown_table_does_not_invent_entity(tmp_path):
    path = tmp_path / "exportacao.csv"
    path.write_text("id,nome\n", encoding="utf-8")
    reader = importer(path)
    schema = reader.inspect_schema()
    assert schema["tables"]["exportacao"]["columns"] == []
    assert all(not schema["detected_entities"][key] for key in
               ("clientes", "produtos", "ordens_servico", "financeiro"))


def test_zip_source_reads_historical_order_items(tmp_path):
    archive = tmp_path / "cplus-normalizado.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "OS_PRODSERV.csv",
            "CODOS,CODPROD,QUANTIDADE,TIPO,VALORUNITARIO,VALORTOTAL,COMPLEMENTO,NOMEPROD\n"
            "42,7,2,P,10.25,20.50,,Display\n"
            ",7,1,P,2,2,,No source OS\n",
        )
    reader = importer(archive, "zip")
    assert reader._items_by_os() == {
        "42": [{
            "CODOS": "42", "CODPROD": "7", "QUANTIDADE": "2", "TIPO": "P",
            "VALORUNITARIO": "10.25", "VALORTOTAL": "20.50", "COMPLEMENTO": None,
            "NOMEPROD": "Display",
        }]
    }


def test_zip_source_preserves_legacy_report_text_and_metadata(tmp_path):
    archive = tmp_path / "cplus-laudos.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "OS_LAUDO.csv",
            "CODOS,CODLAUDO,DATA,LAUDO,TECNICO_NOME\n"
            '42,5,"2026-01-02T10:30:00","Diagnóstico preservado",Ana\n',
        )
    reader = importer(archive, "zip")
    assert reader._laudos_by_os() == {
        "42": ["Laudo histórico CPlus — 02/01/2026 10:30 — Técnico: Ana\nDiagnóstico preservado"]
    }


def test_zip_source_reads_sales_and_receipts(tmp_path):
    archive = tmp_path / "cplus-vendas.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "vendas.csv",
            "CODMOVENDA,DATA,VALORTOTALNOTA,VALOR_RECEBIDO,FORMA_PAGAMENTO,CODOS,FLAGCANCELADA\n"
            "200,2026-01-04,55.00,55.00,Dinheiro,42,N\n",
        )
    reader = importer(archive, "zip")
    assert reader._sale_rows() == [{
        "CODMOVENDA": "200", "DATA": "2026-01-04", "VALORTOTALNOTA": "55.00",
        "VALOR_RECEBIDO": "55.00", "FORMA_PAGAMENTO": "Dinheiro", "CODOS": "42",
        "FLAGCANCELADA": "N",
    }]


def test_zip_source_reads_historical_purchase_lines(tmp_path):
    archive = tmp_path / "cplus-compras.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("compras.csv", "CODMOVENTR,CODFORN,DATA,VALORTOTALNOTA,OBS,FLAGCANCELADA\n15,9,2026-01-04,20.50,,N\n")
        bundle.writestr("itens_compra.csv", "CODMOVENTR,CODPROD,QUANTIDADE,VALORUNITARIO,VALORTOTAL\n15,2,2,10.25,20.50\n")
    reader = importer(archive, "zip")
    assert reader._purchase_rows() == [{
        "CODMOVENTR": "15", "CODFORN": "9", "DATA": "2026-01-04", "VALORTOTALNOTA": "20.50",
        "OBS": None, "FLAGCANCELADA": "N",
    }]
    assert reader._purchase_items_by_id() == {"15": [{
        "CODMOVENTR": "15", "CODPROD": "2", "QUANTIDADE": "2", "VALORUNITARIO": "10.25",
        "VALORTOTAL": "20.50", "COMPLEMENTO": None, "NOMEPROD": None,
    }]}
