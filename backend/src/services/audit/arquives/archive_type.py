from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ArchiveEntry:
    internal_path: str
    data: bytes


class ArchiveType(ABC):
    path: str
    data: bytes

    def __init__(self, path: str, data: bytes = b"") -> None:
        self.path = path
        self.data = data

    def read_file(self) -> bytes:
        """Retorna `data` se já veio em memória; caso contrário, lê `path` do disco."""
        if not self.data:
            self.data = Path(self.path).read_bytes()
        return self.data

    @abstractmethod
    def extract_entries(self) -> list[ArchiveEntry]:
        """Extrai os arquivos internos (ignorando diretórios)."""
        ...


def is_supported_archive(filename: str, data: bytes = b"") -> bool:
    lower = (filename or "").lower()
    if lower.endswith((".zip", ".rar")):
        return True
    return data.startswith((
        b"PK\x03\x04",
        b"PK\x05\x06",
        b"PK\x07\x08",
        b"Rar!\x1a\x07\x00",
        b"Rar!\x1a\x07\x01\x00",
    ))


def detect_archive_type(path: str, data: bytes = b"") -> ArchiveType:
    """Resolve `ZipArchive` ou `RarArchive` pela extensão ou magic bytes."""
    lower = (path or "").lower()

    from .rar_archive import RarArchive
    from .zip_archive import ZipArchive

    if lower.endswith(".zip") or data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return ZipArchive(path=path, data=data)

    if lower.endswith(".rar") or data.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        return RarArchive(path=path, data=data)

    raise ValueError(f"Formato de arquivo compactado não suportado: '{path}'.")