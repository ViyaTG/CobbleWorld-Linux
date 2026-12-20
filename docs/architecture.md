# Architecture

*Read this in [Spanish](architecture.es.md).*

`cobbleworld_linux` is designed as a single shared Python 3 package that runs identically in installed and portable modes. The only difference between modes is directory resolution in `paths.py`.

## Modules

| Module | Responsibility |
| --- | --- |
| `constants.py` | Public endpoints, Minisign public keys, allowed HTTPS download hosts, JVM GC flag allowlists, and stripped Java environment variables |
| `paths.py` | XDG vs. portable directory resolution and `safe_join()` path-traversal guard |
| `crypto.py` | Pure-Python RFC 8032 Ed25519 + Minisign (`Ed` / `ED` BLAKE2b-512) verification and streaming SHA-1/SHA-256/SHA-512 hashing |
| `config.py` | Atomic read/write for `launcher-settings.json`, anti-rollback sequence storage, and JVM argument validation |
| `keyring.py` | Credential storage through Linux Secret Service (`secret-tool` / `libsecret`); refuses plaintext fallback |
| `auth.py` | Microsoft OAuth2 PKCE + Xbox Live + XSTS + Minecraft Services flow, offline UUIDv3 profiles, and Discord limitation notice |
| `manifest.py` | Fetching and cryptographic verification of `launcher.json` (`.minisig`) and `pack.json` (Modrinth index v1) |
| `java_runtime.py` | Java 21 discovery (custom -> managed -> system) and verified Eclipse Adoptium Temurin 21 JRE installation for Linux |
| `installer_core.py` | Policy-aware parallel modpack sync (`replace`/`keep-edits`/`once`), obsolete file cleanup, Minecraft `1.21.1` + Fabric `0.18.4` Linux library installation, native `.so` extraction, Mojang assets, and integrity repair |
| `gpu.py` | Hybrid GPU detection and NVIDIA PRIME / `DRI_PRIME` render offload environment setup |
| `lowmem.py` | Low Memory Mode detection (`/proc/meminfo`), pre-launch config caps (`options.txt`, ModernFix, Xaero's World Map, `optional.perf == "heavy"` mods with user re-enable tracking), and G1GC flag filtering |
| `news.py` | Official `news.json` client with Minisign verification (`news.json.minisig`), HTTPS-only link filtering, anti-rollback checks, local cache fallback, and unread state tracking |
| `optimizer.py` | Client-side FPS optimization preset manager (`equilibrado.json`, `agresivo.json`), pack-verified optional mod toggling, fresh backups deleted on restore, and clean profile switching |
| `mods.py` | Optional mod state management (`mods/` <-> `optional-off/`) and detection of user-added `.jar` files |
| `launch.py` | Linux classpath assembly, JVM argument expansion, environment sanitization, process launch, `launcher-game.log`, and crash-report lookup |
| `status.py` | Minecraft Server List Ping (SLP) client for `cobbleworld.net` |
| `cli.py` | Subcommand parser and terminal output |
| `gui.py` | GTK 3 interface dispatching blocking tasks to worker threads via `GLib.idle_add` |

## Runtime data layout

In installed mode the game directory defaults to `$XDG_DATA_HOME/cobbleworld` (`~/.local/share/cobbleworld`). In portable mode it lives in `./data` beside `cobbleworld-portable.sh`.

```text
<game_dir>/
├── launcher-settings.json
├── launcher-game.log
├── options.txt
├── launcher-cache/         # Cached manifests, sync-state.json, news cache, and anti-rollback sequence
├── optimizer-profiles/     # Editable FPS presets (equilibrado.json, agresivo.json) and .backup-original/
├── runtime/                # Managed Linux Java 21 JRE (.cw-java.json)
├── versions/               # Minecraft 1.21.1 and Fabric 0.18.4 JSON/JARs
├── libraries/              # Vanilla Linux libraries and Fabric libraries
├── natives/                # Extracted Linux .so libraries
├── assets/                 # Mojang asset index and object store
├── mods/                   # Active modpack mods + user extra mods
├── optional-off/           # Disabled optional mods
├── config/
├── resourcepacks/
├── datapacks/
├── logs/
└── crash-reports/
```

## Security checks

- **Manifest and news integrity:** `launcher.json` and `news.json` are verified against the trusted Minisign public keys and expected trusted comments (`cobbleworld-role:launcher.json`, `cobbleworld-role:news.json`), checked for anti-rollback (and expiration for `launcher.json`), and news links are restricted to `https://` URLs before rendering.
- **Download integrity:** All downloads require HTTPS from an explicit allowlist of hosts (`packs.cobbleworld.net`, `cdn.modrinth.com`, Mojang, Fabric Maven, Adoptium/GitHub releases) and are verified by SHA-512, SHA-256, or SHA-1 before atomic replacement.
- **Archive and path safety:** Modpack paths, Fabric library paths, and `.tar.gz`/`.jar` extractions reject path traversal and symlinks pointing outside their target directories.
- **Launch hardening:** Conflicting JVM environment variables (`JAVA_TOOL_OPTIONS`, `_JAVA_OPTIONS`, `CLASSPATH`, etc.) are removed before spawning Java, extra user JVM flags are checked against an allowlist, and `--accessToken` is redacted from the launch header in `launcher-game.log`.

## Distribution modes

- **Installed (`scripts/install.sh`):** Copies `launcher/cobbleworld_linux/` to `$XDG_DATA_HOME/cobbleworld-linux/`, creates `~/.local/bin/cobbleworld-linux`, installs the SVG icon and `.desktop` entry, and records an `install-manifest.json` used by `scripts/uninstall.sh`.
- **Portable (`portable/build-portable.sh`):** Packages the exact same `launcher/cobbleworld_linux/` directory and `scripts/start.sh` together with `cobbleworld-portable.sh`, which exports `COBBLEWORLD_PORTABLE=1` and scopes all writes to `./data`.
