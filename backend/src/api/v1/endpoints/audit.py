from __future__ import annotations

from typing import Any, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from src.controllers.audit_controller import AuditController

router = APIRouter()


@router.post(
    "/run",
    status_code=status.HTTP_200_OK,
    response_model=dict[str, Any],
    summary="Executa a auditoria fiscal",
    description="Recebe pacotes .ZIP ou .RAR com XMLs (inclusive UTF-8/UTF-16) e arquivos fiscais (SPED/Sintegra) para processamento em memória.",
)
async def run_audit(
    zip_files: UploadFile = File(
        ...,
        description="Arquivo .ZIP ou .RAR contendo as notas fiscais em formato XML.",
    ),
    zip_files_2: Optional[UploadFile] = File(
        default=None,
        description="Segundo arquivo .ZIP ou .RAR caso necessário.",
    ),
    fiscal_file: UploadFile = File(
        ...,
        description="Arquivo fiscal principal (SPED Fiscal ou Sintegra).",
    ),
    fiscal_file_2: Optional[UploadFile] = File(
        default=None,
        description="Arquivo fiscal SPED Cofins, sendo opcional para o cruzamento.",
    ),
    is_sped: bool = Form(
        default=True,
        description="O front-end passará True para auditoria SPED e False para Sintegra.",
    ),
):
    try:
        controller = AuditController()

        result = await controller.execute_audit_pipeline(
            archive_file=zip_files,
            archive_file_2=zip_files_2,
            fiscal_file=fiscal_file,
            fiscal_file_2=fiscal_file_2,
            is_sped=is_sped,
        )

        return result

    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve),
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno no processamento da auditoria: {str(e)}",
        )