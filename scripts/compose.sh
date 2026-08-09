#!/bin/bash
set -euo pipefail

MCPWNER_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$MCPWNER_DIR"

COMPOSE_FILES=("-f" "docker-compose.yaml")

if [ -f .env ]; then
    PLUGINS_VAR=$(grep -E '^PLUGINS=' .env 2>/dev/null | cut -d'=' -f2 | tr -d '"' | tr -d "'" || true)
    if [ -n "$PLUGINS_VAR" ]; then
        IFS=',' read -ra PLUGIN_ARRAY <<< "$PLUGINS_VAR"
        for plugin in "${PLUGIN_ARRAY[@]}"; do
            plugin=$(echo "$plugin" | xargs)
            plugin_compose="plugins/${plugin}/docker-compose.yaml"
            if [ -f "$plugin_compose" ]; then
                COMPOSE_FILES+=("-f" "$plugin_compose")
                echo "[plugin] Loaded: $plugin" >&2
            else
                echo "[plugin] Warning: $plugin_compose not found, skipping" >&2
            fi
        done
    fi
fi

exec docker compose "${COMPOSE_FILES[@]}" "$@"
