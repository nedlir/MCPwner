#!/bin/bash
set -euo pipefail

WP_URL="${WP_URL:-http://wp-range}"
WP_ADMIN_USER="${WP_ADMIN_USER:-admin}"
WP_ADMIN_PASSWORD="${WP_ADMIN_PASSWORD:-admin}"
WP_ADMIN_EMAIL="${WP_ADMIN_EMAIL:-admin@local.test}"
TARGET_PLUGIN_SLUG="${TARGET_PLUGIN_SLUG:-}"
TARGET_PLUGIN_VERSION="${TARGET_PLUGIN_VERSION:-}"
OUTPUT_DIR="${OUTPUT_DIR:-/workspaces/.wp-range}"

mkdir -p "$OUTPUT_DIR"

wait_for_db() {
    echo "[*] Waiting for database..."
    until wp db check --allow-root --quiet 2>/dev/null; do
        sleep 2
    done
    echo "[+] Database ready"
}

install_core() {
    if wp core is-installed --allow-root 2>/dev/null; then
        echo "[+] WordPress already installed"
        return
    fi
    echo "[*] Installing WordPress core..."
    wp core install --allow-root \
        --url="$WP_URL" \
        --title="MCPwner WP Range" \
        --admin_user="$WP_ADMIN_USER" \
        --admin_password="$WP_ADMIN_PASSWORD" \
        --admin_email="$WP_ADMIN_EMAIL" \
        --skip-email
    echo "[+] WordPress core installed"
}

install_target_plugin() {
    if [ -z "$TARGET_PLUGIN_SLUG" ]; then
        echo "[!] No TARGET_PLUGIN_SLUG set, skipping plugin install"
        return
    fi

    local install_args="--activate --allow-root"
    if [ -n "$TARGET_PLUGIN_VERSION" ]; then
        install_args="$install_args --version=$TARGET_PLUGIN_VERSION"
    fi

    echo "[*] Installing plugin: $TARGET_PLUGIN_SLUG"
    wp plugin install "$TARGET_PLUGIN_SLUG" $install_args || true
    echo "[+] Plugin installed and activated"
}

seed_users() {
    echo "[*] Seeding users for all 5 WordPress roles..."

    declare -A ROLES=(
        [subscriber]="subscriber_user"
        [contributor]="contributor_user"
        [author]="author_user"
        [editor]="editor_user"
        [administrator]="admin_user_2"
    )

    for role in "${!ROLES[@]}"; do
        local username="${ROLES[$role]}"
        if wp user get "$username" --allow-root 2>/dev/null; then
            echo "  [=] $username ($role) already exists"
        else
            wp user create "$username" "${username}@local.test" \
                --role="$role" \
                --user_pass="password123" \
                --allow-root
            echo "  [+] Created $username ($role)"
        fi
    done
}

capture_sessions() {
    echo "[*] Capturing authenticated sessions per role..."

    local sessions_file="$OUTPUT_DIR/sessions.json"

    local users=("$WP_ADMIN_USER" "subscriber_user" "contributor_user" "author_user" "editor_user" "admin_user_2")
    local passwords=("$WP_ADMIN_PASSWORD" "password123" "password123" "password123" "password123" "password123")

    echo '{}' > "$sessions_file"

    for i in "${!users[@]}"; do
        local username="${users[$i]}"
        local pwd="${passwords[$i]}"

        local cookie
        cookie=$(curl -s -c - -d "log=${username}&pwd=${pwd}&wp-submit=Log+In&redirect_to=%2Fwp-admin%2F&testcookie=1" \
            -b "wordpress_test_cookie=WP+Cookie+check" \
            "${WP_URL}/wp-login.php" 2>/dev/null | grep -E 'wordpress_logged_in_' | awk '{print $6"="$7}' || echo "")

        local role
        role=$(wp user get "$username" --field=roles --allow-root 2>/dev/null || echo "unknown")

        local tmp
        tmp=$(jq --arg user "$username" \
               --arg role "$role" \
               --arg cookie "$cookie" \
               '.[$user] = {"role": $role, "cookie": $cookie, "seeded": true}' \
               "$sessions_file")
        echo "$tmp" > "$sessions_file"
    done

    echo "[+] Sessions written to $sessions_file"
}

capture_baseline() {
    echo "[*] Capturing known-good baseline..."

    wp db export "$OUTPUT_DIR/baseline.sql" --allow-root 2>/dev/null || true

    local baseline_file="$OUTPUT_DIR/baseline.json"
    local endpoints=("/" "/wp-login.php" "/wp-json/" "/wp-admin/admin-ajax.php?action=heartbeat" "/wp-cron.php" "/?feed=rss2")

    echo '[]' > "$baseline_file"

    for endpoint in "${endpoints[@]}"; do
        local status body_length
        status=$(curl -s -o /dev/null -w "%{http_code}" "${WP_URL}${endpoint}" 2>/dev/null || echo "000")
        body_length=$(curl -s "${WP_URL}${endpoint}" 2>/dev/null | wc -c || echo "0")

        local tmp
        tmp=$(jq --arg ep "$endpoint" \
               --argjson status "$status" \
               --argjson len "$body_length" \
               '. += [{"endpoint": $ep, "status": $status, "body_length": $len, "stubbed": false}]' \
               "$baseline_file")
        echo "$tmp" > "$baseline_file"
    done

    echo "[+] Baseline written to $baseline_file"
}

enumerate_surface() {
    echo "[*] Enumerating plugin attack surface..."

    local surface_file="$OUTPUT_DIR/surface.json"

    local ajax_actions
    ajax_actions=$(wp eval 'global $wp_filter; foreach(array_keys($wp_filter) as $h) { if(strpos($h,"wp_ajax_")===0||strpos($h,"admin_post_")===0||strpos($h,"admin_action_")===0) echo $h."\n"; }' --allow-root 2>/dev/null || echo "")

    local rest_routes
    rest_routes=$(wp eval 'echo json_encode(array_keys(rest_get_server()->get_routes()));' --allow-root 2>/dev/null || echo "[]")

    local shortcodes
    shortcodes=$(wp eval 'global $shortcode_tags; echo json_encode(array_keys($shortcode_tags));' --allow-root 2>/dev/null || echo "[]")

    local ajax_json
    ajax_json=$(echo "$ajax_actions" | jq -R -s 'split("\n") | map(select(. != ""))' 2>/dev/null || echo "[]")

    jq -n --argjson ajax "$ajax_json" \
          --argjson rest "$rest_routes" \
          --argjson sc "$shortcodes" \
          '{"ajax_actions": $ajax, "rest_routes": $rest, "shortcodes": $sc}' \
          > "$surface_file"

    echo "[+] Surface enumeration written to $surface_file"
}

write_cheat_sheet() {
    echo "[*] Writing cheat sheet..."

    cat > "$OUTPUT_DIR/cheat-sheet.md" <<CHEAT
# WP Range Cheat Sheet

## Seed Credentials
| Username | Password | Role |
|----------|----------|------|
| ${WP_ADMIN_USER} | ${WP_ADMIN_PASSWORD} | administrator |
| subscriber_user | password123 | subscriber |
| contributor_user | password123 | contributor |
| author_user | password123 | author |
| editor_user | password123 | editor |
| admin_user_2 | password123 | administrator |

## Debug Mode
- WP_DEBUG: enabled
- WP_DEBUG_LOG: enabled (/var/www/html/wp-content/debug.log)
- SCRIPT_DEBUG: enabled
- Xdebug: installed (trigger mode)

## Target
- URL: ${WP_URL}
- Plugin: ${TARGET_PLUGIN_SLUG:-none}
- Version: ${TARGET_PLUGIN_VERSION:-latest}

## Stubs
- None (full local instance, no WireMock)

## Dev-only routes
- None added beyond WP defaults
CHEAT

    echo "[+] Cheat sheet written to $OUTPUT_DIR/cheat-sheet.md"
}

main() {
    echo "========================================="
    echo "  MCPwner WP Range Provisioning"
    echo "========================================="

    wait_for_db
    install_core
    install_target_plugin
    seed_users
    capture_sessions
    capture_baseline
    enumerate_surface
    write_cheat_sheet

    echo ""
    echo "========================================="
    echo "  Provisioning complete"
    echo "  Output: $OUTPUT_DIR"
    echo "========================================="
}

main "$@"
