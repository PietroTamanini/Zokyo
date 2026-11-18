"""Crypto configuration and malformed values fail closed without data loss."""
import base64
import json

import pytest
from flask import Flask

from app.utils import blind_index as indexes
from app.utils import field_crypto as crypto


@pytest.fixture
def context(monkeypatch):
    for name in ["BLIND_INDEX_KEY", "ENCRYPTION_SALT", "FLASK_ENV"]:
        monkeypatch.delenv(name, raising=False)
    app = Flask(__name__)
    app.config.update(SECRET_KEY="test-secret", TESTING=True)  # pragma: allowlist secret — credenciais fictícias de teste
    with app.app_context():
        yield app


@pytest.mark.parametrize("encoded", ["a", "é", base64.urlsafe_b64encode(b"short").decode()])
def test_blind_index_rejects_invalid_key(context, monkeypatch, encoded):
    monkeypatch.setenv("BLIND_INDEX_KEY", encoded)
    with pytest.raises(RuntimeError, match="BLIND_INDEX_KEY"):
        indexes.blind_index_key()


def test_explicit_index_key_and_production_requirement(context, monkeypatch):
    monkeypatch.setenv("BLIND_INDEX_KEY", base64.urlsafe_b64encode(b"x" * 32).decode())
    assert indexes.blind_index_key() == b"x" * 32
    monkeypatch.delenv("BLIND_INDEX_KEY")
    monkeypatch.setenv("FLASK_ENV", "production")
    with pytest.raises(RuntimeError, match="produção"):
        indexes.blind_index_key()
    with pytest.raises(RuntimeError, match="produção"):
        crypto._salt()


@pytest.mark.parametrize("encoded", ["a", base64.b64encode(b"short").decode()])
def test_encryption_rejects_invalid_salt(context, monkeypatch, encoded):
    monkeypatch.setenv("ENCRYPTION_SALT", encoded)
    with pytest.raises(RuntimeError, match="ENCRYPTION_SALT"):
        crypto._salt()


def test_weak_application_secret_requires_testing_or_debug(context):
    context.testing = False
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        crypto.get_fernet()
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        indexes.blind_index_key()


def test_text_index_normalization_and_empty_values(context):
    assert indexes.normalize_for_index("  A   B  ", "text") == "a b"
    assert indexes.blind_index("   ") is None
    assert indexes.blind_index("A  B") == indexes.blind_index(" a b ")


@pytest.mark.parametrize("value", [None, "", "plain"])
def test_text_type_roundtrip(context, value):
    field = crypto.EncryptedText()
    assert field.process_result_value(field.process_bind_param(value, None), None) == value


def test_encrypted_json_rejects_invalid_input_and_plaintext_shape(context):
    field = crypto.EncryptedJSON()
    assert field.process_bind_param(None, None) is None
    assert field.process_result_value(None, None) is None
    with pytest.raises(ValueError, match="objeto JSON"):
        field.process_bind_param([], None)
    for value in ["invalid", json.dumps([])]:
        with pytest.raises(crypto.FieldDecryptionError):
            field.process_result_value(crypto.encrypt_value(value), None)


def test_three_layers_of_legacy_encryption_can_be_read(context):
    value = "private fixture"
    for _ in range(3):
        value = crypto.PREFIX + crypto.get_fernet().encrypt(value.encode()).decode()
    assert crypto.decrypt_value(value) == "private fixture"
