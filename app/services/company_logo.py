"""Validação e armazenamento de logos de empresa."""

import hashlib
import io
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from flask import current_app
from PIL import Image, ImageOps

MAX_LOGO_BYTES = 10 * 1024 * 1024
LOGO_URL = re.compile(r"/logos-empresa/([1-9][0-9]{0,18})/([a-f0-9]{64}\.png)")


def company_logo_path(url):
    match = LOGO_URL.fullmatch(url or "")
    if not match:
        return None
    company, filename = match.groups()
    return Path(current_app.instance_path) / "uploads" / "logos" / company / filename


def save_company_logo(upload, company_id):
    raw = upload.stream.read(MAX_LOGO_BYTES + 1)
    if len(raw) > MAX_LOGO_BYTES:
        raise ValueError("A logo deve ter até 10 MB.")
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            if max(image.size) > 4096:
                raise ValueError("A logo deve ter até 4096 pixels por lado.")
            logo = ImageOps.exif_transpose(image).convert("RGBA")
            logo.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            logo.info.clear()
            output = io.BytesIO()
            logo.save(output, format="PNG")
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Envie uma imagem válida em PNG, JPEG ou WebP.") from exc

    data = output.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    url = f"/logos-empresa/{company_id}/{digest}.png"
    path = company_logo_path(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return url
