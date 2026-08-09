"""
Single source of truth for supported languages across all tools.
"""

from typing import Dict, List

CODEQL_LANGUAGES: Dict[str, List[str]] = {
    "cpp": [".cpp", ".cc", ".cxx", ".c", ".h", ".hpp"],
    "csharp": [".cs"],
    "go": [".go"],
    "java": [".java"],
    "javascript": [".js", ".jsx", ".mjs", ".cjs"],
    "kotlin": [".kt", ".kts"],
    "python": [".py"],
    "ruby": [".rb"],
    "swift": [".swift"],
    "typescript": [".ts", ".tsx"],
}

# CodeQL ships no typescript/kotlin extractor or `<lang>-queries` pack; each is
# analyzed by its host language, which is what the database records as
# primaryLanguage. Databases and query suites must therefore use the host name.
CODEQL_EXTRACTOR_ALIASES: Dict[str, str] = {
    "typescript": "javascript",
    "kotlin": "java",
}

SEMGREP_LANGUAGES: List[str] = [
    "c",
    "cpp",
    "csharp",
    "go",
    "java",
    "javascript",
    "kotlin",
    "php",
    "python",
    "ruby",
    "rust",
    "typescript",
    "jsx",
    "scala",
    "swift",
    "terraform",
    "generic",
    "json",
]

BANDIT_LANGUAGES: List[str] = ["python"]

GOSEC_LANGUAGES: List[str] = ["go"]

BRAKEMAN_LANGUAGES: List[str] = ["ruby"]

PMD_LANGUAGES: List[str] = [
    "apex",
    "java",
    "javascript",
    "visualforce",
    "kotlin",
    "swift",
    "modelica",
    "plsql",
    "apache_velocity",
    "jsp",
    "wsdl",
    "maven_pom",
    "html",
    "xml",
    "xsl",
]

PSALM_LANGUAGES: List[str] = ["php"]

PHPSTAN_LANGUAGES: List[str] = ["php"]

NODEJSSCAN_LANGUAGES: List[str] = ["javascript", "typescript"]

JOERN_LANGUAGES: List[str] = [
    "c",
    "cpp",
    "csharp",
    "go",
    "java",
    "javascript",
    "kotlin",
    "php",
    "python",
    "ruby",
    "swift",
]

YASA_LANGUAGES: List[str] = [
    "javascript",
    "typescript",
    "go",
    "golang",
    "java",
    "python",
]

OPENGREP_LANGUAGES: List[str] = [
    "apex",
    "bash",
    "c",
    "cpp",
    "csharp",
    "clojure",
    "dart",
    "dockerfile",
    "elixir",
    "go",
    "html",
    "java",
    "javascript",
    "json",
    "jsonnet",
    "jsx",
    "julia",
    "kotlin",
    "lisp",
    "lua",
    "ocaml",
    "php",
    "python",
    "r",
    "ruby",
    "rust",
    "scala",
    "scheme",
    "solidity",
    "swift",
    "terraform",
    "tsx",
    "typescript",
    "visualbasic",
    "xml",
    "yaml",
    "generic",
]

JAVASCRIPT_LANGUAGES: List[str] = ["javascript", "typescript", "jsx", "tsx"]

# Fuzzing language lists mirror SAST coverage for list_tools filtering.
ATHERIS_LANGUAGES: List[str] = ["python"]
JAZZER_LANGUAGES: List[str] = ["java", "kotlin"]
JAZZERJS_LANGUAGES: List[str] = ["javascript", "typescript"]
PHP_FUZZER_LANGUAGES: List[str] = ["php"]
