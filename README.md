# CobbleWorld Launcher for Linux

*Read this in [Spanish](README.es.md).*

Unofficial, community-made native Linux launcher for the **CobbleWorld** Minecraft modpack (Minecraft `1.21.1`, Fabric Loader `0.18.4`).

> **Disclaimer:** This is an independent community project created to help Linux players run the CobbleWorld modpack natively. It is not affiliated with, maintained by, or endorsed by CobbleWorld, Mojang AB, or Microsoft.

It runs Minecraft natively on Linux with a Linux Java 21 runtime and Linux LWJGL natives instead of going through Wine. Both the user installer and the portable bundle share the same Python 3 standard-library core, with a GTK 3 desktop interface and a full CLI.

## Features

- **Signed manifest verification:** Fetches `launcher.json` and verifies its Minisign (Ed25519 / BLAKE2b-512) signature, expiration timestamp, anti-rollback sequence number, and `pack.json` SHA-256 hash.
- **Modpack sync and repair:** Incrementally downloads and verifies only new or changed modpack files (SHA-512 / SHA-1), respects `replace`, `keep-edits` (preserves local edits while backing them up to `.bak` and installing the new copy whenever the pack updates a config), and `once` file policies, removes obsolete files dropped by newer pack versions, and installs Minecraft `1.21.1`, Fabric Loader `0.18.4`, Linux natives, and Mojang assets. Repair mode re-checks every file and re-downloads anything missing or damaged.
- **Managed Java 21 for Linux:** Detects an existing Java 21 installation or downloads and verifies Eclipse Adoptium Temurin 21 JRE for Linux (`x64` / `aarch64`), with support for a custom Java path.
- **Optional mods management:** Toggles optional modpack mods by moving them between `mods/` and `optional-off/`, leaving user-added mods untouched.
- **Memory, Low Memory Mode, and JVM settings:** Configures game RAM (default `6144 MB`), supports Low Memory Mode (auto-enabled on PCs with 8 GB RAM or less: caps render/simulation distance to `5`, disables heavy optional mods marked `optional.perf: "heavy"` in `pack.json` while respecting if the player re-enables them, limits Xaero's World Map to `120` regions, enables ModernFix dynamic resources, and filters stutter-prone G1GC flags), and validates extra GC flags while stripping conflicting Java environment variables before launch.
- **FPS optimization profiles (client-side):** Ships two editable JSON presets (`equilibrado` and `agresivo`) that you can activate, switch between, or revert manually with a fresh backup on every application (cleared on restore). See [docs/optimization.md](docs/optimization.md) for exact setting changes and expected results.
- **Signed official news feed:** Fetches `news.json` with Minisign signature verification (`news.json.minisig`, `cobbleworld-role:news.json`), HTTPS-only link filtering, and unread tracking in the desktop GUI (**Novedades** tab) and CLI (`cobbleworld-linux news`).
- **Microsoft and offline accounts:** Supports Microsoft OAuth2 PKCE login stored in the system keyring via `secret-tool` (libsecret), plus local offline profiles. Never stores tokens in plaintext files.
- **Server status and logs:** Queries `cobbleworld.net` using the Minecraft Server List Ping protocol, writes game output to `launcher-game.log`, and locates crash reports.
- **Installed and portable modes:** Installs per-user under XDG directories (no root required) or runs self-contained from a single folder.

## Requirements

- **Required:** Python `3.10` or newer (no third-party `pip` packages needed).
- **Recommended (for GUI and persistent Microsoft sessions):**
  - GTK 3 with PyGObject (`gi`)
  - `libsecret` (`secret-tool`)
  - `xdg-utils` (`xdg-open`)

Install recommended packages on Arch Linux / CachyOS:

```bash
sudo pacman -S --needed python-gobject gtk3 libsecret xdg-utils
```

Install recommended packages on Debian / Ubuntu:

```bash
sudo apt update && sudo apt install -y python3-gi gir1.2-gtk-3.0 libsecret-tools xdg-utils
```

If GTK 3 is not installed, the CLI still works normally.

## Installation

> Looking for a beginner-friendly walkthrough (including ZIP download, first launch, and troubleshooting)? See the [Player Installation & Usage Guide](docs/installation.md).

First, clone the repository (or download and extract the ZIP from GitHub):

```bash
git clone https://github.com/ViyaTG/CobbleWorld-Linux.git
cd CobbleWorld-Linux
```

### Standard user installation

The installer copies the launcher into `~/.local/share/cobbleworld-linux`, creates `~/.local/bin/cobbleworld-linux`, and registers an application menu entry. No root privileges are needed unless you pass `--install-deps` to a distro wrapper.

**Arch Linux / CachyOS:**

```bash
./installer/install-arch.sh
# Or install recommended system packages first:
./installer/install-arch.sh --install-deps
```

**Debian / Ubuntu:**

```bash
./installer/install-debian.sh
# Or install recommended system packages first:
./installer/install-debian.sh --install-deps
```

**Generic Linux installer:**

```bash
./scripts/install.sh --check-deps
./scripts/install.sh
```

Useful installer flags: `--prefix DIR`, `--bin-dir DIR`, `--desktop-icon`, `--no-desktop-icon`, `--launch`, `--yes`.

To uninstall:

```bash
~/.local/share/cobbleworld-linux/scripts/uninstall.sh
```

The uninstaller clears saved accounts from the system keyring (`--forget-accounts`), removes launcher files and shortcuts, and asks whether to keep or remove the game folder (`~/.local/share/cobbleworld`).

### Portable mode

Build a self-contained portable directory and `.tar.gz` archive from the shared core:

```bash
./portable/build-portable.sh
```

Run it from `dist/CobbleWorld-Linux-Portable/`:

```bash
./cobbleworld-portable.sh
```

In portable mode, Java 21, cache, settings, mods, worlds, and logs stay inside `./data`.

## Usage

Run without arguments in a graphical session to open the GTK 3 window:

```bash
cobbleworld-linux
```

Or use the CLI directly:

```bash
cobbleworld-linux info                         # Show paths, mode, keyring, and Java 21 status
cobbleworld-linux status                       # Ping cobbleworld.net
cobbleworld-linux news                         # Show official CobbleWorld news
cobbleworld-linux auth login-microsoft         # Sign in with Microsoft (OAuth2 PKCE)
cobbleworld-linux auth status                  # Check active session and keyring status
cobbleworld-linux auth set-offline PlayerName  # Configure a local offline profile
cobbleworld-linux java install                 # Download Adoptium Temurin 21 JRE for Linux
cobbleworld-linux sync                         # Incrementally download or update modpack, Minecraft, Fabric, and assets
cobbleworld-linux update                       # Check signed manifest and apply incremental modpack updates
cobbleworld-linux repair                       # Verify hashes and re-download missing or broken files
cobbleworld-linux mods list                    # List required, optional, and user-added mods
cobbleworld-linux mods disable <mod.jar>       # Disable an optional mod
cobbleworld-linux mods enable <mod.jar>        # Re-enable an optional mod
cobbleworld-linux optimize list                # List client-side FPS optimization profiles
cobbleworld-linux optimize apply equilibrado   # Apply the balanced FPS profile (with automatic backup)
cobbleworld-linux optimize apply agresivo      # Switch cleanly to the aggressive FPS profile
cobbleworld-linux optimize restore             # Restore original configs, optional mods, and JVM args
cobbleworld-linux config show                  # Print current settings
cobbleworld-linux config set-ram 6144          # Set game memory in MB (2048-32768)
cobbleworld-linux config set-low-memory auto   # Low Memory Mode: auto (<=8 GB), on, or off
cobbleworld-linux config set-jvm "-XX:+UseZGC" # Set validated extra GC flags
cobbleworld-linux config set-java /path/java   # Use a custom Java 21 binary ("" for auto)
cobbleworld-linux config set-wayland auto      # Choose graphics mode: auto, xwayland, or wayland
cobbleworld-linux config set-gpu dedicated     # Choose GPU: dedicated (PRIME), auto, or integrated
cobbleworld-linux play                         # Sync (unless --no-sync) and launch Minecraft
cobbleworld-linux logs                         # Show latest game log and crash report paths
cobbleworld-linux --forget-accounts            # Remove stored sessions from the system keyring
```

Global options accepted before any subcommand: `--portable`, `--portable-dir DIR`, `--game-dir DIR`.

## Configuration and environment variables

Settings are stored in `launcher-settings.json` inside the game directory (`~/.local/share/cobbleworld` when installed, or `./data` in portable mode).

Supported environment variables:

- `COBBLEWORLD_PORTABLE`: Set to `1` to force portable mode.
- `COBBLEWORLD_PORTABLE_DIR`: Override the portable root directory.
- `COBBLEWORLD_GAME_DIR`: Override the game data directory in installed mode.
- `XDG_DATA_HOME`: Standard XDG base directory for installed launcher and game data.

## Known limitations

- **Discord login:** CobbleWorld's Discord authentication depends on private server-side services and is not implemented in this launcher. Use Microsoft (premium) login or local offline mode instead.
- **Keyring requirement for Microsoft sessions:** Persistent Microsoft tokens require a working Secret Service daemon (`secret-tool` / `libsecret`). The launcher intentionally refuses to write credentials to plaintext files.

## Project structure

```text
CobbleWorld-Linux/
├── installer/          # Distro wrappers, desktop entry, and SVG icon
├── portable/           # Portable runner and bundle builder
├── launcher/           # Shared Python core, GTK 3 GUI, and CLI
├── scripts/            # install.sh, start.sh, update.sh, uninstall.sh
├── tests/              # Unit test suite
└── docs/               # Technical documentation (EN / ES)
```

For details on modules, data flow, and security checks, see [docs/architecture.md](docs/architecture.md). For FPS tuning presets and exact config changes, see [docs/optimization.md](docs/optimization.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, testing, and pull request guidelines.
