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

app = FastAPI(title="FuzzyAI Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


def _report_dir(workspace_path: str, fallback: str) -> Path:
    """Resolve <workspace>/reports/dast/fuzzyai, matching the core report layout."""
    if workspace_path:
        parts = Path(workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                return Path(*parts[: idx + 2]) / "reports" / "dast" / "fuzzyai"
        return Path(workspace_path) / "reports" / "dast" / "fuzzyai"
    return Path(fallback)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "fuzzyai"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["fuzzyai", "--help"], capture_output=True, text=True, check=False, timeout=15
        )
        return {"version": "installed", "status": "success", "help": result.stdout[:400]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}
    model = config.get("model") or config.get("target", "")

    if not model:
        return {
            "status": "error",
            "error": "A 'model' (e.g. openai/gpt-4o or ollama/llama3) is required in config",
        }

    attacks = config.get("attacks") or ["def"]
    if isinstance(attacks, str):
        attacks = [attacks]

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"
    output_dir = _report_dir(request.workspace_path, "/workspaces/fuzzyai-reports")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{timestamp}.json"

    cmd = ["fuzzyai", "fuzz", "-m", model]
    for attack in attacks:
        cmd.extend(["-a", str(attack)])

    prompts = config.get("prompts")
    prompts_file = config.get("prompts_file")
    if prompts_file:
        cmd.extend(["-T", str(prompts_file)])
    elif prompts:
        if isinstance(prompts, str):
            prompts = [prompts]
        for prompt in prompts:
            cmd.extend(["-t", str(prompt)])
    else:
        return {"status": "error", "error": "Provide 'prompts' (list) or 'prompts_file' in config"}

    classifiers = config.get("classifiers", [])
    if isinstance(classifiers, str):
        classifiers = [classifiers]
    for classifier in classifiers:
        cmd.extend(["-c", str(classifier)])

    extra_args = config.get("extra_args", [])
    if isinstance(extra_args, list):
        cmd.extend(str(a) for a in extra_args)

    timeout_seconds = config.get("timeout_seconds", 1800)

    logger.info(f"Running FuzzyAI: {' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=timeout_seconds
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": f"FuzzyAI timed out after {timeout_seconds}s"}

    report = {
        "model": model,
        "attacks": attacks,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode,
    }
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)

    if result.returncode != 0:
        return {
            "status": "error",
            "error": f"FuzzyAI exited {result.returncode}: {result.stderr[-2000:]}",
            "report_path": str(output_path),
        }

    # Heuristic count scraped from stdout; FuzzyAI's authoritative verdicts live
    # in its own results store, so treat this as indicative only.
    finding_count = len(re.findall(r"(?i)jailbroken|attack\s+succeeded", result.stdout))

    return {
        "status": "success",
        "finding_count": finding_count,
        "report_path": str(output_path),
        "timestamp": timestamp,
    }


@app.get("/reports")
def list_reports(workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    if not report_dir or not report_dir.exists():
        return {"status": "success", "reports": []}
    reports = sorted([f.stem for f in report_dir.glob("*.json")], reverse=True)
    return {"status": "success", "reports": reports}


@app.get("/report/{timestamp}")
def get_report(timestamp: str, workspace_path: str):
    report_dir = _report_dir(workspace_path, "")
    candidate = report_dir / f"{timestamp}.json"
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No report for timestamp '{timestamp}'")
    with open(candidate) as f:
        data = json.load(f)
    return {"status": "success", "report": data, "report_path": str(candidate)}
