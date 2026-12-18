from __future__ import annotations

import logging
import re
from typing import Any, Callable, Optional

import duckdb
import pandas as pd

from src.database.scripts.audit_queries import (
    AUDIT_SINTEGRA_QUERY,
    AUDIT_SPED_QUERY,
)
from src.database.scripts.delete_query import DELETE_XML_BY_ACCESS_KEY
from src.database.scripts.insert_queries import (
    INSERT_SINTEGRA,
    INSERT_SPED,
    INSERT_XML,
)
from src.database.scripts.metrics_queries import (
    SINTEGRA_METRICS,
    SPED_METRICS,
    XML_METRICS,
)
from src.database.scripts.tables_queries import (
    CREATE_TEMP_TABLE_SINTEGRA,
    CREATE_TEMP_TABLE_SPED,
    CREATE_TEMP_TABLE_XML,
)
from src.database.session_manager.duckdb_session import DuckDBSession
from src.parsers.encoding.encoding_resolver import EncodingResolver
from src.parsers.sintegra_parser import SintegraParser
from src.parsers.sped_parser import SpedParser
from src.parsers.xml_parser import XmlParser
from src.services.audit.arquives.archive_type import ArchiveType, detect_archive_type

logger = logging.getLogger(__name__)


class AuditPipelineService:
    CANCEL_EVENTS = {"canc"}
    BOM_PREFIXES = (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")

    def __init__(
        self,
        archive_bytes: bytes = b"",
        archive_bytes_2: Optional[bytes] = None,
        fiscal_file_bytes: bytes = b"",
        fiscal_files_bytes_2: Optional[bytes] = None,
        is_sped: bool = True,
        archive_name: str = "lote_1.zip",
        archive_2_name: str = "lote_2.zip",
        zip_files: Optional[bytes] = None,
        zip_files_2: Optional[bytes] = None,
    ):
        self._archive_bytes = zip_files if zip_files is not None else archive_bytes
        self._archive_bytes_2 = zip_files_2 if zip_files_2 is not None else archive_bytes_2
        self._archive_name = archive_name
        self._archive_2_name = archive_2_name
        self._fiscal_file_bytes = fiscal_file_bytes
        self._fiscal_files_bytes_2 = fiscal_files_bytes_2
        self._is_sped = is_sped

        self.ddl_scripts: list[str] = []
        self._xml_batch: list[tuple] = []
        self._event_canc: list[tuple] = []
        self._fiscal_batch: list[tuple] = []

        self._cnpj_issuer: Optional[str] = None
        self._company_name: Optional[str] = None

    def _calculate_metrics(
        self,
        execute_sql: Callable[[str, Optional[tuple]], duckdb.DuckDBPyConnection],
    ) -> dict[str, Any]:
        xml_row = execute_sql(XML_METRICS, None).fetchone()

        if self._is_sped:
            sped_row = execute_sql(SPED_METRICS, None).fetchone()
            return {
                "xml_metrics": {
                    "total_count": xml_row[0] if xml_row else 0,
                    "total_value": xml_row[1] if xml_row else 0,
                },
                "fiscal_archive_metrics": {
                    "total_count": sped_row[0] if sped_row else 0,
                    "total_value": sped_row[1] if sped_row else 0,
                },
            }

        sintegra_row = execute_sql(SINTEGRA_METRICS, None).fetchone()
        return {
            "xml_metrics": {
                "total_count": xml_row[0] if xml_row else 0,
                "total_value": xml_row[1] if xml_row else 0,
            },
            "fiscal_archive_metrics": {
                "total_count": 0,
                "total_value": sintegra_row[0] if sintegra_row else 0,
            },
        }

    def _audit_query(
        self,
        execute_sql: Callable[[str, Optional[Any]], duckdb.DuckDBPyConnection],
    ) -> dict[str, Any]:
        metrics = self._calculate_metrics(execute_sql)
        audit_query = AUDIT_SPED_QUERY if self._is_sped else AUDIT_SINTEGRA_QUERY

        df_divergencias: pd.DataFrame = execute_sql(audit_query, None).df()
        df_divergencias = df_divergencias.astype(object).fillna("")

        return {
            "enterprise_name": self._company_name or "EMPRESA_NAO_IDENTIFICADA",
            "metricas": metrics,
            "dataframe": df_divergencias.to_dict(orient="records"),
        }

    def _extract_archive_recursive(self, archive: ArchiveType) -> None:
        try:
            entries = archive.extract_entries()
        except Exception as exc:
            logger.warning("Falha ao extrair pacote '%s': %s", archive.path, exc)
            raise

        xml_count_before = len(self._xml_batch)

        for entry in entries:
            internal_path = entry.internal_path.replace("\\", "/")
            filename_lower = internal_path.lower()

            if filename_lower.endswith((".zip", ".rar")):
                try:
                    nested = detect_archive_type(path=internal_path, data=entry.data)
                    self._extract_archive_recursive(nested)
                except Exception as exc:
                    logger.warning(
                        "Arquivo compactado aninhado ignorado ('%s'): %s",
                        internal_path,
                        exc,
                    )
                continue

            if any(event in filename_lower for event in self.CANCEL_EVENTS):
                numeros = re.findall(r"\d{44}", internal_path)
                if numeros:
                    self._event_canc.append((numeros[0],))
                continue

            if filename_lower.endswith(".xml"):
                XmlParser.parse_xml(entry.data, self._xml_batch, self._cnpj_issuer)
            else:
                logger.debug("Arquivo não-XML ignorado no pacote: %s", internal_path)

        logger.info(
            "Pacote '%s': %d entradas, +%d XMLs válidos no lote.",
            archive.path,
            len(entries),
            len(self._xml_batch) - xml_count_before,
        )

    def _parse_xml_archive(self, archive_bytes: bytes, archive_name: str) -> None:
        if not archive_bytes:
            return

        archive = detect_archive_type(path=archive_name, data=archive_bytes)
        self._extract_archive_recursive(archive)

    def _parse_xml_zip(self, archive_bytes: bytes) -> None:
        """Backward-compatible entry point for ZIP-only XML parsing."""
        self._parse_xml_archive(archive_bytes, self._archive_name)

    def _parse_xml(self) -> None:
        self._parse_xml_archive(self._archive_bytes, self._archive_name)

        if self._archive_bytes_2:
            self._parse_xml_archive(self._archive_bytes_2, self._archive_2_name)

        self.ddl_scripts.append(CREATE_TEMP_TABLE_XML)

    def _decode_fiscal_bytes(
        self,
        fiscal_bytes: bytes | str,
        *,
        prefer_latin1: bool = True,
    ) -> str:
        if isinstance(fiscal_bytes, str):
            return fiscal_bytes
        if not fiscal_bytes:
            return ""

        if prefer_latin1 and not fiscal_bytes.startswith(self.BOM_PREFIXES):
            try:
                return fiscal_bytes.decode("latin-1")
            except UnicodeDecodeError:
                return fiscal_bytes.decode("cp1252", errors="replace")

        return EncodingResolver.decode_bytes(fiscal_bytes, fallback_encoding="latin-1")

    def _parse_sped(self) -> None:
        sped_text = self._decode_fiscal_bytes(self._fiscal_file_bytes, prefer_latin1=True)
        SpedParser.parse_sped_content(sped_text, self._fiscal_batch)
        self._cnpj_issuer = SpedParser.get_cnpj()
        self._company_name = SpedParser.get_company_name()

        if self._fiscal_files_bytes_2:
            sped_text_2 = self._decode_fiscal_bytes(self._fiscal_files_bytes_2, prefer_latin1=True)
            SpedParser.parse_sped_content(sped_text_2, self._fiscal_batch)

        logger.info(
            "SPED carregado: cnpj=%s empresa=%s registros=%d",
            self._cnpj_issuer,
            self._company_name,
            len(self._fiscal_batch),
        )
        self.ddl_scripts.append(CREATE_TEMP_TABLE_SPED)

    def _parse_sintegra(self) -> None:
        sintegra_text = self._decode_fiscal_bytes(self._fiscal_file_bytes, prefer_latin1=True)
        SintegraParser.parse_sintegra(sintegra_text, self._fiscal_batch)
        self._cnpj_issuer = SintegraParser.get_cnpj()
        self._company_name = SintegraParser.get_company_name()

        logger.info(
            "Sintegra carregado: cnpj=%s empresa=%s registros=%d",
            self._cnpj_issuer,
            self._company_name,
            len(self._fiscal_batch),
        )
        self.ddl_scripts.append(CREATE_TEMP_TABLE_SINTEGRA)

    def run_audit(self) -> dict[str, Any]:
        if self._is_sped:
            self._parse_sped()
        else:
            self._parse_sintegra()

        self._parse_xml()

        logger.info(
            "Resumo pré-DuckDB: xml_batch=%d fiscal_batch=%d cancelamentos=%d",
            len(self._xml_batch),
            len(self._fiscal_batch),
            len(self._event_canc),
        )

        with DuckDBSession(self.ddl_scripts) as db:
            if len(self._xml_batch):
                db.executemany_sql(INSERT_XML, self._xml_batch)

            if len(self._fiscal_batch):
                insert_fiscal_archive = INSERT_SPED if self._is_sped else INSERT_SINTEGRA
                db.executemany_sql(insert_fiscal_archive, self._fiscal_batch)

            if len(self._event_canc):
                db.executemany_sql(DELETE_XML_BY_ACCESS_KEY, self._event_canc)

            result = self._audit_query(db.execute_sql)

        self._xml_batch.clear()
        self._fiscal_batch.clear()
        self._event_canc.clear()

        return result