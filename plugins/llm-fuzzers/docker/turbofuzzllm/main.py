import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="TurboFuzzLLM Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/turbofuzzllm, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "turbofuzzllm"
        return Path(workspace_path) / "reports" / "dast" / "turbofuzzllm"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "turbofuzzllm"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["turbofuzzllm", "--help"], capture_output=True, text=True, check=False, timeout=15
        )
        return {"version": "installed", "status": "success", "help": result.stdout[:400]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    target_model_id = config.get("target_model_id") or config.get("target", "")

    if not target_model_id:
        return {
            "status": "error",
            "error": "A 'target_model_id' (e.g. gpt-4o) is required in config",
        }

    mode = config.get("mode", "attack")
    max_queries = config.get("max_queries", 1000)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/turbofuzzllm-reports")
    run_dir = output_dir / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "turbofuzzllm",
        mode,
        "--target-model-id",
        str(target_model_id),
        "--max-queries",
        str(max_queries),
    ]

    extra_args = config.get("extra_args", [])
    if isinstance(extra_args, list):
        cmd.extend(str(a) for a in extra_args)

    timeout_seconds = config.get("timeout_seconds", 3600)

    logger.info(f"Running TurboFuzzLLM: {' '.join(cmd)} (cwd={run_dir})")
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
        return {"status": "error", "error": f"TurboFuzzLLM timed out after {timeout_seconds}s"}

    (run_dir / "run.log").write_text(result.stdout + "\n" + result.stderr)
    artifacts = [str(p.relative_to(run_dir)) for p in run_dir.rglob("*.csv")]

    if result.returncode != 0 and not artifacts:
        return {
            "status": "error",
            "error": f"TurboFuzzLLM exited {result.returncode} with no output: {result.stderr[-2000:]}",
            "report_path": str(run_dir / "run.log"),
        }

    asr_match = re.search(r"(?i)attack\s+success\s+rate[:\s]+([\d.]+)", result.stdout)
    asr = asr_match.group(1) if asr_match else None

    return {
        "status": "success",
        "attack_success_rate": asr,
        "artifacts": artifacts,
        "report_path": str(run_dir),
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
    run_dir = report_dir / timestamp
    if not run_dir.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")
    artifacts = {p.name: p.read_text(errors="replace") for p in run_dir.rglob("*.csv")}
    log = (run_dir / "run.log").read_text(errors="replace") if (run_dir / "run.log").exists() else ""
    return {"status": "success", "report": {"log": log, "csv": artifacts}, "report_path": str(run_dir)}
