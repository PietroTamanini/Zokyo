"""Tratamento de texto exportado para planilhas."""

import re


_FORMULA_PREFIX = re.compile(r"^[\s\ufeff]*[=+\-@＝＋－＠]")


def safe_spreadsheet_text(value):
    text = str(value or "")
    if text.startswith(("\t", "\r", "\n")) or _FORMULA_PREFIX.match(text):
        return "'" + text
    return text
