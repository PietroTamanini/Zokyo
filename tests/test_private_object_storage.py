"""Private S3 operations keep encryption and atomic local downloads."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

from app.services import object_storage as storage


@pytest.fixture
def context(monkeypatch):
    app = Flask(__name__)
    app.config.update(S3_BUCKET="private-test-bucket", S3_ENDPOINT_URL="https://s3.example.test", S3_REGION="test-region", S3_ACCESS_KEY_ID="test-id", S3_SECRET_ACCESS_KEY="test-secret")
    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=factory))
    with app.app_context():
        yield app, client, factory


@pytest.mark.parametrize("key", ["", "/absolute", "../outside", "nested/../../outside"])
def test_invalid_keys_are_rejected(key):
    with pytest.raises(ValueError, match="inválida"):
        storage._safe_key(key)


def test_upload_encrypts_at_rest_and_delete_uses_same_bucket(context):
    app, client, factory = context
    storage.put("reports/test.pdf", b"synthetic", "application/pdf")
    assert client.put_object.call_args.kwargs == dict(Bucket="private-test-bucket", Key="reports/test.pdf", Body=b"synthetic", ContentType="application/pdf", ServerSideEncryption="AES256")
    app.config["S3_SSE"] = "aws:kms"
    storage.put("reports/second.pdf", b"synthetic")
    assert client.put_object.call_args.kwargs["ServerSideEncryption"] == "aws:kms"
    storage.delete("reports/test.pdf")
    client.delete_object.assert_called_once_with(Bucket="private-test-bucket", Key="reports/test.pdf")
    assert factory.call_args.kwargs["endpoint_url"] == "https://s3.example.test"


def test_upload_passes_open_file_to_s3(context, tmp_path):
    _, client, _ = context
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"fixture")
    with photo.open("rb") as stream:
        def receive(**request):
            assert request["Body"] is stream
            assert request["Body"].read() == b"fixture"
            assert request["ServerSideEncryption"] == "AES256"

        client.put_object.side_effect = receive
        storage.put("reports/photo.jpg", stream, "image/jpeg")
    client.put_object.assert_called_once()


@pytest.mark.parametrize("fails", [False, True])
def test_download_is_atomic_and_removes_partial_files(context, tmp_path, fails):
    _, client, _ = context
    def download(bucket, key, temporary):
        assert bucket == "private-test-bucket"
        assert key == "reports/test.pdf"
        Path(temporary).write_bytes(b"partial" if fails else b"complete")
        if fails:
            raise OSError("interrupted")
    client.download_file.side_effect = download
    target = tmp_path / "cache/test.pdf"
    if fails:
        with pytest.raises(OSError, match="interrupted"):
            storage.hydrate("reports/test.pdf", target)
        assert not target.exists()
        assert list(target.parent.iterdir()) == []
    else:
        assert storage.hydrate("reports/test.pdf", target) == target
        assert target.read_bytes() == b"complete"
        storage.hydrate("reports/test.pdf", target)
        client.download_file.assert_called_once()


def test_disabled_storage_never_creates_client_or_local_file(context, tmp_path):
    app, _, factory = context
    app.config["S3_BUCKET"] = ""
    storage.put("key", b"data")
    storage.delete("key")
    target = tmp_path / "missing"
    assert storage.hydrate("key", target) == target
    assert not target.exists()
    factory.assert_not_called()
