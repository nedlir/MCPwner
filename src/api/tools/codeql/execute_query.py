"""Execute CodeQL query tool."""

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from api.tools.common import handle_tool_error
from deps import get_codeql_service, get_workspace_repository

logger = logging.getLogger(__name__)

# Maximum serialized size of query results returned to the LLM.
MAX_RESULT_BYTES = 10 * 1024 * 1024

# CodeQL often exceeds the 50s MCP timeout, so poll the shared SARIF path. This
# only bounds how long the call blocks - the scan itself keeps running and its
# SARIF is retained, so expiry is reported as "running", not an error.
QUERY_BACKGROUND_WAIT_SECONDS = int(os.environ.get("MCPWNER_CODEQL_POLL_SECONDS", "1800"))
QUERY_POLL_INTERVAL_SECONDS = 3


@handle_tool_error
def execute_query(
    workspace_id: str,
    database_id: str,
    query_pack: str = "security-extended",
    query_type: str = "builtin",
    custom_query: Optional[str] = None,
) -> dict:
    """
    Execute CodeQL query on database.

    Builtin mode runs a curated query pack. Custom mode runs an agent-authored
    .ql query for variant analysis / targeted hypotheses - the query must carry
    ``@kind problem`` (or ``path-problem``) and an ``@id`` so CodeQL can emit
    SARIF. Its imports resolve against the database language's standard library.

    Args:
        workspace_id: UUID of the workspace
        database_id: ID of the CodeQL database
        query_pack: Query pack name (default: "security-extended"); ignored when query_type="custom"
        query_type: Type of query - "builtin" or "custom" (default: "builtin")
        custom_query: Custom CodeQL query source (required if query_type="custom")

    Returns:
        Dictionary with query results and findings. ``sarif_path`` points at the
        retained SARIF, which also carries the dataflow paths (``codeFlows``)
        that the summarized findings omit.
    """
    codeql_service = get_codeql_service()

    if query_type not in ("builtin", "custom"):
        return {
            "status": "error",
            "error": f"query_type must be 'builtin' or 'custom', got '{query_type}'.",
        }

    if query_type == "custom":
        if not custom_query or not custom_query.strip():
            return {
                "status": "error",
                "error": "query_type='custom' requires a non-empty custom_query (a CodeQL .ql query "
                "with @kind problem|path-problem and @id metadata so it can emit SARIF).",
            }
        logger.info(f"Custom CodeQL query provided (length: {len(custom_query)})")
    else:
        custom_query = None

    repo = get_workspace_repository()
    ws = repo.find_by_id(workspace_id)
    ws_path = ws.path if ws else None
    reports_base = ws.get_reports_base_dir() if ws else f"/workspaces/{workspace_id}"

    # Mirror the scan services' reports/{category}/{tool}/{timestamp} layout.
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    sarif_output = str(Path(reports_base) / "reports" / "sast" / "codeql" / f"{timestamp}.sarif")

    start_time = time.time()

    logger.info(f"Executing query pack {query_pack} via CodeQL service")

    exec_result = codeql_service.execute_query(
        workspace_id=workspace_id,
        database_id=database_id,
        query_pack=query_pack,
        output_path=sarif_output,
        custom_query=custom_query,
    )

    if not Path(sarif_output).exists():
        backgrounded = isinstance(exec_result, dict) and exec_result.get("status") == "backgrounded"
        wait_timeout = QUERY_BACKGROUND_WAIT_SECONDS if backgrounded else 30
        logger.info(
            f"SARIF not yet present; polling up to {wait_timeout}s (backgrounded={backgrounded})"
        )
        deadline = time.time() + wait_timeout
        while time.time() < deadline:
            if Path(sarif_output).exists():
                break
            time.sleep(QUERY_POLL_INTERVAL_SECONDS)

    duration = time.time() - start_time

    if not Path(sarif_output).exists():
        return {
            "status": "running",
            "message": (
                f"Query still running after {round(duration)}s and not killed - it continues in "
                "the background and writes its SARIF to sarif_path on completion."
            ),
            "sarif_path": sarif_output,
            "duration_seconds": round(duration, 2),
        }

    sarif_data = None
    for attempt in range(5):
        try:
            with open(sarif_output, "r", encoding="utf-8") as f:
                sarif_data = json.load(f)
            break
        except json.JSONDecodeError:
            if attempt == 4:
                raise
            time.sleep(2)

    findings = parse_sarif(sarif_data, workspace_id, ws_path)

    result_json = json.dumps(findings)
    if len(result_json) > MAX_RESULT_BYTES:
        return {
            "status": "error",
            "error": (
                "Results exceed 10MB size limit. The full SARIF is retained at sarif_path; "
                "narrow the query or read the file directly."
            ),
            "sarif_path": sarif_output,
            "finding_count": len(findings),
            "duration_seconds": round(duration, 2),
        }

    return {
        "status": "success",
        "workspace_id": workspace_id,
        "database_id": database_id,
        "query_type": query_type,
        "query_pack": "custom" if custom_query else query_pack,
        "finding_count": len(findings),
        "findings": findings,
        "sarif_path": sarif_output,
        "duration_seconds": round(duration, 2),
    }


def parse_sarif(
    sarif_data: Dict[str, Any], workspace_id: str, ws_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    findings = []

    for run in sarif_data.get("runs", []):
        rules = {rule["id"]: rule for rule in run.get("tool", {}).get("driver", {}).get("rules", [])}

        for result in run.get("results", []):
            rule_id = result.get("ruleId", "unknown")
            rule = rules.get(rule_id, {})

            locations = result.get("locations", [])
            if not locations:
                continue

            primary_location = locations[0].get("physicalLocation", {})
            artifact_location = primary_location.get("artifactLocation", {})
            region = primary_location.get("region", {})
            # --sarif-add-snippets attaches the code to contextRegion, not region.
            context_region = primary_location.get("contextRegion", {})

            file_path = artifact_location.get("uri", "")
            file_path = sanitize_path(file_path, workspace_id, ws_path)

            start_line = region.get("startLine", 0)
            snippet = region.get("snippet", {}).get("text") or context_region.get("snippet", {}).get(
                "text", ""
            )

            finding = {
                "rule_id": rule_id,
                "rule_name": rule.get("name", rule_id),
                "severity": result.get("level", "warning"),
                "message": result.get("message", {}).get("text", ""),
                "file": file_path,
                "start_line": start_line,
                # CodeQL omits endLine for single-line alerts.
                "end_line": region.get("endLine", start_line),
                "start_column": region.get("startColumn", 0),
                "snippet": snippet,
                "description": rule.get("shortDescription", {}).get("text", ""),
                "help": rule.get("help", {}).get("text", ""),
            }

            findings.append(finding)

    return findings


def sanitize_path(path: str, workspace_id: str, ws_path: Optional[str] = None) -> str:
    if ws_path and path.startswith(ws_path):
        relative = path[len(ws_path) :]
        return relative.lstrip("/")

    prefix = f"/workspaces/{workspace_id}/"
    if path.startswith(prefix):
        return path[len(prefix) :]

    if path.startswith("/workspaces/"):
        parts = path.split("/", 3)
        if len(parts) > 3:
            return parts[3]

    return path
