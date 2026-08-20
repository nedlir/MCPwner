import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="DeepTeam Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/deepteam, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "deepteam"
        return Path(workspace_path) / "reports" / "dast" / "deepteam"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "deepteam"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["deepteam", "--help"], capture_output=True, text=True, check=False, timeout=15
        )
        return {"version": "installed", "status": "success", "help": result.stdout[:400]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    config_yaml = config.get("config_yaml", "")

    if not config_yaml:
        return {
            "status": "error",
            "error": "A 'config_yaml' string (DeepTeam red-team config) is required in config",
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/deepteam-reports")
    run_dir = output_dir / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)

    config_path = run_dir / "config.yaml"
    config_path.write_text(config_yaml)

    # deepteam CLI: `run` takes the config file positionally; -o sets the output folder.
    cmd = ["deepteam", "run", str(config_path), "-o", str(run_dir)]

    extra_args = config.get("extra_args", [])
    if isinstance(extra_args, list):
        cmd.extend(str(a) for a in extra_args)

    timeout_seconds = config.get("timeout_seconds", 3600)

    logger.info(f"Running DeepTeam: {' '.join(cmd)} (cwd={run_dir})")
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
        return {"status": "error", "error": f"DeepTeam timed out after {timeout_seconds}s"}

    (run_dir / "run.log").write_text(result.stdout + "\n" + result.stderr)
    artifacts = [str(p.relative_to(run_dir)) for p in run_dir.rglob("*.json")]

    if result.returncode != 0 and not artifacts:
        return {
            "status": "error",
            "error": f"DeepTeam exited {result.returncode} with no output: {result.stderr[-2000:]}",
            "report_path": str(run_dir / "run.log"),
        }

    return {
        "status": "success",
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
    reports = {}
    for p in run_dir.rglob("*.json"):
        try:
            reports[p.name] = json.loads(p.read_text())
        except json.JSONDecodeError:
            reports[p.name] = p.read_text(errors="replace")
    log = (run_dir / "run.log").read_text(errors="replace") if (run_dir / "run.log").exists() else ""
    return {"status": "success", "report": {"log": log, "json": reports}, "report_path": str(run_dir)}
