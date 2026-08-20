"""CodeQL service for business logic."""

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from clients.codeql import CodeQLClient
from config.languages import CODEQL_EXTRACTOR_ALIASES, CODEQL_LANGUAGES
from models import CodeQLDatabase
from repositories.workspace import WorkspaceRepository
from services.linguist import LinguistService

logger = logging.getLogger(__name__)

# Suite aliases expanded per-language into codeql/<lang>-queries suite paths.
QUERY_PACK_ALIASES: Dict[str, str] = {
    "security-extended": "Security queries including medium-precision checks",
    "security-and-quality": "Security queries plus code-quality checks",
    "code-scanning": "Default GitHub code scanning suite (high precision)",
}


class CodeQLService:
    """Service for CodeQL operations."""

    def __init__(
        self,
        repository: WorkspaceRepository,
        codeql_client: CodeQLClient,
        linguist_service: LinguistService,
    ):
        self.repository = repository
        self.codeql_client = codeql_client
        self.linguist_service = linguist_service

    def create_database(
        self, workspace_id: str, language: str = None, base_path: str = "/workspaces"
    ) -> Dict[str, Any]:
        """Create CodeQL database for workspace."""
        source_path = self.repository.get_valid_workspace_path(workspace_id)

        unanalyzed_languages: List[str] = []
        if not language:
            try:
                detected_languages = self.linguist_service.detect_languages(workspace_id)
            except Exception as e:
                logger.error(f"Linguist language detection failed for workspace {workspace_id}: {e}")
                raise ValueError(
                    f"Language auto-detection failed because the language detector "
                    f"(Linguist) is unavailable: {e}. "
                    "Please specify the 'language' parameter manually."
                )
            if not detected_languages:
                raise ValueError("No supported languages detected in workspace")
            language = detected_languages[0]
            # One database covers one language; the rest stay unscanned unless the
            # caller is told to create databases for them too.
            unanalyzed_languages = detected_languages[1:]
            if unanalyzed_languages:
                logger.info(f"Detected {detected_languages}; analyzing dominant language '{language}'")

        if language not in CODEQL_LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")

        # Record the host language so the DB id/path and query-suite names stay
        # consistent with what CodeQL actually writes as primaryLanguage.
        aliased = CODEQL_EXTRACTOR_ALIASES.get(language)
        if aliased:
            logger.info(f"Analyzing '{language}' with the '{aliased}' extractor")
            language = aliased

        existing_dbs = self.repository.find_databases(workspace_id)
        if len(existing_dbs) >= 10:
            raise ValueError(f"Database limit exceeded for workspace {workspace_id}")

        db_path = str(Path(base_path) / workspace_id / "databases" / language)

        try:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"Failed to create database parent directory: {e}")

        try:
            result = self.codeql_client.create_database(
                workspace_id=workspace_id,
                language=language,
                source_path=source_path,
                db_path=db_path,
            )

            db_status = "building" if result.get("status") == "backgrounded" else "ready"
            database = CodeQLDatabase(
                database_id=result.get("database_id", f"{workspace_id}-{language}"),
                workspace_id=workspace_id,
                language=language,
                created_at=datetime.now(timezone.utc),
                path=db_path,
                status=db_status,
            )

        except Exception as e:
            logger.error(f"Failed to create CodeQL database: {e}")
            logger.exception("CodeQL database creation error")
            database = CodeQLDatabase(
                database_id=f"{workspace_id}-{language}",
                workspace_id=workspace_id,
                language=language,
                created_at=datetime.now(timezone.utc),
                path=db_path,
                status="failed",
                error=str(e),
            )
            self.repository.save_database(database)
            raise RuntimeError(f"Database creation failed: {e}")

        self.repository.save_database(database)
        payload = database.model_dump()
        payload["unanalyzed_languages"] = unanalyzed_languages
        return payload

    def list_databases(self, workspace_id: str) -> List[Dict[str, Any]]:
        """List databases for workspace."""
        databases = self.repository.find_databases(workspace_id)
        return [db.model_dump() for db in databases]

    def execute_query(
        self,
        workspace_id: str,
        database_id: str,
        query_pack: str,
        output_path: str = None,
        custom_query: str = None,
    ) -> Dict[str, Any]:
        """Execute CodeQL query."""
        database = self.repository.find_database(workspace_id, database_id)
        if not database:
            raise ValueError(f"Database not found: {database_id}")

        if not output_path:
            output_path = f"/tmp/{workspace_id}_{database_id}_results.sarif"

        # A custom query carries its own logic; the pack alias is irrelevant.
        if custom_query:
            return self.codeql_client.execute_query(
                database_path=database.path,
                query_pack=query_pack,
                output_path=output_path,
                custom_query=custom_query,
            )

        resolved_pack = query_pack
        if query_pack in QUERY_PACK_ALIASES:
            # Databases created before language normalization may still be recorded
            # under an alias, which has no matching `<lang>-queries` pack.
            lang = CODEQL_EXTRACTOR_ALIASES.get(database.language, database.language)
            resolved_pack = f"codeql/{lang}-queries:codeql-suites/{lang}-{query_pack}.qls"
            logger.info(f"Resolved query pack alias '{query_pack}' to '{resolved_pack}'")

        return self.codeql_client.execute_query(
            database_path=database.path, query_pack=resolved_pack, output_path=output_path
        )

    def list_query_packs(self) -> Dict[str, Any]:
        """List available query packs."""
        return self.codeql_client.list_query_packs()

    def get_version(self) -> Dict[str, Any]:
        """Get CodeQL version."""
        return self.codeql_client.get_version()
