"""Upload e leitura segura de sites estaticos publicados por tenant."""
from __future__ import annotations

import ntpath
import shutil
import stat
import tempfile
import uuid
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

from flask import current_app, send_from_directory

from app.extensions import db
from app.models import TenantSite


class SiteBundleError(ValueError):
    pass


def _is_reserved_name(name: str) -> bool:
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def _root() -> Path:
    configured = current_app.config.get("SITES_UPLOAD_FOLDER")
    root = Path(configured) if configured else Path(current_app.instance_path) / "uploads" / "sites"
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def _safe_member(name: str) -> str:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if not normalized or not path.parts or path.is_absolute() or ".." in path.parts:
        raise SiteBundleError("O ZIP possui um caminho de arquivo inválido.")
    if len(normalized.encode("utf-8")) > 1024 or any(len(part.encode("utf-8")) > 255 for part in path.parts):
        raise SiteBundleError("O ZIP possui um caminho de arquivo extenso demais.")
    if any(
        part.endswith((" ", "."))
        or _is_reserved_name(part)
        or any(ord(char) < 32 or char in '<>:"|?*' for char in part)
        for part in path.parts
    ):
        raise SiteBundleError("O ZIP possui um nome de arquivo invalido.")
    if any(part in {".git", "__pycache__"} or part.startswith(".") for part in path.parts):
        raise SiteBundleError("O ZIP não pode conter arquivos ocultos ou .git.")
    if path.name.lower().removesuffix(".pub") in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"} or path.suffix.lower() in {
        ".pem", ".key", ".p12", ".pfx", ".sql", ".db", ".sqlite", ".sqlite3", ".fdb",
    }:
        raise SiteBundleError("O ZIP não pode conter chaves, bancos ou dumps de dados.")
    return "/".join(path.parts)


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK


def publish_bundle(site: TenantSite, uploaded_file) -> dict:
    """Extrai ZIP em area isolada e publica atomicamente a nova versao."""
    if not uploaded_file or not uploaded_file.filename:
        raise SiteBundleError("Selecione um arquivo ZIP do site.")
    if not uploaded_file.filename.lower().endswith(".zip"):
        raise SiteBundleError("Envie um arquivo .zip com o index.html e os assets do site.")

    max_bytes = int(current_app.config.get("SITES_MAX_BUNDLE_MB", 50)) * 1024 * 1024
    max_files = int(current_app.config.get("SITES_MAX_FILES", 2000))
    root = _root()
    tenant_root = (root / str(site.organization_id)).resolve()
    tenant_root.mkdir(parents=True, exist_ok=True)
    version = uuid.uuid4().hex
    final_dir = tenant_root / version
    temp_dir = Path(tempfile.mkdtemp(prefix=f".{version}-", dir=tenant_root))

    try:
        uploaded_file.stream.seek(0, 2)
        if uploaded_file.stream.tell() > max_bytes + 1024 * 1024:
            raise SiteBundleError("O arquivo ZIP excede o limite de upload.")
        uploaded_file.stream.seek(0)
        with zipfile.ZipFile(uploaded_file.stream) as archive:
            entries = archive.infolist()
            if len(entries) > max_files:
                raise SiteBundleError(f"O site excede o limite de {max_files} entradas no ZIP.")
            members = [item for item in entries if not item.is_dir()]
            total_size = sum(item.file_size for item in members)
            if total_size > max_bytes:
                raise SiteBundleError(f"O site excede o limite de {max_bytes // (1024 * 1024)} MB.")
            if any(_is_symlink(item) for item in entries):
                raise SiteBundleError("O ZIP não pode conter links simbólicos.")
            entries = [item for item in entries if not (item.is_dir() and item.orig_filename == "./")]
            validated = [_safe_member(item.orig_filename) for item in entries]
            if len({name.casefold() for name in validated}) != len(validated):
                raise SiteBundleError("O ZIP possui caminhos de arquivo duplicados.")
            names = [name for item, name in zip(entries, validated) if not item.is_dir()]
            file_paths = {PurePosixPath(name.casefold()) for name in names}
            if any(parent in file_paths for name in validated for parent in PurePosixPath(name.casefold()).parents):
                raise SiteBundleError("O ZIP usa o mesmo caminho para arquivo e pasta.")
            entrypoint = next((name for name in names if name.lower() == "index.html"), None)
            if not entrypoint:
                # Aceita ZIP contendo uma pasta raiz (ex.: site/dist/index.html).
                prefixes = {name.split("/", 1)[0] for name in names if "/" in name}
                if len(prefixes) == 1:
                    prefix = next(iter(prefixes)) + "/"
                    entrypoint = next((name[len(prefix):] for name in names if name.startswith(prefix) and name[len(prefix):].lower() == "index.html"), None)
                    if entrypoint:
                        if not all(name.startswith(prefix) for name in names):
                            raise SiteBundleError("O ZIP deve conter somente os arquivos da pasta raiz do site.")
                        names = [name[len(prefix):] for name in names]
                if not entrypoint:
                    raise SiteBundleError("O ZIP precisa conter um index.html na raiz.")

            for item, name in zip(members, names):
                target = (temp_dir / name).resolve()
                if temp_dir.resolve() not in target.parents:
                    raise SiteBundleError("Caminho de arquivo fora da pasta do site.")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)
        temp_dir.rename(final_dir)
        site.site_mode = "upload"
        site.site_bundle_version = version
        site.site_bundle_entrypoint = entrypoint or "index.html"
        site.site_bundle_uploaded_at = datetime.now(timezone.utc)
        site.site_bundle_file_count = len(names)
        site.site_bundle_size_bytes = sum(item.file_size for item in members)
        db.session.flush()
        return {"version": version, "files": len(names), "size_bytes": site.site_bundle_size_bytes}
    except Exception as exc:
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
        if final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
        if isinstance(exc, (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError)):
            raise SiteBundleError("O ZIP é inválido, cifrado ou usa compressão não suportada.") from exc
        raise


def bundle_directory(site: TenantSite) -> Path | None:
    if site.site_mode != "upload" or not site.site_bundle_version:
        return None
    directory = (_root() / str(site.organization_id) / site.site_bundle_version).resolve()
    if not directory.is_dir() or _root() not in directory.parents:
        return None
    return directory


def send_bundle_file(site: TenantSite, path: str):
    directory = bundle_directory(site)
    if not directory:
        return None
    clean = (path or "").strip("/") or site.site_bundle_entrypoint or "index.html"
    candidate = (directory / clean).resolve()
    if directory not in candidate.parents and candidate != directory:
        return None
    if not candidate.is_file():
        if "." not in Path(clean).name:
            clean = site.site_bundle_entrypoint or "index.html"
        else:
            return None
    cache_seconds = 0 if clean.lower().endswith((".html", ".htm")) else 3600
    return send_from_directory(directory, clean, conditional=True, max_age=cache_seconds)


def unpublish_bundle(site: TenantSite) -> bool:
    """Remove a versao ativa e deixa o site sem conteudo publicado."""
    directory = bundle_directory(site)
    if directory:
        shutil.rmtree(directory, ignore_errors=True)
    site.site_mode = "builder"
    site.site_bundle_version = None
    site.site_bundle_entrypoint = "index.html"
    site.site_bundle_uploaded_at = None
    site.site_bundle_file_count = None
    site.site_bundle_size_bytes = None
    db.session.flush()
    return bool(directory)
