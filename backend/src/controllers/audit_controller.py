from __future__ import annotations

from typing import Any, Dict, Optional
from fastapi import UploadFile

from src.services.audit.arquives.archive_type import is_supported_archive
from src.services.audit.audit import AuditPipelineService


class AuditController:
    async def execute_audit_pipeline(
        self,
        archive_file: Optional[UploadFile] = None,
        archive_file_2: Optional[UploadFile] = None,
        fiscal_file: Optional[UploadFile] = None,
        fiscal_file_2: Optional[UploadFile] = None,
        is_sped: bool = True,
        *,
        zip_files: Optional[UploadFile] = None,
        zip_files_2: Optional[UploadFile] = None,
    ) -> Dict[str, Any]:
        fiscal_archive_type = "SPED" if is_sped else "Sintegra"

        primary_archive = archive_file or zip_files
        secondary_archive = archive_file_2 if archive_file_2 is not None else zip_files_2

        if not primary_archive or not primary_archive.filename:
            raise ValueError("O arquivo compactado (.ZIP ou .RAR) contendo os XMLs é obrigatório.")

        if not fiscal_file or not fiscal_file.filename:
            raise ValueError(f"O arquivo fiscal {fiscal_archive_type} é obrigatório.")

        archive_bytes = await primary_archive.read()
        archive_bytes_2 = await secondary_archive.read() if secondary_archive else None
        fiscal_bytes = await fiscal_file.read()
        fiscal_bytes_2 = await fiscal_file_2.read() if fiscal_file_2 else None

        if len(archive_bytes) == 0:
            raise ValueError("O arquivo compactado fornecido está vazio.")

        if not is_supported_archive(primary_archive.filename, archive_bytes):
            raise ValueError("Formato de pacote de XMLs inválido. Envie um arquivo .ZIP ou .RAR.")

        if secondary_archive and archive_bytes_2 is not None:
            if len(archive_bytes_2) == 0:
                raise ValueError("O segundo arquivo compactado fornecido está vazio.")
            if not is_supported_archive(secondary_archive.filename or "", archive_bytes_2):
                raise ValueError("Formato do segundo pacote de XMLs inválido. Envie .ZIP ou .RAR.")

        if len(fiscal_bytes) == 0:
            raise ValueError("O arquivo fiscal fornecido está vazio.")

        pipeline = AuditPipelineService(
            archive_bytes=archive_bytes,
            archive_bytes_2=archive_bytes_2,
            fiscal_file_bytes=fiscal_bytes,
            fiscal_files_bytes_2=fiscal_bytes_2,
            is_sped=is_sped,
            archive_name=primary_archive.filename,
            archive_2_name=(
                secondary_archive.filename
                if secondary_archive and secondary_archive.filename
                else "lote_2.zip"
            ),
        )

        return pipeline.run_audit()