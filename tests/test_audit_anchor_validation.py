"""Reject malformed, stale, and unsafe independent audit anchors."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts import audit_anchor


def payload():
    return {"kind": "audit-chain-anchor", "created_at": datetime.now(timezone.utc).isoformat(), "checked": 0, "last_event_id": None, "head_hash": "GENESIS"}


@pytest.mark.parametrize("change", [
    {"kind": "unknown"}, {"created_at": "2026-01-01"}, {"checked": True},
    {"checked": -1}, {"last_event_id": 0}, {"last_event_id": True},
    {"head_hash": None}, {"head_hash": "bad"}, {"checked": 1},
    {"last_event_id": 1, "checked": 2, "head_hash": "a" * 64},
    {"last_event_id": 1, "checked": 1, "head_hash": "bad"},
    {"created_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()},
])
def test_invalid_anchor_content(tmp_path, change):
    path = tmp_path / "anchor.json"
    path.write_text(json.dumps(payload() | change))
    with pytest.raises(ValueError, match="Conteúdo"):
        audit_anchor.read_anchor(path)


@pytest.mark.parametrize("contents", ["{", "[]", "null", "{}", '{"created_at": 1}'])
def test_invalid_anchor_format(tmp_path, contents):
    path = tmp_path / "anchor.json"
    path.write_text(contents)
    with pytest.raises(ValueError, match="Formato"):
        audit_anchor.read_anchor(path)


def test_missing_oversized_and_symlink_anchors(tmp_path):
    path = tmp_path / "anchor.json"
    with pytest.raises(ValueError, match="Arquivo"):
        audit_anchor.read_anchor(path)
    path.write_bytes(b"x" * 4097)
    with pytest.raises(ValueError, match="Arquivo"):
        audit_anchor.read_anchor(path)
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="Arquivo"):
        audit_anchor.read_anchor(link)
    with pytest.raises(ValueError, match="simbólico"):
        audit_anchor.publish_anchor(link, {"errors": [], "legacy": 0})


@pytest.mark.parametrize("result", [{"errors": ["broken"], "legacy": 0}, {"errors": [], "legacy": 1}])
def test_inconsistent_chain_cannot_be_published(tmp_path, result):
    with pytest.raises(ValueError, match="inconsistente"):
        audit_anchor.publish_anchor(tmp_path, result)
    assert list(tmp_path.iterdir()) == []


def test_latest_anchor_checks_age_and_chooses_latest(tmp_path):
    with pytest.raises(ValueError, match="positivo"):
        audit_anchor.latest_anchor(tmp_path, 0)
    assert audit_anchor.latest_anchor(tmp_path, 1) is None
    path = tmp_path / ("old" + audit_anchor.SUFFIX)
    data = payload() | {"created_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()}
    path.write_text(json.dumps(data))
    with pytest.raises(RuntimeError, match="excede"):
        audit_anchor.latest_anchor(tmp_path, 1)
    latest = audit_anchor.publish_anchor(tmp_path, {"errors": [], "legacy": 0, "checked": 1, "last_event_id": 1, "head_hash": "a" * 64})
    assert audit_anchor.latest_anchor(tmp_path, 1)[0] == latest
