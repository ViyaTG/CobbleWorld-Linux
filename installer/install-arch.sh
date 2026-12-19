#!/usr/bin/env bash
set -euo pipefail

# Instalador adaptado a Arch Linux / CachyOS
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

INSTALL_DEPS="no"
FORWARD_ARGS=()
for arg in "$@"; do
  if [[ "$arg" == "--install-deps" ]]; then
    INSTALL_DEPS="yes"
  else
    FORWARD_ARGS+=("$arg")
  fi
done

if [[ "$INSTALL_DEPS" == "yes" ]]; then
  echo "==> Instalando dependencias opcionales recomendadas con pacman..."
  sudo pacman -S --needed python python-gobject gtk3 libsecret xdg-utils
fi

exec "$PROJECT_ROOT/scripts/install.sh" "${FORWARD_ARGS[@]}"
