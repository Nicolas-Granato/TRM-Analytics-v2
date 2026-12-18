from __future__ import annotations

from abc import ABC, abstractmethod


class EncodingType(ABC):
    """Interface para estratégias de decodificação de arquivos/XMLs."""

    @abstractmethod
    def can_decode(self, raw_bytes: bytes) -> bool:
        """Indica se a estratégia é adequada para o payload informado."""

    @abstractmethod
    def decode(self, raw_bytes: bytes) -> str:
        """Decodifica os bytes para string Unicode."""