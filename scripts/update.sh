#!/usr/bin/env bash
set -euo pipefail

# Check signed launcher.json and update CobbleWorld modpack.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$SCRIPT_DIR/start.sh" "$@" update
