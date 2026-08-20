"""Create CodeQL database tool."""

import logging
from typing import Optional

from api.tools.common import handle_tool_error
from deps import get_codeql_service

logger = logging.getLogger(__name__)


@handle_tool_error
def create_codeql_database(workspace_id: str, language: Optional[str] = None) -> dict:
    """
    Create CodeQL database for workspace.

    Args:
        workspace_id: UUID of the workspace
        language: Optional language (auto-detect if not provided)

    Returns:
        Dictionary with database_id, language, and status
    """
    service = get_codeql_service()
    result = service.create_database(workspace_id, language)

    db_status = result.get("status", "ready")
    response = {
        "database_id": result["database_id"],
        "language": result["language"],
        "status": db_status if db_status == "building" else "success",
        "created_at": result["created_at"],
    }
    if db_status == "building":
        response["message"] = (
            "Database creation is running in the background. Queries will auto-wait for finalization."
        )

    # Without this the caller cannot tell that a polyglot repo was only partially covered.
    unanalyzed = result.get("unanalyzed_languages") or []
    if unanalyzed:
        response["unanalyzed_languages"] = unanalyzed
        response["coverage_warning"] = (
            f"This database only covers '{result['language']}'. Also detected: "
            f"{', '.join(unanalyzed)}. Create a database per language to scan them."
        )
    return response
