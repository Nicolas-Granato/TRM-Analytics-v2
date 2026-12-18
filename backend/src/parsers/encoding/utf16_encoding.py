from __future__ import annotations

import codecs
import re

from src.parsers.encoding.encoding_type import EncodingType


class Utf16Encoding(EncodingType):
    """Decodifica arquivos/XMLs em UTF-16 (LE/BE com BOM, declarado ou heurístico)."""

    _DECL_RE = re.compile(
        rb'^\s*(?:\xff\xfe|\xfe\xff)?<\?xml[^>]*encoding=["\']?(utf-16(?:-[bl]e)?|utf16)["\']?',
        re.IGNORECASE,
    )

    def can_decode(self, raw_bytes: bytes) -> bool:
        if not raw_bytes:
            return False
        if raw_bytes.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return True
        if self._DECL_RE.match(raw_bytes[:256]):
            return True
        sample = raw_bytes[:200]
        return b"\x00" in sample

    def decode(self, raw_bytes: bytes) -> str:
        if not raw_bytes:
            return ""
        if raw_bytes.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            return raw_bytes.decode("utf-16")

        match = self._DECL_RE.match(raw_bytes[:256])
        if match:
            declared = match.group(1).decode("ascii", errors="ignore").lower().replace("_", "-")
            if declared == "utf-16-le":
                return raw_bytes.decode("utf-16-le")
            if declared == "utf-16-be":
                return raw_bytes.decode("utf-16-be")
            return raw_bytes.decode("utf-16")

        sample = raw_bytes[:200]
        even_nulls = sum(1 for i in range(0, len(sample), 2) if sample[i] == 0)
        odd_nulls = sum(1 for i in range(1, len(sample), 2) if sample[i] == 0)
        if odd_nulls >= even_nulls:
            return raw_bytes.decode("utf-16-le")
        return raw_bytes.decode("utf-16-be")