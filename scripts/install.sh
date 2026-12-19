#!/usr/bin/env bash
set -euo pipefail

# CobbleWorld Launcher Linux Installer (per-user XDG, Arch/CachyOS & Debian/Ubuntu compatible)
# Installs per-user under XDG directories without requiring root privileges.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
INSTALL_DIR="$XDG_DATA_HOME/cobbleworld-linux"
APP_DIR="$XDG_DATA_HOME/applications"
ICON_DIR="$XDG_DATA_HOME/icons/hicolor/scalable/apps"
DESKTOP_DIR="${XDG_DESKTOP_DIR:-$HOME/Desktop}"

CREATE_DESKTOP_ICON="ask"
AUTO_LAUNCH="no"
NON_INTERACTIVE="no"
CHECK_ONLY="no"

usage() {
  cat <<EOF
Instalador de CobbleWorld Launcher para Linux

Uso: $(basename "$0") [opciones]
  --prefix DIR         Directorio de instalación del launcher (por defecto: $INSTALL_DIR)
  --bin-dir DIR        Directorio del binario ejecutable (por defecto: $BIN_DIR)
  --desktop-icon       Crear acceso directo en el Escritorio sin preguntar
  --no-desktop-icon    No crear acceso directo en el Escritorio
  --launch             Ejecutar el launcher al terminar la instalación
  --yes                Modo no interactivo (acepta valores por defecto)
  --check-deps         Solo comprueba dependencias del sistema y sale
  -h, --help           Muestra esta ayuda
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) INSTALL_DIR="$2"; shift 2 ;;
    --bin-dir) BIN_DIR="$2"; shift 2 ;;
    --desktop-icon) CREATE_DESKTOP_ICON="yes"; shift ;;
    --no-desktop-icon) CREATE_DESKTOP_ICON="no"; shift ;;
    --launch) AUTO_LAUNCH="yes"; shift ;;
    --yes) NON_INTERACTIVE="yes"; shift ;;
    --check-deps) CHECK_ONLY="yes"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; usage; exit 1 ;;
  esac
done

detect_distro() {
  if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release
    echo "${ID:-linux}"
  else
    echo "linux"
  fi
}

check_dependencies() {
  local distro missing_req=0 missing_opt=()
  distro="$(detect_distro)"
  echo "==> Comprobando dependencias en sistema ($distro)..."

  if ! command -v python3 >/dev/null 2>&1; then
    echo "  [FALTA - REQUERIDO] python3 (>= 3.10)"
    missing_req=1
  else
    local py_ok
    py_ok="$(python3 -c 'import sys; print(int(sys.version_info >= (3, 10)))')"
    if [[ "$py_ok" != "1" ]]; then
      echo "  [FALTA - REQUERIDO] python3 >= 3.10 (encontrado: $(python3 --version))"
      missing_req=1
    else
      echo "  [OK] $(python3 --version)"
    fi
  fi

  if python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' >/dev/null 2>&1; then
    echo "  [OK] GTK 3 (PyGObject) disponible para interfaz gráfica"
  else
    echo "  [AVISO - OPCIONAL] GTK 3 (PyGObject) no detectado (la CLI funcionará sin GUI)"
    missing_opt+=("gtk3")
  fi

  if command -v secret-tool >/dev/null 2>&1; then
    echo "  [OK] secret-tool (libsecret) disponible para guardar sesiones de forma segura"
  else
    echo "  [AVISO - OPCIONAL] secret-tool (libsecret) no detectado (necesario para persistir login Microsoft)"
    missing_opt+=("libsecret")
  fi

  if command -v xdg-open >/dev/null 2>&1; then
    echo "  [OK] xdg-open disponible"
  else
    echo "  [AVISO - OPCIONAL] xdg-open (xdg-utils) no detectado"
    missing_opt+=("xdg-utils")
  fi

  if [[ ${#missing_opt[@]} -gt 0 ]]; then
    echo ""
    echo "Sugerencia de paquetes opcionales recomendados:"
    case "$distro" in
      arch|cachyos|endeavouros|manjaro)
        echo "  sudo pacman -S --needed python-gobject gtk3 libsecret xdg-utils"
        ;;
      debian|ubuntu|linuxmint|pop)
        echo "  sudo apt update && sudo apt install -y python3-gi gir1.2-gtk-3.0 libsecret-tools xdg-utils"
        ;;
      fedora)
        echo "  sudo dnf install -y python3-gobject gtk3 libsecret xdg-utils"
        ;;
      *)
        echo "  Instala: python3-gobject/pygobject, gtk3, libsecret (secret-tool), xdg-utils"
        ;;
    esac
  fi

  return "$missing_req"
}

check_dependencies
if [[ "$CHECK_ONLY" == "yes" ]]; then
  exit 0
fi

echo ""
echo "==> Instalando CobbleWorld Launcher Linux en: $INSTALL_DIR"
mkdir -p "$INSTALL_DIR/launcher" "$INSTALL_DIR/scripts" "$BIN_DIR" "$APP_DIR" "$ICON_DIR"

# Copy shared core cleanly (excluding __pycache__)
rm -rf "$INSTALL_DIR/launcher/cobbleworld_linux"
cp -a "$PROJECT_ROOT/launcher/cobbleworld_linux" "$INSTALL_DIR/launcher/"
find "$INSTALL_DIR/launcher/cobbleworld_linux" -type d -name "__pycache__" -exec rm -rf {} +

cp -a "$PROJECT_ROOT/scripts/start.sh" "$INSTALL_DIR/scripts/start.sh"
cp -a "$PROJECT_ROOT/scripts/update.sh" "$INSTALL_DIR/scripts/update.sh"
cp -a "$PROJECT_ROOT/scripts/uninstall.sh" "$INSTALL_DIR/scripts/uninstall.sh"
chmod +x "$INSTALL_DIR/scripts/"*.sh

# Create executable entrypoint in ~/.local/bin
WRAPPER="$BIN_DIR/cobbleworld-linux"
cat > "$WRAPPER" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/scripts/start.sh" "\$@"
EOF
chmod +x "$WRAPPER"

# Install icon and desktop entry
cp -a "$PROJECT_ROOT/installer/cobbleworld.svg" "$ICON_DIR/cobbleworld-linux.svg"
DESKTOP_FILE="$APP_DIR/cobbleworld-linux.desktop"
sed "s|__EXEC_PATH__|$WRAPPER|g" "$PROJECT_ROOT/installer/cobbleworld-linux.desktop" > "$DESKTOP_FILE"
chmod 644 "$DESKTOP_FILE"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi

# Optional desktop shortcut
if [[ "$CREATE_DESKTOP_ICON" == "ask" && "$NON_INTERACTIVE" == "no" && -t 0 ]]; then
  read -r -p "¿Crear un acceso directo en el Escritorio? [s/N]: " ans
  if [[ "$ans" =~ ^[sSyY]$ ]]; then
    CREATE_DESKTOP_ICON="yes"
  else
    CREATE_DESKTOP_ICON="no"
  fi
fi

DESKTOP_SHORTCUT=""
if [[ "$CREATE_DESKTOP_ICON" == "yes" ]]; then
  if [[ -z "${XDG_DESKTOP_DIR:-}" ]] && command -v xdg-user-dir >/dev/null 2>&1; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$DESKTOP_DIR")"
  fi
  if [[ -d "$DESKTOP_DIR" ]]; then
    DESKTOP_SHORTCUT="$DESKTOP_DIR/cobbleworld-linux.desktop"
    cp -a "$DESKTOP_FILE" "$DESKTOP_SHORTCUT"
    chmod +x "$DESKTOP_SHORTCUT"
    echo "  [OK] Acceso directo creado en: $DESKTOP_SHORTCUT"
  else
    echo "  [AVISO] No existe la carpeta de Escritorio ($DESKTOP_DIR); omitiendo acceso directo."
  fi
fi

# Record installation manifest for clean uninstall
cat > "$INSTALL_DIR/install-manifest.json" <<EOF
{
  "install_dir": "$INSTALL_DIR",
  "wrapper": "$WRAPPER",
  "desktop_file": "$DESKTOP_FILE",
  "desktop_shortcut": "$DESKTOP_SHORTCUT",
  "icon_file": "$ICON_DIR/cobbleworld-linux.svg"
}
EOF

echo ""
echo "Instalación completada correctamente."
echo "  Ejecutable:  $WRAPPER"
echo "  Menú apps:   $DESKTOP_FILE"
echo "  Desinstalar: $INSTALL_DIR/scripts/uninstall.sh"
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo ""
  echo "Nota: '$BIN_DIR' no está en tu PATH actual. Puedes añadirlo o ejecutar directamente:"
  echo "  $WRAPPER"
fi

if [[ "$AUTO_LAUNCH" == "yes" ]]; then
  exec "$WRAPPER"
fi
