from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Optional

from .encoding_type import EncodingType
from .utf16_encoding import Utf16Encoding
from .utf8_encoding import Utf8Encoding


class EncodingResolver:
    @staticmethod
    def resolve_encoding(raw_bytes: bytes) -> EncodingType:
        utf16 = Utf16Encoding()
        utf8 = Utf8Encoding()

        if utf16.can_decode(raw_bytes):
            return utf16
        if utf8.can_decode(raw_bytes):
            return utf8
        return utf8

    @staticmethod
    def decode_bytes(raw_bytes: bytes, fallback_encoding: str = "latin-1") -> str:
        if not raw_bytes:
            return ""

        strategy = EncodingResolver.resolve_encoding(raw_bytes)
        try:
            return strategy.decode(raw_bytes)
        except UnicodeDecodeError:
            other: EncodingType = (
                Utf16Encoding() if isinstance(strategy, Utf8Encoding) else Utf8Encoding()
            )
            try:
                return other.decode(raw_bytes)
            except UnicodeDecodeError:
                return raw_bytes.decode(fallback_encoding, errors="replace")

    @staticmethod
    def decode_xml_bytes(raw_bytes: bytes) -> str:
        return EncodingResolver.decode_bytes(raw_bytes, fallback_encoding="latin-1")

    @staticmethod
    def parse_xml_root(raw_bytes: bytes) -> Optional[ET.Element]:
        text = EncodingResolver.decode_xml_bytes(raw_bytes).strip()
        if not text:
            return None
        text = re.sub(r'^<\?xml\b[^?]*\?>\s*', "", text, count=1, flags=re.IGNORECASE)
        return ET.fromstring(text)