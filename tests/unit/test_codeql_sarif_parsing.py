"""Unit tests for CodeQL SARIF parsing (parse_sarif).

Container-free: feeds SARIF fixtures straight to the parser, so it runs anywhere
(no /workspaces volume, no Docker). Runnable via pytest or directly:

    python tests/unit/test_codeql_sarif_parsing.py
"""

import sys
from pathlib import Path

# Make `src` importable without installing the package.
SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from api.tools.codeql.execute_query import parse_sarif  # noqa: E402


def _sarif(physical_location: dict) -> dict:
    return {
        "runs": [
            {
                "tool": {"driver": {"rules": [{"id": "js/sql-injection"}]}},
                "results": [
                    {
                        "ruleId": "js/sql-injection",
                        "message": {"text": "boom"},
                        "locations": [{"physicalLocation": physical_location}],
                    }
                ],
            }
        ]
    }


def test_snippet_read_from_context_region():
    """--sarif-add-snippets attaches code to contextRegion, not region."""
    sarif = _sarif(
        {
            "artifactLocation": {"uri": "app/dao.js"},
            "region": {"startLine": 91, "endLine": 93, "startColumn": 26},
            "contextRegion": {"startLine": 89, "endLine": 95, "snippet": {"text": "findOne({...})"}},
        }
    )
    finding = parse_sarif(sarif, "ws-1")[0]
    assert finding["snippet"] == "findOne({...})"


def test_region_snippet_preferred_when_present():
    sarif = _sarif(
        {
            "artifactLocation": {"uri": "app/dao.js"},
            "region": {"startLine": 91, "snippet": {"text": "exact"}},
            "contextRegion": {"snippet": {"text": "wider"}},
        }
    )
    assert parse_sarif(sarif, "ws-1")[0]["snippet"] == "exact"


def test_end_line_defaults_to_start_line():
    """CodeQL omits endLine for single-line alerts; 0 would be nonsense."""
    sarif = _sarif(
        {"artifactLocation": {"uri": "app/dao.js"}, "region": {"startLine": 34, "startColumn": 5}}
    )
    finding = parse_sarif(sarif, "ws-1")[0]
    assert finding["start_line"] == 34
    assert finding["end_line"] == 34


def test_results_without_locations_are_skipped():
    """Summary/telemetry rules (py/summary/lines-of-code) carry no location."""
    sarif = {
        "runs": [
            {
                "tool": {"driver": {"rules": []}},
                "results": [{"ruleId": "py/summary/lines-of-code", "message": {"text": "1"}}],
            }
        ]
    }
    assert parse_sarif(sarif, "ws-1") == []


def test_workspace_prefix_stripped_from_path():
    sarif = _sarif(
        {
            "artifactLocation": {"uri": "/workspaces/ws-1/source/app/dao.js"},
            "region": {"startLine": 1},
        }
    )
    finding = parse_sarif(sarif, "ws-1", ws_path="/workspaces/ws-1/source")
    assert finding[0]["file"] == "app/dao.js"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"\nAll {len(fns)} CodeQL SARIF parsing tests passed.")
