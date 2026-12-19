#!/usr/bin/env bash
set -euo pipefail

# CobbleWorld Launcher Linux — Modo Portable
# Todo el estado (Java 21, modpack, caché, ajustes, mundos, logs) se almacena en ./data
PORTABLE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export COBBLEWORLD_PORTABLE=1
export COBBLEWORLD_PORTABLE_DIR="$PORTABLE_ROOT"

if [[ -x "$PORTABLE_ROOT/scripts/start.sh" ]]; then
  exec "$PORTABLE_ROOT/scripts/start.sh" --portable --portable-dir "$PORTABLE_ROOT" "$@"
elif [[ -x "$PORTABLE_ROOT/../scripts/start.sh" ]]; then
  exec "$PORTABLE_ROOT/../scripts/start.sh" --portable --portable-dir "$PORTABLE_ROOT" "$@"
else
  echo "Error: No se encontró scripts/start.sh para lanzar en modo portable." >&2
  exit 1
fi
