#!/usr/bin/env python3
"""Check that recent encrypted database and private-storage backups exist."""
from __future__ import annotations

import argparse
import json
import math
import stat
import time
from datetime import datetime
from pathlib import Path

try:
    from scripts.backup_secure import file_sha256
except ModuleNotFoundError:  # execução direta a partir de scripts/
    from backup_secure import file_sha256

BACKUP_PATTERNS = {
    "database-backup": "zokyo_*.sql.gz.enc",
    "private-storage-backup": "zokyo_uploads_*.tar.gz.enc",
}


def check_backup_freshness(directory: Path, max_age_hours: float, *, now: float | None = None) -> dict[str, float]:
    if not math.isfinite(max_age_hours) or max_age_hours <= 0:
        raise ValueError("A idade máxima deve ser positiva.")
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Diretório de backups inválido ou indisponível.")
    max_age = max_age_hours * 60 * 60
    ages: dict[str, float] = {}
    for kind, pattern in BACKUP_PATTERNS.items():
        candidates = [
            path for path in directory.glob(pattern)
            if path.is_file() and not path.is_symlink()
        ]
        if not candidates:
            raise RuntimeError(f"Backup obrigatório ausente: {kind}.")
        latest = max(candidates, key=lambda path: path.stat().st_mtime)
        metadata_path = Path(str(latest) + ".json")
        try:
            if not stat.S_ISREG(metadata_path.lstat().st_mode):
                raise OSError("Metadata must be a regular file")
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Metadata do backup inválida: {kind}.") from exc
        if (
            not isinstance(metadata, dict)
            or not stat.S_ISREG(latest.lstat().st_mode)
            or latest.stat().st_size == 0
            or metadata.get("kind") != kind
            or metadata.get("output_file") != latest.name
            or metadata.get("output_size_bytes") != latest.stat().st_size
        ):
            raise RuntimeError(f"Metadata do backup divergente: {kind}.")
        modified_at = latest.stat().st_mtime
        try:
            created_at = datetime.fromisoformat(metadata["created_at"])
            if created_at.tzinfo is None:
                raise ValueError("Timezone required")
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Data de criação do backup inválida: {kind}.") from exc
        current_time = time.time() if now is None else now
        created_timestamp = created_at.timestamp()
        if max(modified_at, created_timestamp) > current_time:
            raise RuntimeError(f"Backup com data no futuro: {kind}.")
        age = current_time - min(modified_at, created_timestamp)
        if age > max_age:
            raise RuntimeError(f"Backup obrigatório vencido: {kind}.")
        if metadata.get("output_sha256") != file_sha256(latest):
            raise RuntimeError(f"Checksum do backup divergente: {kind}.")
        ages[kind] = age / 3600
    return ages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True)
    parser.add_argument("--max-age-hours", type=float, default=30)
    args = parser.parse_args()
    try:
        ages = check_backup_freshness(Path(args.directory), args.max_age_hours)
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"Verificação de backup falhou. {exc}\n")
    except OSError:
        parser.exit(1, "Verificação de backup falhou ao acessar os arquivos.\n")
    for kind, age_hours in ages.items():
        print(f"{kind}: age={age_hours:.2f}h")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
