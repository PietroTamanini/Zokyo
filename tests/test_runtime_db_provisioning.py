"""The runtime database account must never gain schema or global privileges."""
from unittest.mock import MagicMock

import pytest

from scripts import provision_runtime_db as provisioning


@pytest.fixture
def arguments():
    return dict(host="db", database="zokyo", owner_user="owner", root_password="test-root-password", runtime_user="runtime", runtime_password="test-runtime-password-long-enough")  # pragma: allowlist secret — credenciais fictícias de teste


@pytest.mark.parametrize("changes", [
    {"database": "db`; DROP DATABASE x"}, {"runtime_user": "invalid-user"},
    {"runtime_user": "ROOT"}, {"runtime_user": "OWNER"},
    {"root_password": ""}, {"runtime_password": "short"},  # pragma: allowlist secret — credenciais fictícias de teste
])
def test_invalid_credentials_never_open_connection(monkeypatch, arguments, changes):
    connection = MagicMock()
    monkeypatch.setattr(provisioning.pymysql, "connect", connection)
    with pytest.raises(ValueError):
        provisioning.provision_runtime_user(**(arguments | changes))
    connection.assert_not_called()


@pytest.mark.parametrize("extra_grant", [None, "GRANT ALL PRIVILEGES ON *.* TO runtime", "GRANT SELECT ON `ZOKYO`.* TO runtime"])
def test_grants_are_verified_and_connection_always_closed(monkeypatch, arguments, extra_grant):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    grants = [("GRANT USAGE ON *.* TO runtime",), ("GRANT SELECT, INSERT, UPDATE, DELETE ON `ZOKYO`.* TO runtime",)]
    if extra_grant:
        grants.append((extra_grant,))
    cursor.fetchall.return_value = grants
    monkeypatch.setattr(provisioning.pymysql, "connect", MagicMock(return_value=connection))
    if extra_grant:
        with pytest.raises(RuntimeError, match="concessões"):
            provisioning.provision_runtime_user(**arguments)
    else:
        result = provisioning.provision_runtime_user(**arguments)
        assert result["privileges"] == "SELECT, INSERT, UPDATE, DELETE"
        statements = cursor.execute.call_args_list
        assert len(statements) == 5
        assert statements[2].args[0].startswith("REVOKE ALL PRIVILEGES")
        assert statements[3].args[1] == ("runtime", "%")
        assert arguments["runtime_password"] not in statements[0].args[0]
    connection.close.assert_called_once()


def test_main_passes_environment_without_printing_password(monkeypatch, capsys):
    values = {"MYSQL_HOST": "database", "MYSQL_PORT": "3307", "MYSQL_DATABASE": "zokyo", "MYSQL_USER": "owner", "MYSQL_ROOT_PASSWORD": "secret-root", "APP_DB_USER": "runtime", "APP_DB_PASSWORD": "secret-runtime"}  # pragma: allowlist secret — credenciais fictícias de teste
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    provision = MagicMock(return_value={"database": "zokyo", "runtime_user": "runtime", "privileges": "SELECT"})
    monkeypatch.setattr(provisioning, "provision_runtime_user", provision)
    provisioning.main()
    assert provision.call_args.kwargs["port"] == "3307"
    output = capsys.readouterr().out
    assert "runtime" in output
    assert "secret-root" not in output
    assert "secret-runtime" not in output
