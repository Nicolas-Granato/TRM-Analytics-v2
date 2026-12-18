from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
import rarfile

from src.services.audit.arquives.archive_type import ArchiveEntry, ArchiveType


def _configure_rar_tool() -> str:
    for tool in ("unrar", "bsdtar"):
        resolved = shutil.which(tool)
        if resolved:
            rarfile.UNRAR_TOOL = resolved
            return resolved
    raise RuntimeError(
        "Ferramenta externa para leitura de .rar não encontrada no ambiente "
        "(instale unrar/bsdtar ou configure rarfile.UNRAR_TOOL)."
    )


class RarArchive(ArchiveType):
    def extract_entries(self) -> list[ArchiveEntry]:
        raw = self.read_file()
        tool = _configure_rar_tool()
        entries: list[ArchiveEntry] = []

        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_root = Path(tmp_dir)
                archive_name = Path(self.path).name or "archive.rar"
                archive_path = tmp_root / archive_name
                archive_path.write_bytes(raw)

                extract_dir = tmp_root / "extracted"
                extract_dir.mkdir(parents=True, exist_ok=True)

                try:
                    with rarfile.RarFile(str(archive_path), "r") as rf:
                        rf.extractall(path=str(extract_dir))
                except rarfile.BadRarFile:
                    if Path(tool).name != "bsdtar":
                        raise
                    subprocess.run(
                        ["bsdtar", "-xf", str(archive_path), "-C", str(extract_dir)],
                        check=True,
                        capture_output=True,
                        text=True,
                    )

                for file_path in extract_dir.rglob("*"):
                    if not file_path.is_file():
                        continue
                    rel_path = file_path.relative_to(extract_dir).as_posix()
                    entries.append(
                        ArchiveEntry(
                            internal_path=rel_path,
                            data=file_path.read_bytes(),
                        )
                    )
        except rarfile.RarCannotExec as exc:
            raise RuntimeError(
                "Ferramenta externa para leitura de .rar não encontrada no ambiente "
                "(instale unrar/bsdtar ou configure rarfile.UNRAR_TOOL)."
            ) from exc
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            raise ValueError(
                f"Falha ao extrair arquivo .rar '{self.path}' com bsdtar: {stderr or exc}"
            ) from exc
        except rarfile.BadRarFile as exc:
            raise ValueError(
                f"Falha ao extrair arquivo .rar '{self.path}': {exc}"
            ) from exc

        return entries