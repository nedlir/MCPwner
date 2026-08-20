import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Promptfoo Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/promptfoo, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "promptfoo"
        return Path(workspace_path) / "reports" / "dast" / "promptfoo"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "promptfoo"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["promptfoo", "--version"], capture_output=True, text=True, check=True, timeout=15
        )
        return {"version": result.stdout.strip(), "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    config_yaml = config.get("config_yaml", "")

    if not config_yaml:
        return {
            "status": "error",
            "error": "A 'config_yaml' string (promptfoo redteam config) is required in config",
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/promptfoo-reports")
    run_dir = output_dir / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)

    config_path = run_dir / "promptfooconfig.yaml"
    config_path.write_text(config_yaml)
    output_path = run_dir / "results.json"

    cmd = [
        "promptfoo",
        "redteam",
        "run",
        "-c",
        str(config_path),
        "-o",
        str(output_path),
        "--no-progress-bar",
    ]

    extra_args = config.get("extra_args", [])
    if isinstance(extra_args, list):
        cmd.extend(str(a) for a in extra_args)

    timeout_seconds = config.get("timeout_seconds", 3600)

    logger.info(f"Running promptfoo: {' '.join(cmd)} (cwd={run_dir})")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
            cwd=str(run_dir),
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"promptfoo timed out after {timeout_seconds}s"}

    if not output_path.exists():
        return {
            "status": "error",
            "error": f"promptfoo produced no results: {result.stderr[-2000:]}",
            "stdout": result.stdout[-2000:],
        }

    finding_count = _count_failures(output_path)

    return {
        "status": "success",
        "finding_count": finding_count,
        "report_path": str(output_path),
        "timestamp": timestamp,
    }


def _count_failures(output_path: Path) -> int:
    """Count failed red-team probes in the promptfoo results JSON."""
    try:
        data = json.loads(output_path.read_text())
    except Exception as e:
        logger.warning(f"Could not parse promptfoo results: {e}")
        return 0
    results = data.get("results", {})
    stats = results.get("stats", {}) if isinstance(results, dict) else {}
    if "failures" in stats:
        return stats["failures"]
    items = results.get("results", []) if isinstance(results, dict) else []
    return sum(1 for r in items if isinstance(r, dict) and not r.get("success", True))


@app.get("/reports")
def list_reports(workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    if not report_dir or not report_dir.exists():
        return {"status": "success", "reports": []}
    reports = sorted([p.name for p in report_dir.iterdir() if p.is_dir()], reverse=True)
    return {"status": "success", "reports": reports}


@app.get("/report/{timestamp}")
def get_report(timestamp: str, workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    candidate = report_dir / timestamp / "results.json"
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")
    with open(candidate) as f:
        data = json.load(f)
    return {"status": "success", "report": data, "report_path": str(candidate)}
