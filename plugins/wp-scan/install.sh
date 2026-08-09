#!/bin/bash
set -euo pipefail

MCPWNER_DIR="${1:?Usage: ./install.sh /path/to/MCPwner}"
ADDON_DIR="$(cd "$(dirname "$0")" && pwd)"
ADDON_NAME="wp-scan"

if [ ! -f "$MCPWNER_DIR/docker-compose.yaml" ]; then
    echo "Error: $MCPWNER_DIR does not look like an MCPwner installation"
    exit 1
fi

echo "[*] Installing '$ADDON_NAME' plugin into $MCPWNER_DIR"

mkdir -p "$MCPWNER_DIR/plugins"
if [ "$(cd "$MCPWNER_DIR/plugins/$ADDON_NAME" 2>/dev/null && pwd)" != "$ADDON_DIR" ]; then
    ln -sfn "$ADDON_DIR" "$MCPWNER_DIR/plugins/$ADDON_NAME"
    echo "[+] Linked plugin: plugins/$ADDON_NAME -> $ADDON_DIR"
else
    echo "[=] Plugin already in place: plugins/$ADDON_NAME"
fi

mkdir -p "$MCPWNER_DIR/addons"
ln -sfn "$ADDON_DIR" "$MCPWNER_DIR/addons/$ADDON_NAME"
echo "[+] Linked addon manifest: addons/$ADDON_NAME -> $ADDON_DIR"

if [ ! -f "$ADDON_DIR/.env" ] && [ -f "$ADDON_DIR/.env.example" ]; then
    cp "$ADDON_DIR/.env.example" "$ADDON_DIR/.env"
    echo "[+] Created .env from .env.example (configure before use)"
fi

if [ -f "$MCPWNER_DIR/.env" ]; then
    if grep -q '^PLUGINS=' "$MCPWNER_DIR/.env"; then
        current=$(grep '^PLUGINS=' "$MCPWNER_DIR/.env" | cut -d'=' -f2 | tr -d '"' | tr -d "'")
        if echo "$current" | grep -qw "$ADDON_NAME"; then
            echo "[=] PLUGINS already includes $ADDON_NAME"
        else
            new="${current:+$current,}$ADDON_NAME"
            sed -i "s|^PLUGINS=.*|PLUGINS=$new|" "$MCPWNER_DIR/.env"
            echo "[+] Added $ADDON_NAME to PLUGINS in .env"
        fi
    else
        echo "PLUGINS=$ADDON_NAME" >> "$MCPWNER_DIR/.env"
        echo "[+] Added PLUGINS=$ADDON_NAME to .env"
    fi

    if grep -q '^COMPOSE_PROFILES=' "$MCPWNER_DIR/.env"; then
        current=$(grep '^COMPOSE_PROFILES=' "$MCPWNER_DIR/.env" | cut -d'=' -f2 | tr -d '"' | tr -d "'")
        if echo "$current" | grep -qw "wp-scan"; then
            echo "[=] COMPOSE_PROFILES already includes wp-scan"
        else
            new="${current:+$current,}wp-scan"
            sed -i "s|^COMPOSE_PROFILES=.*|COMPOSE_PROFILES=$new|" "$MCPWNER_DIR/.env"
            echo "[+] Added wp-scan profile to COMPOSE_PROFILES"
        fi
    fi
fi

echo ""
echo "========================================="
echo "  Installation complete"
echo "========================================="
echo ""
echo "Start with plugin:"
echo "  cd $MCPWNER_DIR"
echo "  ./scripts/compose.sh --profile wp-scan up -d"
echo ""
echo "Or manually:"
echo "  docker compose -f docker-compose.yaml -f plugins/$ADDON_NAME/docker-compose.yaml --profile wp-scan up -d"
echo ""
echo "Provision a target plugin:"
echo "  docker exec -e TARGET_PLUGIN_SLUG=<slug> wp-range provision.sh"
