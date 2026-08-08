"""List query packs tool."""

import logging
from typing import Optional

from config.languages import CODEQL_EXTRACTOR_ALIASES
from deps import get_codeql_service
from services.codeql import QUERY_PACK_ALIASES

logger = logging.getLogger(__name__)


def list_query_packs(language: Optional[str] = None) -> dict:
    """
    List available CodeQL query packs by language.

    Query packs contain pre-written security queries for vulnerability detection.
    The returned ``aliases`` are the names accepted by execute_query's query_pack
    argument; they expand to the matching per-language suite automatically.

    Args:
        language: Optional language filter (e.g., "python", "javascript", "java")

    Returns:
        Dictionary with available query packs grouped by language

    Example:
        list_query_packs(language="python")
    """
    response = {"status": "success", "language": language, "aliases": QUERY_PACK_ALIASES}

    try:
        packs = get_codeql_service().list_query_packs().get("packs", {})
    except Exception as e:
        logger.error(f"Error listing query packs: {e}")
        response["note"] = "CodeQL CLI unavailable; showing suite aliases only."
        return response

    if language:
        resolved = CODEQL_EXTRACTOR_ALIASES.get(language, language)
        packs = {name: suites for name, suites in packs.items() if name == f"codeql/{resolved}-queries"}

    response["packs"] = packs
    return response
