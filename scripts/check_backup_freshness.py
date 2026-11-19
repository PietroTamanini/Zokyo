#!/usr/bin/env python3
"""Check that recent encrypted database and private-storage backups exist."""
from __future__ import annotations

import argparse
import json
import stat
import time
from pathlib import Path

BACKUP_PATTERNS = {
    "database-backup": "zokyo_*.sql.gz.enc",
    "private-storage-backup": "zokyo_uploads_*.tar.gz.enc",
}


def check_backup_freshness(directory: Path, max_age_hours: float, *, now: float | None = None) -> dict[str, float]:
    if max_age_hours <= 0:
        raise ValueError("A idade máxima deve ser positiva.")
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Diretório de backups inválido ou indisponível.")
    current_time = time.time() if now is None else now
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
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Metadata do backup inválida: {kind}.") from exc
        if (
            not stat.S_ISREG(latest.lstat().st_mode)
            or metadata.get("kind") != kind
            or metadata.get("output_file") != latest.name
            or metadata.get("output_size_bytes") != latest.stat().st_size
        ):
            raise RuntimeError(f"Metadata do backup divergente: {kind}.")
        age = max(0.0, current_time - latest.stat().st_mtime)
        if age > max_age:
            raise RuntimeError(f"Backup obrigatório vencido: {kind}.")
        ages[kind] = age / 3600
    return ages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True)
    parser.add_argument("--max-age-hours", type=float, default=30)
    args = parser.parse_args()
    ages = check_backup_freshness(Path(args.directory), args.max_age_hours)
    for kind, age_hours in ages.items():
        print(f"{kind}: age={age_hours:.2f}h")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
