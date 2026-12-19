#!/usr/bin/env bash
set -euo pipefail

# CobbleWorld Launcher Linux Uninstaller
# Steps performed on uninstall:
#   1. Clears stored accounts from OS keyring (--forget-accounts)
#   2. Removes launcher binaries, .desktop entries, and icon
#   3. Optionally asks whether to delete the game data folder (~/.local/share/cobbleworld)

XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
INSTALL_DIR="${INSTALL_DIR:-$XDG_DATA_HOME/cobbleworld-linux}"
GAME_DIR="${COBBLEWORLD_GAME_DIR:-$XDG_DATA_HOME/cobbleworld}"
REMOVE_GAME_DATA="ask"
SILENT="no"

usage() {
  cat <<EOF
Desinstalador de CobbleWorld Launcher para Linux

Uso: $(basename "$0") [opciones]
  --prefix DIR         Directorio de instalación del launcher (por defecto: $INSTALL_DIR)
  --game-dir DIR       Directorio de datos del juego (por defecto: $GAME_DIR)
  --remove-game-data   Eliminar también la carpeta del juego (mundos, capturas, mods)
  --keep-game-data     Conservar la carpeta del juego sin preguntar
  --silent             Modo silencioso (conserva la carpeta del juego salvo --remove-game-data)
  -h, --help           Muestra esta ayuda
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) INSTALL_DIR="$2"; shift 2 ;;
    --game-dir) GAME_DIR="$2"; shift 2 ;;
    --remove-game-data) REMOVE_GAME_DATA="yes"; shift ;;
    --keep-game-data) REMOVE_GAME_DATA="no"; shift ;;
    --silent) SILENT="yes"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; usage; exit 1 ;;
  esac
done

WRAPPER="$BIN_DIR/cobbleworld-linux"
DESKTOP_FILE="$XDG_DATA_HOME/applications/cobbleworld-linux.desktop"
ICON_FILE="$XDG_DATA_HOME/icons/hicolor/scalable/apps/cobbleworld-linux.svg"
DESKTOP_SHORTCUT=""

if [[ -f "$INSTALL_DIR/install-manifest.json" ]]; then
  eval "$(python3 - "$INSTALL_DIR/install-manifest.json" <<'PY'
import json, shlex, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
for k, var in [("wrapper", "WRAPPER"), ("desktop_file", "DESKTOP_FILE"), ("desktop_shortcut", "DESKTOP_SHORTCUT"), ("icon_file", "ICON_FILE")]:
    if d.get(k):
        print(f"{var}={shlex.quote(str(d[k]))}")
PY
)"
fi

echo "==> Limpiando credenciales guardadas en el keyring (--forget-accounts)..."
if [[ -x "$WRAPPER" ]]; then
  "$WRAPPER" --forget-accounts || true
elif [[ -x "$INSTALL_DIR/scripts/start.sh" ]]; then
  "$INSTALL_DIR/scripts/start.sh" --forget-accounts || true
fi

echo "==> Eliminando archivos del launcher..."
rm -f "$WRAPPER" "$DESKTOP_FILE" "$ICON_FILE"
if [[ -n "$DESKTOP_SHORTCUT" && -f "$DESKTOP_SHORTCUT" ]]; then
  rm -f "$DESKTOP_SHORTCUT"
fi
if [[ -d "$INSTALL_DIR" ]]; then
  rm -rf "$INSTALL_DIR"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$XDG_DATA_HOME/applications" >/dev/null 2>&1 || true
fi

if [[ -d "$GAME_DIR" ]]; then
  if [[ "$REMOVE_GAME_DATA" == "ask" ]]; then
    if [[ "$SILENT" == "yes" || ! -t 0 ]]; then
      REMOVE_GAME_DATA="no"
    else
      echo ""
      echo "¿Borrar también la carpeta del juego ($GAME_DIR)?"
      echo "Ahí están tus mundos de un jugador, capturas, ajustes y mods extra."
      echo "Si eliges No, se queda en tu PC y la próxima instalación la usa de nuevo."
      read -r -p "Eliminar carpeta del juego? [s/N]: " ans
      if [[ "$ans" =~ ^[sSyY]$ ]]; then
        REMOVE_GAME_DATA="yes"
      else
        REMOVE_GAME_DATA="no"
      fi
    fi
  fi

  if [[ "$REMOVE_GAME_DATA" == "yes" ]]; then
    echo "==> Eliminando carpeta del juego: $GAME_DIR"
    rm -rf "$GAME_DIR"
  else
    echo "==> Carpeta del juego conservada en: $GAME_DIR"
  fi
fi

echo "Desinstalación completada."
