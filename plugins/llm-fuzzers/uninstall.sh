#!/bin/bash
set -euo pipefail

MCPWNER_DIR="${1:?Usage: ./uninstall.sh /path/to/MCPwner}"
ADDON_NAME="llm-fuzzers"

echo "[*] Uninstalling '$ADDON_NAME' plugin from $MCPWNER_DIR"

target="$MCPWNER_DIR/addons/$ADDON_NAME"
if [ -L "$target" ]; then
    rm "$target"
    echo "[-] Removed addon link: addons/$ADDON_NAME"
fi

target="$MCPWNER_DIR/plugins/$ADDON_NAME"
if [ -L "$target" ]; then
    rm "$target"
    echo "[-] Removed plugin link: plugins/$ADDON_NAME"
fi

if [ -f "$MCPWNER_DIR/.env" ]; then
    if grep -q '^PLUGINS=.*'"$ADDON_NAME" "$MCPWNER_DIR/.env"; then
        current=$(grep '^PLUGINS=' "$MCPWNER_DIR/.env" | cut -d'=' -f2 | tr -d '"' | tr -d "'")
        new=$(echo "$current" | sed "s/,\?$ADDON_NAME//;s/^,//")
        if [ -z "$new" ]; then
            sed -i '/^PLUGINS=/d' "$MCPWNER_DIR/.env"
        else
            sed -i "s|^PLUGINS=.*|PLUGINS=$new|" "$MCPWNER_DIR/.env"
        fi
        echo "[-] Removed $ADDON_NAME from PLUGINS"
    fi
fi

echo "[+] Uninstall complete"
