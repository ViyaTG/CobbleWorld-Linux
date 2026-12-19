#!/usr/bin/env bash
set -euo pipefail

# Instalador adaptado a Debian / Ubuntu y derivados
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
  echo "==> Instalando dependencias opcionales recomendadas con apt..."
  sudo apt-get update
  sudo apt-get install -y python3 python3-gi gir1.2-gtk-3.0 libsecret-tools xdg-utils
fi

exec "$PROJECT_ROOT/scripts/install.sh" "${FORWARD_ARGS[@]}"
