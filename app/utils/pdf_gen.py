"""Geração determinística do PDF de ordem de serviço com ReportLab."""
from __future__ import annotations

import io
import logging
from pathlib import Path
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)


def _pdf_via_reportlab(os_obj) -> bytes:
    """Gera a OS em A4 paisagem, com duas vias do cliente."""
    from flask import current_app
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    models = __import__("app.models", fromlist=["Configuracao"])
    cfg = models.Configuracao.get(getattr(os_obj, "organization_id", None))
    cliente = getattr(os_obj, "cliente", None)
    codigo_os = getattr(os_obj, "codigo_os", f"{getattr(os_obj, 'id', 0):04d}")
    page_w, page_h = landscape(A4)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    c.setTitle(f"OS {codigo_os}")

    accent = colors.HexColor("#111111")
    accent_dark = colors.HexColor("#111111")
    accent_soft = colors.HexColor("#f3f4f6")
    ink = colors.HexColor("#111827")
    muted = colors.HexColor("#4b5563")
    border = colors.HexColor("#1f2937")
    hairline = colors.HexColor("#9ca3af")
    paper = colors.white
    panel = colors.HexColor("#f9fafb")

    def clean(value, fallback="-"):
        text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
        return text or fallback

    def digits(value):
        return "".join(ch for ch in str(value or "") if ch.isdigit())

    def date_fmt(value):
        return value.strftime("%d/%m/%Y") if value else "-"

    def brl(value):
        amount = float(value or 0)
        formatted = f"{amount:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        return f"R$ {formatted}"

    def phone_fmt(value):
        raw = digits(value)
        if len(raw) == 11:
            return f"({raw[:2]}) {raw[2:7]}-{raw[7:]}"
        if len(raw) == 10:
            return f"({raw[:2]}) {raw[2:6]}-{raw[6:]}"
        return clean(value)

    def doc_fmt():
        if not cliente:
            return "-"
        if getattr(cliente, "documento", ""):
            return cliente.documento
        raw = digits(getattr(cliente, "cpf", "") or getattr(cliente, "cnpj", ""))
        return raw or "-"

    def company_lines():
        location = " - ".join(part for part in [cfg.endereco, cfg.cidade, cfg.uf] if part)
        return clean(cfg.nome_empresa, "Nome da loja"), clean(cfg.subtitulo_empresa, "Assistência técnica e manutenção"), location

    def header_channels():
        row1 = []
        if getattr(cfg, "whatsapp_publico", None):
            row1.append(("whatsapp", phone_fmt(cfg.whatsapp_publico)))
        if getattr(cfg, "instagram_url", None):
            insta = clean(cfg.instagram_url, "").removeprefix("https://").removeprefix("http://").removeprefix("www.")
            insta = insta.removeprefix("instagram.com/").strip("/")
            row1.append(("instagram", f"@{insta}" if insta and not insta.startswith("@") else insta))
        if getattr(cfg, "site_url", None):
            site = clean(cfg.site_url, "").removeprefix("https://").removeprefix("http://").rstrip("/")
            row1.append(("site", site))
        row2 = []
        if getattr(cfg, "email", None):
            row2.append(("email", clean(cfg.email, "")))
        location = " - ".join(part for part in [cfg.endereco, cfg.cidade, cfg.uf] if part)
        if location:
            row2.append(("address", location))
        return row1, row2

    _SVG_ICON_PATHS = {
        "whatsapp": (
            "M3.50002 12C3.50002 7.30558 7.3056 3.5 12 3.5C16.6944 3.5 20.5 7.30558 20.5 12"
            "C20.5 16.6944 16.6944 20.5 12 20.5C10.3278 20.5 8.77127 20.0182 7.45798 19.1861"
            "C7.21357 19.0313 6.91408 18.9899 6.63684 19.0726L3.75769 19.9319L4.84173 17.3953"
            "C4.96986 17.0955 4.94379 16.7521 4.77187 16.4751C3.9657 15.176 3.50002 13.6439 3.50002 12Z"
            "M12 1.5C6.20103 1.5 1.50002 6.20101 1.50002 12C1.50002 13.8381 1.97316 15.5683 2.80465 17.0727"
            "L1.08047 21.107C0.928048 21.4637 0.99561 21.8763 1.25382 22.1657"
            "C1.51203 22.4552 1.91432 22.5692 2.28599 22.4582L6.78541 21.1155"
            "C8.32245 21.9965 10.1037 22.5 12 22.5C17.799 22.5 22.5 17.799 22.5 12"
            "C22.5 6.20101 17.799 1.5 12 1.5Z"
            "M14.2925 14.1824L12.9783 15.1081C12.3628 14.7575 11.6823 14.2681 10.9997 13.5855"
            "C10.2901 12.8759 9.76402 12.1433 9.37612 11.4713L10.2113 10.7624"
            "C10.5697 10.4582 10.6678 9.94533 10.447 9.53028L9.38284 7.53028"
            "C9.23954 7.26097 8.98116 7.0718 8.68115 7.01654C8.38113 6.96129 8.07231 7.046 7.84247 7.24659"
            "L7.52696 7.52195C6.76823 8.18414 6.3195 9.2723 6.69141 10.3741"
            "C7.07698 11.5163 7.89983 13.314 9.58552 14.9997C11.3991 16.8133 13.2413 17.5275 14.3186 17.8049"
            "C15.1866 18.0283 16.008 17.7288 16.5868 17.2572L17.1783 16.7752"
            "C17.4313 16.5691 17.5678 16.2524 17.544 15.9269C17.5201 15.6014 17.3389 15.308 17.0585 15.1409"
            "L15.3802 14.1409C15.0412 13.939 14.6152 13.9552 14.2925 14.1824Z"
        ),
        "instagram": (
            "M2 6C2 3.79086 3.79086 2 6 2H18C20.2091 2 22 3.79086 22 6V18C22 20.2091 20.2091 22 18 22"
            "H6C3.79086 22 2 20.2091 2 18V6ZM6 4C4.89543 4 4 4.89543 4 6V18C4 19.1046 4.89543 20 6 20"
            "H18C19.1046 20 20 19.1046 20 18V6C20 4.89543 19.1046 4 18 4H6Z"
            "M12 9C10.3431 9 9 10.3431 9 12C9 13.6569 10.3431 15 12 15C13.6569 15 15 13.6569 15 12"
            "C15 10.3431 13.6569 9 12 9ZM7 12C7 9.23858 9.23858 7 12 7C14.7614 7 17 9.23858 17 12"
            "C17 14.7614 14.7614 17 12 17C9.23858 17 7 14.7614 7 12Z"
            "M17.5 8C18.3284 8 19 7.32843 19 6.5C19 5.67157 18.3284 5 17.5 5"
            "C16.6716 5 16 5.67157 16 6.5C16 7.32843 16.6716 8 17.5 8Z"
        ),
    }

    def draw_svg_icon(path_data, ix, iy, size=5.2):
        import re

        tokens = re.findall(r"[MLHVCZ]|-?\d+(?:\.\d+)?", path_data)
        path = c.beginPath()
        cx = cy = 0.0
        idx = 0
        while idx < len(tokens):
            cmd = tokens[idx]
            idx += 1
            if cmd == "M":
                cx, cy = float(tokens[idx]), float(tokens[idx + 1])
                path.moveTo(cx, cy)
                idx += 2
            elif cmd == "L":
                cx, cy = float(tokens[idx]), float(tokens[idx + 1])
                path.lineTo(cx, cy)
                idx += 2
            elif cmd == "H":
                cx = float(tokens[idx])
                path.lineTo(cx, cy)
                idx += 1
            elif cmd == "V":
                cy = float(tokens[idx])
                path.lineTo(cx, cy)
                idx += 1
            elif cmd == "C":
                x1, y1, x2, y2, cx, cy = (float(tokens[idx + k]) for k in range(6))
                path.curveTo(x1, y1, x2, y2, cx, cy)
                idx += 6
            else:
                path.close()
        c.translate(ix, iy + size)
        c.scale(size / 24.0, -size / 24.0)
        c.drawPath(path, stroke=0, fill=1, fillMode=0)

    def draw_channel_icon(kind, ix, iy):
        c.saveState()
        c.setStrokeColor(muted)
        c.setFillColor(muted)
        c.setLineWidth(0.55)
        if kind in _SVG_ICON_PATHS:
            draw_svg_icon(_SVG_ICON_PATHS[kind], ix, iy)
        elif kind == "site":
            c.circle(ix + 2.5, iy + 2.5, 2.3, stroke=1, fill=0)
            c.line(ix + 0.2, iy + 2.5, ix + 4.8, iy + 2.5)
            c.ellipse(ix + 1.3, iy + 0.2, ix + 3.7, iy + 4.8, stroke=1, fill=0)
        elif kind == "email":
            c.roundRect(ix + 0.2, iy + 0.6, 4.6, 3.6, 0.5, stroke=1, fill=0)
            c.line(ix + 0.4, iy + 4.0, ix + 2.5, iy + 2.3)
            c.line(ix + 4.6, iy + 4.0, ix + 2.5, iy + 2.3)
        else:
            c.circle(ix + 2.5, iy + 3.1, 1.6, stroke=1, fill=0)
            c.circle(ix + 2.5, iy + 3.1, 0.45, stroke=0, fill=1)
            c.line(ix + 1.2, iy + 2.2, ix + 2.5, iy + 0.2)
            c.line(ix + 3.8, iy + 2.2, ix + 2.5, iy + 0.2)
        c.restoreState()

    def fit_text(text, max_width, font="Helvetica", size=7, min_size=4.6):
        text = clean(text, "")
        current_size = size
        while current_size > min_size and stringWidth(text, font, current_size) > max_width:
            current_size -= 0.2
        if stringWidth(text, font, current_size) <= max_width:
            return text, current_size
        while text and stringWidth(text, font, min_size) > max_width:
            text = text[:-1].rstrip()
        return text or "-", min_size

    def draw_fit_text(x, y, text, max_width, font="Helvetica", size=7, min_size=4.6):
        line_text, font_size = fit_text(text, max_width, font, size, min_size)
        c.setFont(font, font_size)
        c.drawString(x, y, line_text)

    def wrap_text(text, max_width, font="Helvetica", size=7, max_lines=3):
        words = clean(text, "").split()
        lines = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if stringWidth(candidate, font, size) <= max_width:
                current = candidate
            elif stringWidth(word, font, size) > max_width:
                if current:
                    lines.append(current)
                    current = ""
                chunk = ""
                for char in word:
                    candidate = f"{chunk}{char}"
                    if stringWidth(candidate, font, size) <= max_width:
                        chunk = candidate
                    else:
                        if chunk:
                            lines.append(chunk)
                        chunk = char
                    if len(lines) >= max_lines:
                        break
                current = chunk
            else:
                # Aqui current nunca esta vazio: com current vazio, candidate
                # seria a propria palavra e cairia em um dos ramos acima.
                lines.append(current)
                current = word
            if len(lines) >= max_lines:
                break
        if current and len(lines) < max_lines:
            lines.append(current)
        return lines or ["-"]

    def draw_wrapped(x, y, text, max_width, font="Helvetica", size=7, leading=10, max_lines=3):
        c.setFont(font, size)
        for idx, line_text in enumerate(wrap_text(text, max_width, font, size, max_lines)):
            c.drawString(x, y - idx * leading, line_text)

    def draw_label_line(x, y, width, label, value="", font_size=6):
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", font_size)
        c.drawString(x, y, label.upper())
        c.setStrokeColor(hairline)
        c.setLineWidth(0.45)
        c.line(x, y - 12, x + width, y - 12)
        if value:
            c.setFillColor(ink)
            draw_fit_text(x + 1, y - 9, value, width - 2, size=7, min_size=4.8)

    def logo_path():
        from app.services.company_logo import company_logo_path

        raw = clean(getattr(cfg, "logo_url", ""), "")
        if not raw:
            return None
        uploaded = company_logo_path(raw)
        if uploaded is not None:
            return uploaded if uploaded.is_file() else None
        parsed = urlparse(raw)
        candidate = None
        if parsed.scheme in {"http", "https"} and parsed.path.startswith("/static/"):
            candidate = Path(current_app.static_folder) / unquote(parsed.path.removeprefix("/static/"))
        elif raw.startswith("/static/"):
            candidate = Path(current_app.static_folder) / unquote(raw.removeprefix("/static/"))
        elif not parsed.scheme or Path(raw).is_absolute():
            candidate = (Path(current_app.root_path) / raw).resolve()
        if not candidate or not candidate.is_file():
            return None
        allowed = [Path(current_app.static_folder).resolve(), Path(current_app.instance_path).resolve()]
        resolved = candidate.resolve()
        return resolved if any(resolved == base or base in resolved.parents for base in allowed) else None

    resolved_logo = logo_path()
    law_notice = "Legislação de Santa Catarina - Lei Estadual 18.119/2021: equipamento não retirado em até 90 dias poderá permanecer na loja conforme aviso e política de retirada."

    def draw_logo(x, y, w, h):
        if resolved_logo:
            try:
                reader = ImageReader(str(resolved_logo))
                image_w, image_h = reader.getSize()
                usable_w = w
                usable_h = h
                scale = min(usable_w / image_w, usable_h / image_h)
                draw_w = image_w * scale
                draw_h = image_h * scale
                draw_x = x + (w - draw_w) / 2
                draw_y = y + (h - draw_h) / 2
                c.drawImage(reader, draw_x, draw_y, draw_w, draw_h, preserveAspectRatio=True, mask="auto")
                return
            except Exception as exc:
                logger.warning("Logo da OS não pôde ser carregado: %s", exc)
        c.setFillColor(accent_dark)
        c.setFont("Helvetica-Bold", 6)
        c.drawCentredString(x + w / 2, y + h / 2 - 2, "LOGO")

    def section_title(x, y, width, text):
        c.setFillColor(accent_soft)
        c.setStrokeColor(hairline)
        c.setLineWidth(0.35)
        c.roundRect(x, y - 8, width, 13, 3, stroke=1, fill=1)
        c.setFillColor(accent)
        c.roundRect(x, y - 8, 3, 13, 1.5, stroke=0, fill=1)
        c.setFillColor(accent_dark)
        c.setFont("Helvetica-Bold", 6.3)
        c.drawString(x + 7, y - 3, text.upper())

    def summary_chip(x, y, width, label, value):
        c.setFillColor(colors.HexColor("#ffffff"))
        c.setStrokeColor(hairline)
        c.setLineWidth(0.35)
        c.roundRect(x, y, width, 16, 4, stroke=1, fill=1)
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", 4.5)
        c.drawString(x + 5, y + 9.5, label.upper())
        c.setFillColor(ink)
        draw_fit_text(x + 5, y + 3, value, width - 10, font="Helvetica-Bold", size=6.6, min_size=4.8)

    def law_box(x, y, width):
        c.setFillColor(colors.HexColor("#ffffff"))
        c.setStrokeColor(hairline)
        c.setLineWidth(0.35)
        c.roundRect(x, y, width, 16, 4, stroke=1, fill=1)
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", 4.5)
        c.drawString(x + 5, y + 9.5, "RETIRADA EM ATÉ 90 DIAS")
        c.setFillColor(ink)
        draw_fit_text(x + 5, y + 3, law_notice, width - 10, size=5.4, min_size=4.2)

    checklist_labels = getattr(os_obj, "checklist_snapshot", None) or []
    checklist_answers = getattr(os_obj, "checklist_answers", None) or {}

    def draw_yes_no_item(x, y, label):
        c.setFillColor(ink)
        draw_fit_text(x, y - 5, label, 86, size=6.1, min_size=4.8)
        answer = checklist_answers.get(label)
        for idx, option in enumerate((("Sim", True), ("Não", False))):
            box_x = x + 93 + idx * 31
            c.setFillColor(paper)
            c.setStrokeColor(hairline)
            c.setLineWidth(0.45)
            c.rect(box_x, y - 6, 5, 5, stroke=1, fill=0)
            if answer is option[1]:
                c.setStrokeColor(accent)
                c.setLineWidth(0.8)
                c.line(box_x + 1, y - 3, box_x + 2.2, y - 5)
                c.line(box_x + 2.2, y - 5, box_x + 4.5, y - 1)
                c.setLineWidth(0.45)
            c.setFillColor(ink)
            c.setFont("Helvetica", 5.8)
            c.drawString(box_x + 8, y - 5, option[0])

    def draw_signature_lines(x, y, width):
        line_w = (width - 30) / 2
        c.setStrokeColor(hairline)
        c.setLineWidth(0.5)
        c.line(x + 10, y, x + 10 + line_w, y)
        c.line(x + 20 + line_w, y, x + 20 + line_w * 2, y)
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", 5.3)
        c.drawCentredString(x + 10 + line_w / 2, y - 8, "ASSINATURA DO CLIENTE")
        c.drawCentredString(x + 20 + line_w + line_w / 2, y - 8, "ASSINATURA DO TÉCNICO")

    def draw_common_copy(x, y, width, height, via_label):
        c.setFillColor(paper)
        c.setStrokeColor(border)
        c.setLineWidth(0.65)
        c.roundRect(x, y, width, height, 5, stroke=1, fill=1)
        top = y + height

        c.setFillColor(panel)
        c.setStrokeColor(hairline)
        c.roundRect(x + 4, top - 56, width - 8, 48, 4, stroke=1, fill=1)
        draw_logo(x + 10, top - 47, 45, 30)
        nome, subtitulo, _location = company_lines()
        c.setFillColor(ink)
        c.setFont("Helvetica-Bold", 8.5)
        draw_wrapped(x + 62, top - 17, nome.upper(), 112, font="Helvetica-Bold", size=8.5, leading=8.5, max_lines=2)
        c.setFillColor(muted)
        draw_fit_text(x + 62, top - 28, subtitulo, 150, size=5.8, min_size=4.6)

        row1, row2 = header_channels()
        for row_idx, row_items in enumerate((row1, row2)):
            if not row_items:
                continue
            cursor_x = x + 62
            max_channel_x = x + width - 86
            slot_w = max(24, (max_channel_x - cursor_x - (len(row_items) - 1) * 5) / len(row_items))
            icon_y = top - 40.5 - row_idx * 10
            text_y = top - 39.8 - row_idx * 10
            for kind, label_val in row_items:
                draw_channel_icon(kind, cursor_x, icon_y)
                c.setFillColor(muted)
                text_val, text_size = fit_text(label_val, slot_w - 7.5, size=5.0, min_size=3.9)
                c.setFont("Helvetica", text_size)
                c.drawString(cursor_x + 7.2, text_y, text_val)
                cursor_x += min(slot_w, stringWidth(text_val, "Helvetica", text_size) + 12)

        badge_cx = x + width - 44
        c.setFillColor(muted)
        c.setFont("Helvetica-Bold", 4.6)
        c.drawCentredString(badge_cx, top - 18, "NÚMERO DA ORDEM DE SERVIÇO")
        c.setFillColor(accent_dark)
        c.setFont("Helvetica-Bold", 12.5)
        c.drawCentredString(badge_cx, top - 33, f"OS Nº {codigo_os}")
        c.setFillColor(accent)
        c.roundRect(badge_cx - 32, top - 49, 64, 9.5, 4.5, stroke=0, fill=1)
        c.setFillColor(paper)
        c.setFont("Helvetica-Bold", 5.6)
        c.drawCentredString(badge_cx, top - 46.3, via_label.upper())
        chip_y = top - 76
        summary_chip(x + 8, chip_y, 58, "Entrada", date_fmt(getattr(os_obj, "data_entrada", None)))
        law_box(x + 70, chip_y, width - 78)
        c.setStrokeColor(border)
        c.setLineWidth(0.55)
        c.line(x, top - 83, x + width, top - 83)

        section_title(x + 8, top - 97, width - 16, "Identificação do cliente")
        draw_label_line(x + 9, top - 113, width - 18, "Nome / Razão Social", getattr(cliente, "nome", None))
        draw_label_line(x + 9, top - 139, (width - 26) * 0.62, "Telefone / WhatsApp", phone_fmt(getattr(cliente, "telefone", "")))
        draw_label_line(x + 17 + (width - 26) * 0.62, top - 139, (width - 26) * 0.38, "CPF / CNPJ", doc_fmt())
        draw_label_line(x + 9, top - 165, width - 18, "E-mail", getattr(cliente, "email", ""))
        c.setStrokeColor(hairline)
        c.line(x + 4, top - 180, x + width - 4, top - 180)

        section_title(x + 8, top - 194, width - 16, "Identificação do dispositivo")
        half = (width - 24) / 2
        draw_label_line(x + 9, top - 210, half, "Tipo do dispositivo", getattr(os_obj, "tipo_aparelho", ""))
        draw_label_line(x + 17 + half, top - 210, half, "Marca", getattr(os_obj, "marca", ""))
        draw_label_line(x + 9, top - 236, half, "Modelo", getattr(os_obj, "modelo", ""))
        draw_label_line(x + 17 + half, top - 236, half, "Número de série / IMEI", getattr(os_obj, "numero_serie", ""))
        draw_label_line(x + 9, top - 262, width - 18, "Acessórios entregues com o dispositivo", "")
        draw_label_line(x + 9, top - 288, width - 18, "Observação rápida sobre o estado de entrada", getattr(os_obj, "observacoes", ""))
        c.setStrokeColor(hairline)
        c.line(x + 4, top - 303, x + width - 4, top - 303)
        return top

    margin = 9 * mm
    gap = 3 * mm
    copy_w = (page_w - 2 * margin - gap) / 2
    copy_h = page_h - 2 * margin
    left_x = margin
    right_x = margin + copy_w + gap
    bottom = margin

    c.setStrokeColor(hairline)
    c.setDash(2, 3)
    c.line(left_x + copy_w + gap / 2, bottom + 3, left_x + copy_w + gap / 2, bottom + copy_h - 3)
    c.setDash()

    payload = os_obj.to_dict() if callable(getattr(os_obj, "to_dict", None)) else {}
    pecas_os = payload.get("pecas") or getattr(os_obj, "pecas_lista", None) or []
    servicos_os = payload.get("servicos_executados") or getattr(os_obj, "servicos_executados", None) or []
    valor_servico = float(getattr(os_obj, "valor_servico", 0) or 0)
    valor_pecas = float(getattr(os_obj, "valor_pecas", 0) or 0)
    desconto_os = float(getattr(os_obj, "desconto", 0) or 0)
    valor_total = float(
        getattr(os_obj, "valor_total", max(0.0, valor_servico + valor_pecas - desconto_os)) or 0
    )

    service_lines = [
        f"• {clean(srv.get('descricao'))} ({srv.get('quantidade', 1)}x {brl(srv.get('valor_unitario'))} = {brl(srv.get('valor_total'))})"
        for srv in servicos_os
    ]
    for label_prefix, raw_val in (
        ("Serviço / solução", getattr(os_obj, "solucao", "")),
        ("Diagnóstico", getattr(os_obj, "defeito_encontrado", "")),
        ("Defeito relatado", getattr(os_obj, "defeito_alegado", "")),
    ):
        cleaned = clean(raw_val, "")
        if cleaned:
            service_lines.append(f"{label_prefix}: {cleaned}")
    part_lines = [
        f"• {clean(peca.get('nome'))} ({peca.get('quantidade', 1)}x {brl(peca.get('valor_unitario'))} = {brl(peca.get('subtotal'))})"
        for peca in pecas_os
    ] or ["Nenhuma peça utilizada."]
    work_lines = service_lines + part_lines

    left_top = draw_common_copy(left_x, bottom, copy_w, copy_h, "Cliente")
    c.setFillColor(panel)
    c.setStrokeColor(hairline)
    c.roundRect(left_x + 6, bottom + 8, copy_w - 12, left_top - bottom - 316, 4, stroke=1, fill=1)
    section_title(left_x + 10, left_top - 317, copy_w - 20, "Serviços feitos")
    rendered_services = [
        wrapped
        for entry in (service_lines or ["Nenhum serviço registrado."])
        for wrapped in wrap_text(entry, copy_w - 24, size=6.2, max_lines=2)
    ][:5]
    y = left_top - 333
    for line_text in rendered_services:
        c.setFillColor(ink)
        c.setFont("Helvetica", 6.2)
        c.drawString(left_x + 11, y, line_text)
        y -= 10

    section_title(left_x + 10, left_top - 390, copy_w - 20, "Peças utilizadas")
    rendered_parts = [
        wrapped
        for entry in part_lines
        for wrapped in wrap_text(entry, copy_w - 24, size=6.2, max_lines=1)
    ][:5]
    py = left_top - 406
    for line_text in rendered_parts:
        c.setFillColor(ink)
        c.setFont("Helvetica", 6.2)
        c.drawString(left_x + 11, py, line_text)
        py -= 10

    totals_y = bottom + 40
    col_gap = 3
    inner_w = copy_w - 20
    chip_w = (inner_w - 3 * col_gap) / 4
    for idx, (chip_label, chip_val) in enumerate((
        ("Mão de obra", brl(valor_servico)),
        ("Peças", brl(valor_pecas)),
        ("Desconto", brl(desconto_os)),
        ("Total da OS", brl(valor_total)),
    )):
        summary_chip(left_x + 10 + idx * (chip_w + col_gap), totals_y, chip_w, chip_label, chip_val)

    draw_signature_lines(left_x + 6, bottom + 22, copy_w - 12)

    right_top = draw_common_copy(right_x, bottom, copy_w, copy_h, "Técnico")
    split = right_x + copy_w * 0.48 if checklist_labels else right_x
    c.setStrokeColor(hairline)
    if checklist_labels:
        c.line(split, bottom + 8, split, right_top - 303)
    c.setFillColor(panel)
    c.setStrokeColor(hairline)
    if checklist_labels:
        c.roundRect(right_x + 6, bottom + 8, split - right_x - 12, right_top - bottom - 316, 4, stroke=1, fill=1)
    c.roundRect(split + 6, bottom + 8, right_x + copy_w - split - 12, right_top - bottom - 316, 4, stroke=1, fill=1)
    if checklist_labels:
        section_title(right_x + 10, right_top - 317, split - right_x - 20, "Checklist de entrada")
    col1_x = right_x + 12
    start_y = right_top - 336
    checklist_spacing = min(13, max(9, 165 / max(len(checklist_labels) - 1, 1)))
    for idx, label in enumerate(checklist_labels[:16]):
        draw_yes_no_item(col1_x, start_y - idx * checklist_spacing, label)

    obs_x = split + 8
    obs_w = right_x + copy_w - obs_x - 8
    section_title(obs_x, right_top - 317, obs_w, "Resumo e observações do técnico")
    tech_lines = [
        wrapped
        for entry in work_lines
        for wrapped in wrap_text(entry, obs_w - 4, size=5.8, max_lines=2)
    ][:5]
    ty = right_top - 333
    c.setFillColor(ink)
    for line_text in tech_lines:
        c.setFont("Helvetica", 5.8)
        c.drawString(obs_x + 2, ty, line_text)
        ty -= 9.5
    draw_fit_text(
        obs_x + 2,
        bottom + 16,
        f"Total: {brl(valor_total)} (M.O.: {brl(valor_servico)} | Peças: {brl(valor_pecas)} | Desc.: {brl(desconto_os)})",
        obs_w - 4,
        font="Helvetica-Bold",
        size=5.8,
        min_size=4.4,
    )
    c.setStrokeColor(hairline)
    for idx in range(6):
        yy = right_top - 392 - idx * 21
        c.line(obs_x, yy, obs_x + obs_w, yy)

    c.showPage()
    c.save()
    return buf.getvalue()


def gerar_pdf_garantia(ordem) -> bytes:
    """Emite o termo da garantia registrada na OS entregue."""
    from datetime import timedelta
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer

    from app.models import Configuracao
    from app.services.company_logo import company_logo_path

    cfg = Configuracao.get(ordem.organization_id)
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#17345A")
    styles["Title"].alignment = 0
    styles["BodyText"].leading = 16
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, title=f"Termo de Garantia - OS {ordem.codigo_os}")

    def paragraph(value, style="BodyText"):
        return Paragraph(escape(str(value or "—")).replace("\n", "<br/>"), styles[style])

    logo = company_logo_path(cfg.logo_url)
    content = []
    if logo and logo.is_file():
        image = Image(str(logo), width=96, height=54, kind="proportional")
        image.hAlign = "LEFT"
        content.append(image)
    content.extend([
        paragraph(cfg.nome_empresa or "Zokyo", "Heading2"),
        paragraph(" · ".join(filter(None, [cfg.cnpj, cfg.telefone, cfg.email]))),
        Spacer(1, 16),
        paragraph("Termo de Garantia", "Title"),
        paragraph(f"Ordem de serviço nº {ordem.codigo_os}"),
        Spacer(1, 12),
        paragraph("Cliente e equipamento", "Heading2"),
        paragraph(f"Cliente: {ordem.cliente.nome if ordem.cliente else 'Não informado'}"),
        paragraph(f"Equipamento: {' '.join(filter(None, [ordem.tipo_aparelho, ordem.marca, ordem.modelo])) or 'Não informado'}"),
        paragraph(f"Número de série: {ordem.numero_serie or 'Não informado'}"),
    ])
    prazo = ordem.garantia_dias or 0
    validity_label = "Data final não registrada"
    if ordem.data_saida and prazo > 0:
        try:
            validade = ordem.data_saida + timedelta(days=prazo)
        except OverflowError:
            validity_label = "Data final fora do intervalo do calendário"
        else:
            validity_label = f"Válida até: {validade:%d/%m/%Y}"
    content.extend([
        paragraph("Prazo e atendimento", "Heading2"),
        paragraph(f"Entrega: {ordem.data_saida:%d/%m/%Y}" if ordem.data_saida else "Data de entrega não informada"),
        paragraph(f"Prazo registrado: {prazo} {'dia' if prazo == 1 else 'dias'}"),
        paragraph(validity_label),
        paragraph("Apresente este termo ou informe o número da OS ao solicitar atendimento em garantia."),
    ])
    document.build(content)
    return output.getvalue()


def gerar_pdf_os(os_obj) -> bytes:
    try:
        return _pdf_via_reportlab(os_obj)
    except ImportError:
        raise RuntimeError("ReportLab não está disponível. Instale as dependências do projeto.")
    except Exception as exc:
        logger.error("Erro ao gerar PDF de OS: %s", exc)
        raise RuntimeError(f"Erro ao gerar PDF: {exc}") from exc
