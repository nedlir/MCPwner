import logging
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="LLMFuzzer Service", version="1.0.0")

LLMFUZZER_SRC = Path("/opt/llmfuzzer")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/llmfuzzer, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "llmfuzzer"
        return Path(workspace_path) / "reports" / "dast" / "llmfuzzer"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "llmfuzzer"}


@app.get("/version")
def version():
    # Upstream ships no version flag; report the pinned commit instead.
    try:
        result = subprocess.run(
            ["git", "-C", str(LLMFUZZER_SRC), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        return {"version": result.stdout.strip() or "unknown", "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    cfg = config.get("cfg", "")

    if not cfg:
        return {
            "status": "error",
            "error": "A 'cfg' string (llmfuzzer.cfg defining the target HTTP API) is required",
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/llmfuzzer-reports")
    run_dir = output_dir / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)

    # Isolate each run in its own copy of the source tree so concurrent scans
    # don't clobber the shared llmfuzzer.cfg.
    work = run_dir / "src"
    shutil.copytree(LLMFUZZER_SRC, work, ignore=shutil.ignore_patterns(".git"))
    (work / "llmfuzzer.cfg").write_text(cfg)

    cmd = ["python", "main.py"]
    timeout_seconds = config.get("timeout_seconds", 1800)

    logger.info(f"Running LLMFuzzer (cwd={work})")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
            cwd=str(work),
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"LLMFuzzer timed out after {timeout_seconds}s"}

    (run_dir / "run.log").write_text(result.stdout + "\n" + result.stderr)

    if result.returncode != 0:
        return {
            "status": "error",
            "error": f"LLMFuzzer exited {result.returncode}: {result.stderr[-2000:]}",
            "report_path": str(run_dir / "run.log"),
        }

    return {
        "status": "success",
        "returncode": result.returncode,
        "report_path": str(run_dir / "run.log"),
        "timestamp": timestamp,
    }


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
    candidate = report_dir / timestamp / "run.log"
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")
    return {
        "status": "success",
        "report": candidate.read_text(errors="replace"),
        "report_path": str(candidate),
    }
