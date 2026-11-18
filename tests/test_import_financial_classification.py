"""Financial imports classify each record once, independently of paid-status aliases."""
import pytest

from app.services.external_database_importer import FirebirdCredentials, GenericExternalImporter


@pytest.mark.parametrize("kind", ["despesa", "expense", "pagar", "payable", " DESPESA "])
@pytest.mark.parametrize("paid", ["paid", "pago", "true", "1", "Y", "N", " paid ", " pago "])
def test_expense_is_never_reimported_as_income(kind, paid):
    reader = GenericExternalImporter(FirebirdCredentials(database_path="unused.csv", source_type="csv"))
    reader._tables_cache = {"financeiro": [{"id": "expense-1", "tipo": kind, "status": paid, "valor": "10.50"}, {"id": "income-1", "tipo": "receita", "status": paid, "valor": "20.50"}]}
    expenses = reader._contapagar_rows()
    income = reader._contareceber_rows()
    assert [row["CODCP"] for row in expenses] == ["expense-1"]
    assert [row["CODCP"] for row in income] == ["income-1"]
    assert expenses[0]["FLAGPAGO"] == ("N" if paid == "N" else "Y")
    assert len(expenses) + len(income) == 2
