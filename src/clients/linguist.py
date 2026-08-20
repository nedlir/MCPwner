"""Linguist HTTP client for external service communication."""

from typing import Any, Dict

import requests

from clients.base import BaseClient


class LinguistClient(BaseClient):
    """HTTP client for Linguist service."""

    # Mapping from linguist to CodeQL language names
    _LANGUAGE_MAP = {
        "Python": "python",
        "JavaScript": "javascript",
        "TypeScript": "typescript",
        "Java": "java",
        "C++": "cpp",
        "C": "cpp",
        "C#": "csharp",
        "Go": "go",
        "Ruby": "ruby",
        "Swift": "swift",
        "Kotlin": "kotlin",
        "Rust": "rust",
        "Objective-C": "cpp",
        "Objective-C++": "cpp",
        "JSX": "javascript",
        "TSX": "typescript",
    }

    def __init__(self, service_url: str):
        super().__init__(service_url, "linguist")

    def detect_languages(self, workspace_path: str) -> Dict[str, Any]:
        """
        Detect languages in a workspace using linguist.

        Args:
            workspace_path: Path to the workspace directory

        Returns:
            Dictionary with language breakdown and statistics
        """
        try:
            response = requests.post(
                f"{self.service_url}/detect", json={"path": workspace_path}, timeout=60
            )
            response.raise_for_status()
            result = response.json()

            if result.get("status") != "success":
                raise RuntimeError(result.get("error", "Unknown error"))

            languages_data = result.get("languages", {})

            detected_languages = []
            language_stats = {}

            for lang_name, stats in languages_data.items():
                codeql_lang = self._map_to_codeql_language(lang_name)
                if not codeql_lang:
                    continue
                if codeql_lang not in language_stats:
                    detected_languages.append(codeql_lang)
                    language_stats[codeql_lang] = {
                        "original_name": lang_name,
                        "bytes": 0,
                        "percentage": 0.0,
                    }
                # Several linguist names collapse onto one CodeQL language
                # (C/C++ -> cpp, TSX/TypeScript -> typescript), so accumulate.
                # github-linguist --json emits percentage as a quoted string (e.g. "37.50").
                language_stats[codeql_lang]["bytes"] += int(stats.get("size", 0) or 0)
                language_stats[codeql_lang]["percentage"] += float(stats.get("percentage", 0.0) or 0.0)

            # Callers analyze languages[0], so lead with the dominant language.
            detected_languages.sort(key=lambda lang: language_stats[lang]["bytes"], reverse=True)

            return {
                "languages": detected_languages,
                "statistics": language_stats,
                "raw_output": languages_data,
            }

        except requests.exceptions.Timeout:
            raise RuntimeError("Linguist detection timed out")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Linguist service request failed: {e}")
        except Exception as e:
            raise RuntimeError(f"Language detection failed: {e}")

    def index_code_facts(self, workspace_path: str) -> Dict[str, Any]:
        """Extract structural code facts (functions, classes, methods) via ctags."""
        try:
            response = requests.post(
                f"{self.service_url}/facts", json={"path": workspace_path}, timeout=120
            )
            response.raise_for_status()
            result = response.json()
            if result.get("status") != "success":
                raise RuntimeError(result.get("error", "Unknown error"))
            return result
        except requests.exceptions.Timeout:
            raise RuntimeError("Code facts indexing timed out")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Code facts request failed: {e}")

    def _map_to_codeql_language(self, linguist_name: str) -> str:
        """
        Map linguist language names to CodeQL language names.

        Args:
            linguist_name: Language name from linguist

        Returns:
            CodeQL language name or None if not supported
        """
        return self._LANGUAGE_MAP.get(linguist_name)
