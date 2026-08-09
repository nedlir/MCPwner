import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="CMSeeK Service", version="1.0.0")

CMSEEK_DIR = Path("/opt/cmseek")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "healthy", "service": "cmseek"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["python3", str(CMSEEK_DIR / "cmseek.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        version_match = re.search(r"Version\s*:\s*(.+)", result.stdout)
        ver = version_match.group(1).strip() if version_match else "unknown"
        return {"version": ver, "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    target = config.get("target", "")

    if not target:
        return {"status": "error", "error": "A 'target' URL is required in config"}

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"

    if request.workspace_path:
        parts = Path(request.workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                output_dir = Path(*parts[: idx + 2]) / "reports" / "reconnaissance" / "cmseek"
            else:
                output_dir = Path(request.workspace_path) / "reports" / "reconnaissance" / "cmseek"
        else:
            output_dir = Path(request.workspace_path) / "reports" / "reconnaissance" / "cmseek"
    else:
        output_dir = Path("/workspaces/cmseek-reports")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{timestamp}.json"

    cmd = [
        "python3",
        str(CMSEEK_DIR / "cmseek.py"),
        "-u",
        target,
        "--batch",
    ]

    follow_redirect = config.get("follow_redirect", True)
    if follow_redirect:
        cmd.append("--follow-redirect")

    user_agent = config.get("user_agent")
    if user_agent:
        cmd.extend(["--user-agent", user_agent])

    timeout_seconds = config.get("timeout_seconds", 120)

    logger.info(f"Running CMSeeK: {' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
            cwd=str(CMSEEK_DIR),
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"CMSeeK timed out after {timeout_seconds}s"}

    scan_result = _collect_cmseek_results(target)

    with open(output_path, "w") as f:
        json.dump(scan_result, f, indent=2)

    cms_detected = scan_result.get("cms_id", "unknown")
    finding_count = len(scan_result.get("vulnerabilities", []))

    return {
        "status": "success",
        "cms_detected": cms_detected,
        "cms_name": scan_result.get("cms_name", ""),
        "cms_version": scan_result.get("cms_version", ""),
        "finding_count": finding_count,
        "report_path": str(output_path),
        "timestamp": timestamp,
    }


def _collect_cmseek_results(target: str) -> dict:
    result_dir = CMSEEK_DIR / "Result"
    if not result_dir.exists():
        return {"raw": "No results directory found", "target": target}

    latest_json = None
    latest_mtime = 0
    for json_file in result_dir.rglob("cms.json"):
        mtime = json_file.stat().st_mtime
        if mtime > latest_mtime:
            latest_mtime = mtime
            latest_json = json_file

    if latest_json:
        try:
            with open(latest_json) as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {"raw": latest_json.read_text(), "target": target}

    return {"raw": "No cms.json found in results", "target": target}
