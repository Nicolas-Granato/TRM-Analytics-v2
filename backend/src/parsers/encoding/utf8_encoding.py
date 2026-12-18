from __future__ import annotations

import codecs

from src.parsers.encoding.encoding_type import EncodingType


class Utf8Encoding(EncodingType):
    """Decodifica arquivos/XMLs em UTF-8 (com ou sem BOM)."""

    def can_decode(self, raw_bytes: bytes) -> bool:
        if not raw_bytes:
            return True
        if raw_bytes.startswith(codecs.BOM_UTF8):
            return True
        if raw_bytes.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return False
        return b"\x00" not in raw_bytes[:200]

    def decode(self, raw_bytes: bytes) -> str:
        if not raw_bytes:
            return ""
        if raw_bytes.startswith(codecs.BOM_UTF8):
            return raw_bytes.decode("utf-8-sig")
        return raw_bytes.decode("utf-8")