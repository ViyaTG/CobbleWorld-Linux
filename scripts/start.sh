#!/usr/bin/env bash
set -euo pipefail

# Unified entrypoint for CobbleWorld Launcher Linux (installed, repo, or portable mode).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -d "$SCRIPT_DIR/launcher/cobbleworld_linux" ]]; then
  CORE_DIR="$SCRIPT_DIR/launcher"
elif [[ -d "$SCRIPT_DIR/../launcher/cobbleworld_linux" ]]; then
  CORE_DIR="$(cd "$SCRIPT_DIR/../launcher" && pwd)"
else
  echo "Error: No se encontró el núcleo cobbleworld_linux junto a $SCRIPT_DIR" >&2
  exit 1
fi

export PYTHONPATH="$CORE_DIR${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m cobbleworld_linux "$@"
