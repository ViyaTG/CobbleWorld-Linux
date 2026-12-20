# Player Installation & Usage Guide

*Read this in [Spanish](installation.es.md).*

This guide walks you through installing and playing **CobbleWorld** on Linux from scratch, without needing prior experience with the terminal.

## Which mode should I pick?

- **Standard installation (recommended):** Installs the launcher for your user account, adds **CobbleWorld Launcher** to your applications menu, and lets you create a Desktop shortcut.
- **Portable mode:** Runs everything from a single folder (Java 21, mods, settings, worlds, and logs stay inside `data/`). Useful if you want to keep it on an external drive or try it without installing anything.

## Step 1: Download the project

You have two ways to download it:

### Option A: Download ZIP (easiest, no Git needed)

1. Open https://github.com/ViyaTG/CobbleWorld-Linux in your browser.
2. Click the green **Code** button and choose **Download ZIP**.
3. Extract `CobbleWorld-Linux-main.zip` anywhere (for example, in your Downloads folder).
4. Open a terminal inside the extracted folder (in most file managers, right-click inside the folder and select **Open in Terminal**).

### Option B: Clone with Git

```bash
git clone https://github.com/ViyaTG/CobbleWorld-Linux.git
cd CobbleWorld-Linux
```

## Step 2: Install (or build Portable)

### Standard installation

Run the script for your Linux distribution. Adding `--install-deps` automatically installs the recommended packages (GTK 3 for the window and `libsecret` to remember your Microsoft login).

**Arch Linux / CachyOS / EndeavourOS / Manjaro:**

```bash
./installer/install-arch.sh --install-deps
```

**Ubuntu / Debian / Linux Mint / Pop!_OS:**

```bash
./installer/install-debian.sh --install-deps
```

**Other Linux distributions:**

First make sure you have Python 3.10+, GTK 3 (`PyGObject`), `libsecret` (`secret-tool`), and `xdg-utils` installed, then run:

```bash
./scripts/install.sh
```

During installation, you will be asked if you also want a shortcut on your Desktop.

### Portable mode

If you prefer not to install the launcher into your system:

```bash
./portable/build-portable.sh
```

This creates the ready-to-use folder `dist/CobbleWorld-Linux-Portable/`. You can move that folder anywhere and launch it with:

```bash
./dist/CobbleWorld-Linux-Portable/cobbleworld-portable.sh
```

## Step 3: Open the launcher and sign in

1. Open **CobbleWorld Launcher** from your applications menu (or run `cobbleworld-linux` in a terminal).
2. In the **Play** tab, click **Iniciar sesión Microsoft (Premium)**.
3. Your browser will open Microsoft's sign-in page. After signing in, you can close the tab and return to the launcher.
4. Your session is stored in your system's keyring (never in a plain text file).

> **About Discord sign-in:** Discord login depends on CobbleWorld's private backend services and is not supported in this community launcher. For multiplayer on official premium accounts, use Microsoft login. For single-player testing, you can enable offline mode with a local username.

## Step 4: Set RAM and start playing

1. Open the **Ajustes y reparación** (Settings & Repair) tab if you want to adjust memory:
   - **Recommended:** `6144 MB` (6 GB) on systems with 12 GB+ of RAM.
   - **Tight on memory:** `4096 MB` (4 GB) on 8 GB systems (close heavy browser tabs while playing).
2. Click **Guardar ajustes** if you changed anything.
3. Return to **Jugar** and click **JUGAR COBBLEWORLD**.

On the **first launch**, the launcher automatically downloads:

- Java 21 for Linux (only if you do not already have Java 21 installed).
- Minecraft `1.21.1`, Fabric Loader `0.18.4`, and the CobbleWorld modpack (~1.5 GB total).

This first download can take a few minutes depending on your connection. Subsequent launches start much faster.

## Everyday tasks

### Updating the modpack

Click **Actualizar / Sincronizar** in the launcher window (or run `cobbleworld-linux update`). Only changed or missing files are downloaded.

### Enabling or disabling optional mods

Open the **Mods opcionales** tab and check or uncheck any optional mod (such as Distant Horizons, Jade, AppleSkin, or Fullbright). Disabled mods are moved to `optional-off/` so updates do not turn them back on.

If you drop your own extra `.jar` mods into the `mods/` folder, the launcher leaves them untouched.

### Repairing a broken installation

If Minecraft fails to start or a file gets corrupted, open **Ajustes y reparación** and click **Reparar instalación** (or run `cobbleworld-linux repair`). The launcher verifies every file hash and re-downloads anything missing or damaged without touching your worlds.

### Where your worlds, screenshots, and logs are saved

Click **Abrir carpeta** in the Settings tab to open the game directory directly:

- **Installed mode:** `~/.local/share/cobbleworld/`
- **Portable mode:** `<portable-folder>/data/`

Game logs are saved in `launcher-game.log`, and crash reports are in `crash-reports/`.

### Uninstalling

Run the uninstaller from a terminal:

```bash
~/.local/share/cobbleworld-linux/scripts/uninstall.sh
```

It removes your saved sessions from the keyring, deletes the launcher files and menu shortcut, and asks whether you want to keep or delete your game folder (worlds, screenshots, and settings).

For portable mode, run `./cobbleworld-portable.sh --forget-accounts` if you want to clear your keyring session, then delete the portable folder.

## Common issues

### The launcher window does not open

Make sure GTK 3 and PyGObject are installed:

- **Arch / CachyOS:** `sudo pacman -S --needed python-gobject gtk3`
- **Ubuntu / Debian:** `sudo apt install -y python3-gi gir1.2-gtk-3.0`

You can still run everything from the terminal with `cobbleworld-linux play` even without GTK 3.

### Microsoft login cannot save my session

Make sure `libsecret` (`secret-tool`) is installed and your desktop keyring (GNOME Keyring or KWallet) is unlocked:

- **Arch / CachyOS:** `sudo pacman -S --needed libsecret`
- **Ubuntu / Debian:** `sudo apt install -y libsecret-tools`

### `cobbleworld-linux: command not found` in terminal

The launcher installs its command to `~/.local/bin/cobbleworld-linux`. You can either open **CobbleWorld Launcher** from your desktop app menu, run `~/.local/bin/cobbleworld-linux`, or add `~/.local/bin` to your shell `PATH`.

### Window, mouse, or graphics glitches on Wayland

Open **Ajustes y reparación**, change **Sesión gráfica Linux** from `auto` to `xwayland`, click **Guardar ajustes**, and launch the game again.

### Unstable FPS or stutters on multiplayer servers

Open **Ajustes y reparación** and test the built-in client-side optimization presets (`equilibrado` or `agresivo`), or enable **Modo de poca memoria** if your PC has 8 GB of RAM or less. See the [FPS Optimization Profiles guide](optimization.md) for the exact settings changed by each profile.
