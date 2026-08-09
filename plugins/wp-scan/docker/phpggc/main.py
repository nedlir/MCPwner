import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="PHPGGC Service", version="1.0.0")


class ScanRequest(BaseModel):
    workspace_path: str = ""
    scan_path: str = "."
    config: Optional[Dict[str, Any]] = None
    report_base: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "healthy", "service": "phpggc"}


@app.get("/version")
def version():
    try:
        result = subprocess.run(
            ["phpggc", "--list"], capture_output=True, text=True, check=False, timeout=10
        )
        chain_count = len(
            [line for line in result.stdout.splitlines() if line.strip() and not line.startswith("NAME")]
        )
        return {"version": f"phpggc ({chain_count} chains)", "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/scan")
def scan(request: ScanRequest):
    config = request.config or {}

    action = config.get("action", "list")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3] + "Z"

    if request.workspace_path:
        parts = Path(request.workspace_path).parts
        if "workspaces" in parts:
            idx = parts.index("workspaces")
            if idx + 1 < len(parts):
                output_dir = Path(*parts[: idx + 2]) / "reports" / "dast" / "phpggc"
            else:
                output_dir = Path(request.workspace_path) / "reports" / "dast" / "phpggc"
        else:
            output_dir = Path(request.workspace_path) / "reports" / "dast" / "phpggc"
    else:
        output_dir = Path("/workspaces/phpggc-reports")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{timestamp}.json"

    if action == "list":
        result = subprocess.run(["phpggc", "--list"], capture_output=True, text=True, check=False)
        chains = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) >= 3 and "/" in parts[0]:
                chains.append(
                    {
                        "name": parts[0],
                        "type": parts[1] if len(parts) > 1 else "",
                        "vector": parts[2] if len(parts) > 2 else "",
                    }
                )
        with open(output_path, "w") as f:
            json.dump({"chains": chains, "count": len(chains)}, f, indent=2)

        return {
            "status": "success",
            "finding_count": len(chains),
            "report_path": str(output_path),
            "timestamp": timestamp,
        }

    if action == "generate":
        chain_name = config.get("chain")
        if not chain_name:
            return {"status": "error", "error": "'chain' is required for generate action"}

        cmd = ["phpggc", chain_name]

        parameters = config.get("parameters", [])
        cmd.extend(parameters)

        if config.get("base64"):
            cmd.append("-b")
        if config.get("url_encode"):
            cmd.append("-u")
        if config.get("soft"):
            cmd.append("-s")
        if config.get("fast_destruct"):
            cmd.append("-f")

        logger.info(f"Generating PHPGGC payload: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)

        payload_data = {
            "chain": chain_name,
            "payload": result.stdout,
            "parameters": parameters,
            "stderr": result.stderr if result.returncode != 0 else "",
        }

        with open(output_path, "w") as f:
            json.dump(payload_data, f, indent=2)

        return {
            "status": "success" if result.returncode == 0 else "error",
            "payload": result.stdout,
            "report_path": str(output_path),
            "timestamp": timestamp,
        }

    return {"status": "error", "error": f"Unknown action: {action}. Use 'list' or 'generate'."}
