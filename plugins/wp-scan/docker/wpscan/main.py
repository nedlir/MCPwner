import json
import logging
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="WPScan Service", version="1.0.0")

WPSCAN_API_TOKEN = os.environ.get("WPSCAN_API_TOKEN", "")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "healthy", "service": "wpscan"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(["wpscan", "--version"], capture_output=True, text=True, check=True)
        return {"version": result.stdout.strip(), "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    target = config.get("target", "")

    if not target:
        return {
            "status": "error",
            "error": "A 'target' URL is required in config (e.g. http://wp-range)",
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"

    if request.workspace_path:
        parts = Path(request.workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                output_dir = Path(*parts[: idx + 2]) / "reports" / "reconnaissance" / "wpscan"
            else:
                output_dir = Path(request.workspace_path) / "reports" / "reconnaissance" / "wpscan"
        else:
            output_dir = Path(request.workspace_path) / "reports" / "reconnaissance" / "wpscan"
    else:
        output_dir = Path("/workspaces/wpscan-reports")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{timestamp}.json"

    cmd = [
        "wpscan",
        "--url",
        target,
        "--format",
        "json",
        "--output",
        str(output_path),
        "--no-update",
    ]

    if WPSCAN_API_TOKEN:
        cmd.extend(["--api-token", WPSCAN_API_TOKEN])

    enumerate_opts = config.get("enumerate", "ap,at,u1-20")
    cmd.extend(["--enumerate", enumerate_opts])

    if config.get("force"):
        cmd.append("--force")

    if config.get("stealthy"):
        cmd.append("--stealthy")

    detection_mode = config.get("detection_mode", "mixed")
    cmd.extend(["--detection-mode", detection_mode])

    timeout_seconds = config.get("timeout_seconds", 300)

    logger.info(f"Running WPScan: {' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=timeout_seconds
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"WPScan timed out after {timeout_seconds}s"}

    if not output_path.exists():
        return {
            "status": "error",
            "error": f"WPScan failed to produce output: {result.stderr}",
            "stdout": result.stdout,
        }

    finding_count = 0
    try:
        with open(output_path) as f:
            data = json.load(f)
        for section in ("plugins", "themes", "main_theme"):
            section_data = data.get(section, {})
            if isinstance(section_data, dict):
                for item in section_data.values():
                    if isinstance(item, dict):
                        finding_count += len(item.get("vulnerabilities", []))
        finding_count += len(data.get("interesting_findings", []))
    except Exception as e:
        logger.warning(f"Could not parse WPScan output: {e}")

    return {
        "status": "success",
        "finding_count": finding_count,
        "report_path": str(output_path),
        "timestamp": timestamp,
    }


@app.get("/reports")
def list_reports(workspace_path: str):
    parts = Path(workspace_path).parts
    if "workspaces" in parts:
        idx = parts.index("workspaces")
        if idx + 1 < len(parts):
            report_dir = Path(*parts[: idx + 2]) / "reports" / "reconnaissance" / "wpscan"
        else:
            return {"status": "success", "reports": []}
    else:
        return {"status": "success", "reports": []}

    if not report_dir.exists():
        return {"status": "success", "reports": []}

    reports = sorted([f.stem for f in report_dir.iterdir() if f.is_file()], reverse=True)
    return {"status": "success", "reports": reports}


@app.get("/report/{timestamp}")
def get_report(timestamp: str, workspace_path: str):
    parts = Path(workspace_path).parts
    if "workspaces" in parts:
        idx = parts.index("workspaces")
        if idx + 1 < len(parts):
            report_dir = Path(*parts[: idx + 2]) / "reports" / "reconnaissance" / "wpscan"
        else:
            raise HTTPException(status_code=404, detail="Invalid workspace path")
    else:
        raise HTTPException(status_code=404, detail="Invalid workspace path")

    candidate = report_dir / f"{timestamp}.json"
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")

    with open(candidate) as f:
        data = json.load(f)
    return {"status": "success", "report": data, "report_path": str(candidate)}
