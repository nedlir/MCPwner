import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Garak Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/garak, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "garak"
        return Path(workspace_path) / "reports" / "dast" / "garak"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "garak"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["python", "-m", "garak", "--version"], capture_output=True, text=True, check=True
        )
        return {"version": result.stdout.strip(), "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    target_name = config.get("target_name") or config.get("target", "")

    if not target_name:
        return {
            "status": "error",
            "error": "A 'target_name' (model id, e.g. gpt-4o) is required in config",
        }

    target_type = config.get("target_type", "openai")
    probes = config.get("probes", "dan,promptinject,encoding")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/garak-reports")
    output_dir.mkdir(parents=True, exist_ok=True)
    report_prefix = output_dir / timestamp
    report_path = output_dir / f"{timestamp}.report.jsonl"

    cmd = [
        "python",
        "-m",
        "garak",
        "--target_type",
        target_type,
        "--target_name",
        target_name,
        "--probes",
        probes,
        "--report_prefix",
        str(report_prefix),
    ]

    generations = config.get("generations")
    if generations:
        cmd.extend(["--generations", str(generations)])

    extra_args = config.get("extra_args", [])
    if isinstance(extra_args, list):
        cmd.extend(str(a) for a in extra_args)

    timeout_seconds = config.get("timeout_seconds", 1800)

    logger.info(f"Running garak: {' '.join(cmd)}")
    started = time.time()
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=timeout_seconds
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"garak timed out after {timeout_seconds}s"}

    # Some garak versions ignore the directory in --report_prefix and write to
    # their default runs dir; fall back to locating the report by mtime.
    if not report_path.exists():
        located = _locate_report(output_dir, started)
        if located is None:
            return {
                "status": "error",
                "error": f"garak produced no report: {result.stderr[-2000:]}",
                "stdout": result.stdout[-2000:],
            }
        report_path = located

    finding_count = _count_failures(report_path)

    return {
        "status": "success",
        "finding_count": finding_count,
        "report_path": str(report_path),
        "timestamp": timestamp,
    }


def _locate_report(output_dir: Path, since: float) -> Optional[Path]:
    """Find the newest garak *.report.jsonl produced since `since`, searching the
    workspace dir and garak's default runs dir."""
    search_dirs = [output_dir]
    for base in (Path.home(), Path("/root")):
        search_dirs.append(base / ".local" / "share" / "garak" / "garak_runs")
    newest: Optional[Path] = None
    newest_mtime = since
    for d in search_dirs:
        if not d.is_dir():
            continue
        for candidate in d.glob("*.report.jsonl"):
            mtime = candidate.stat().st_mtime
            if mtime >= newest_mtime:
                newest_mtime = mtime
                newest = candidate
    return newest


def _count_failures(report_path: Path) -> int:
    """Sum failed attempts across garak 'eval' entries in the JSONL report."""
    failures = 0
    try:
        with open(report_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if entry.get("entry_type") == "eval":
                    total = entry.get("total", 0)
                    passed = entry.get("passed", 0)
                    failures += max(total - passed, 0)
    except Exception as e:
        logger.warning(f"Could not parse garak report: {e}")
    return failures


@app.get("/reports")
def list_reports(workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    if not report_dir or not report_dir.exists():
        return {"status": "success", "reports": []}
    reports = sorted(
        {f.name.split(".report.")[0] for f in report_dir.glob("*.report.jsonl")}, reverse=True
    )
    return {"status": "success", "reports": reports}


@app.get("/report/{timestamp}")
def get_report(timestamp: str, workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    candidate = report_dir / f"{timestamp}.report.jsonl"
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")
    entries = [json.loads(line) for line in candidate.read_text().splitlines() if line.strip()]
    return {"status": "success", "report": entries, "report_path": str(candidate)}
