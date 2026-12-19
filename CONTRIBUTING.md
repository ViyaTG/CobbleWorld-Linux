# Contributing

*Read this in [Spanish](CONTRIBUTING.es.md).*

Contributions, bug reports, and improvements for other Linux distributions are welcome.

## Development setup

You only need Python `3.10+` and Git. For GUI changes, install PyGObject and GTK 3 (`python-gobject gtk3` on Arch Linux or `python3-gi gir1.2-gtk-3.0` on Debian/Ubuntu).

Run directly from the repository without installing globally:

```bash
./scripts/start.sh info
./scripts/start.sh --portable --portable-dir /tmp/cw-dev info
```

## Code layout

- `launcher/cobbleworld_linux/`: Core modules, CLI (`cli.py`), and GTK 3 UI (`gui.py`). Keep the core free of third-party Python dependencies so both installed and portable modes work out of the box.
- `scripts/` and `installer/`: Installation, uninstallation, and distro-specific helpers.
- `portable/`: Portable entrypoint and tarball packaging script.
- `tests/`: Automated unit tests.

## Running tests

Run the unit test suite before submitting changes:

```bash
python3 -m unittest discover -s tests -v
```

Test the installer and uninstaller in an isolated temporary XDG directory so you do not affect your personal setup:

```bash
XDG_DATA_HOME=/tmp/cw-test/share BIN_DIR=/tmp/cw-test/bin ./scripts/install.sh --no-desktop-icon --yes
XDG_DATA_HOME=/tmp/cw-test/share /tmp/cw-test/bin/cobbleworld-linux info
XDG_DATA_HOME=/tmp/cw-test/share BIN_DIR=/tmp/cw-test/bin /tmp/cw-test/share/cobbleworld-linux/scripts/uninstall.sh --remove-game-data
rm -rf /tmp/cw-test
```

Test the portable build:

```bash
./portable/build-portable.sh /tmp/cw-dist
/tmp/cw-dist/CobbleWorld-Linux-Portable/cobbleworld-portable.sh info
rm -rf /tmp/cw-dist
```

## Guidelines

- Never commit real credentials, OAuth tokens, game saves, or generated build outputs (`dist/`, `data/`).
- Keep the shared core identical across installed and portable modes; avoid duplicating logic in shell scripts.
- Validate all paths extracted from archives or manifests with `safe_join` and keep HTTPS/hash verification intact.
- Update both English and Spanish documentation when adding or changing user-facing features or CLI flags.
- Do not add workarounds intended to bypass CobbleWorld's private authentication services.
