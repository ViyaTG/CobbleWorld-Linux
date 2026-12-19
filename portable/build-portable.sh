#!/usr/bin/env bash
set -euo pipefail

# Empaqueta una distribución portable autocontenida a partir del núcleo compartido (sin duplicar código fuente)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_BASE="${1:-$PROJECT_ROOT/dist}"
BUNDLE_NAME="CobbleWorld-Linux-Portable"
BUNDLE_DIR="$OUT_BASE/$BUNDLE_NAME"
ARCHIVE_PATH="$OUT_BASE/${BUNDLE_NAME}.tar.gz"

echo "==> Construyendo paquete portable en: $BUNDLE_DIR"
rm -rf "$BUNDLE_DIR"
mkdir -p "$BUNDLE_DIR/launcher" "$BUNDLE_DIR/scripts" "$BUNDLE_DIR/data"

cp -a "$PROJECT_ROOT/launcher/cobbleworld_linux" "$BUNDLE_DIR/launcher/"
find "$BUNDLE_DIR/launcher/cobbleworld_linux" -type d -name "__pycache__" -exec rm -rf {} +

cp -a "$PROJECT_ROOT/scripts/start.sh" "$BUNDLE_DIR/scripts/start.sh"
cp -a "$PROJECT_ROOT/scripts/update.sh" "$BUNDLE_DIR/scripts/update.sh"
cp -a "$PROJECT_ROOT/portable/cobbleworld-portable.sh" "$BUNDLE_DIR/cobbleworld-portable.sh"
cp -a "$PROJECT_ROOT/installer/cobbleworld.svg" "$BUNDLE_DIR/cobbleworld.svg"
chmod +x "$BUNDLE_DIR/cobbleworld-portable.sh" "$BUNDLE_DIR/scripts/"*.sh

cat > "$BUNDLE_DIR/README-PORTABLE.txt" <<'EOF'
CobbleWorld Launcher para Linux — Versión Portable
==================================================

Uso rápido:
  ./cobbleworld-portable.sh            # Abre la interfaz gráfica GTK 3 (o ayuda en terminal)
  ./cobbleworld-portable.sh info       # Muestra estado y rutas portables
  ./cobbleworld-portable.sh status     # Consulta estado del servidor cobbleworld.net
  ./cobbleworld-portable.sh sync       # Descarga/actualiza modpack, Minecraft 1.21.1, Fabric y assets
  ./cobbleworld-portable.sh repair     # Verifica hashes y repara archivos faltantes/dañados
  ./cobbleworld-portable.sh mods list  # Gestiona mods opcionales
  ./cobbleworld-portable.sh play       # Lanza CobbleWorld nativamente en Linux

Almacenamiento:
  Todos los archivos (Java 21 Linux, modpack, mundos, configuración y caché)
  se guardan dentro de ./data sin modificar tu sistema global.
  Las sesiones Microsoft se guardan de forma segura en el keyring del sistema
  (libsecret / secret-tool), nunca en texto plano.
EOF

mkdir -p "$OUT_BASE"
tar -C "$OUT_BASE" -czf "$ARCHIVE_PATH" "$BUNDLE_NAME"
echo "==> Paquete portable generado:"
echo "    Carpeta: $BUNDLE_DIR"
echo "    Archivo: $ARCHIVE_PATH"
