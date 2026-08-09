import logging
import shutil
import subprocess
from pathlib import Path

from common.base_service import create_scanner_app
from common.models import ScanRequest

logger = logging.getLogger(__name__)


def build_phpstan_cmd(request: ScanRequest, output_path: Path):
    full_scan_path = Path(request.workspace_path) / request.scan_path

    composer_json = full_scan_path / "composer.json"
    if composer_json.exists() and not (full_scan_path / "vendor").exists():
        logger.info("Installing composer dependencies...")
        try:
            subprocess.run(
                [
                    "composer",
                    "install",
                    "--no-dev",
                    "--no-scripts",
                    "--no-interaction",
                    "--ignore-platform-reqs",
                    "--prefer-dist",
                    "--no-progress",
                ],
                cwd=str(full_scan_path),
                capture_output=True,
                text=True,
                check=True,
            )
        except subprocess.CalledProcessError as e:
            logger.error(f"Composer install failed: {e.stderr}")

    if (
        not (full_scan_path / "phpstan.neon").exists()
        and not (full_scan_path / "phpstan.neon.dist").exists()
    ):
        service_config = Path("/service/phpstan.neon")
        if service_config.exists():
            try:
                shutil.copy(service_config, full_scan_path / "phpstan.neon")
                logger.info("Copied default phpstan.neon to workspace")
            except Exception as e:
                logger.error(f"Failed to copy default config: {e}")

    cmd = [
        "phpstan",
        "analyse",
        "--error-format=json",
        "--no-progress",
        "--no-interaction",
        f"--configuration={full_scan_path / 'phpstan.neon'}",
        str(full_scan_path),
    ]

    return cmd


def phpstan_scan_cmd_builder(request: ScanRequest, output_path: Path):
    cmd = build_phpstan_cmd(request, output_path)
    full_scan_path = Path(request.workspace_path) / request.scan_path

    import json
    import subprocess as sp

    result = sp.run(cmd, capture_output=True, text=True, check=False)

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        data = {"totals": {"file_errors": 0, "errors": 0}, "files": {}, "errors": []}

    sarif = {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "PHPStan", "rules": []}},
                "results": [],
            }
        ],
    }

    results = sarif["runs"][0]["results"]
    for filepath, file_data in data.get("files", {}).items():
        for msg in file_data.get("messages", []):
            results.append(
                {
                    "ruleId": msg.get("identifier", "phpstan.error"),
                    "level": "error",
                    "message": {"text": msg.get("message", "")},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": filepath},
                                "region": {"startLine": msg.get("line", 1)},
                            }
                        }
                    ],
                }
            )

    with open(output_path, "w") as f:
        json.dump(sarif, f, indent=2)

    return ["echo", "scan-complete"]


app = create_scanner_app(
    tool_name="phpstan",
    version_cmd=["phpstan", "--version"],
    scan_cmd_builder=phpstan_scan_cmd_builder,
)
