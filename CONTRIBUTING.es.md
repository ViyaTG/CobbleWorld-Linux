# Cómo contribuir

*Leer en [inglés](CONTRIBUTING.md).*

Se aceptan contribuciones, reportes de errores y mejoras de compatibilidad con otras distribuciones Linux.

## Entorno de desarrollo

Solo necesitas Python `3.10+` y Git. Para cambios en la interfaz gráfica, instala PyGObject y GTK 3 (`python-gobject gtk3` en Arch Linux o `python3-gi gir1.2-gtk-3.0` en Debian/Ubuntu).

Puedes ejecutar el launcher directamente desde el repositorio sin instalarlo:

```bash
./scripts/start.sh info
./scripts/start.sh --portable --portable-dir /tmp/cw-dev info
```

## Organización del código

- `launcher/cobbleworld_linux/`: Módulos del núcleo, CLI (`cli.py`) e interfaz GTK 3 (`gui.py`). Mantén el núcleo sin dependencias externas de Python para que tanto el modo instalado como el portable funcionen directamente.
- `scripts/` e `installer/`: Scripts de instalación, desinstalación y utilidades por distribución.
- `portable/`: Lanzador portable y script de empaquetado `.tar.gz`.
- `tests/`: Pruebas unitarias automatizadas.

## Ejecutar pruebas

Ejecuta las pruebas unitarias antes de enviar cambios:

```bash
python3 -m unittest discover -s tests -v
```

Prueba el instalador y el desinstalador en un directorio XDG temporal aislado para no afectar tu configuración personal:

```bash
XDG_DATA_HOME=/tmp/cw-test/share BIN_DIR=/tmp/cw-test/bin ./scripts/install.sh --no-desktop-icon --yes
XDG_DATA_HOME=/tmp/cw-test/share /tmp/cw-test/bin/cobbleworld-linux info
XDG_DATA_HOME=/tmp/cw-test/share BIN_DIR=/tmp/cw-test/bin /tmp/cw-test/share/cobbleworld-linux/scripts/uninstall.sh --remove-game-data
rm -rf /tmp/cw-test
```

Prueba la generación del paquete portable:

```bash
./portable/build-portable.sh /tmp/cw-dist
/tmp/cw-dist/CobbleWorld-Linux-Portable/cobbleworld-portable.sh info
rm -rf /tmp/cw-dist
```

## Pautas

- Nunca subas credenciales reales, tokens OAuth, partidas ni artefactos generados (`dist/`, `data/`).
- Mantén un único núcleo compartido entre el modo instalado y el modo portable; evita duplicar lógica en los scripts shell.
- Valida cualquier ruta proveniente de manifiestos o archivos comprimidos mediante `safe_join` y conserva las comprobaciones HTTPS y de hashes.
- Actualiza tanto la documentación en inglés como en español cuando añadas o modifiques comandos o funciones visibles para el usuario.
- No incluyas mecanismos destinados a eludir servicios privados de autenticación de CobbleWorld.
