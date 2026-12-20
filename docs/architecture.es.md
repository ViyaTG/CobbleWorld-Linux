# Arquitectura

*Leer en [inglés](architecture.md).*

`cobbleworld_linux` está estructurado como un único paquete Python 3 compartido que se ejecuta igual en modo instalado y en modo portable. La única diferencia entre ambas modalidades es la resolución de directorios en `paths.py`.

## Módulos

| Módulo | Responsabilidad |
| --- | --- |
| `constants.py` | Endpoints públicos, claves públicas Minisign, lista de hosts HTTPS permitidos, flags JVM GC aceptados y variables de entorno Java filtradas |
| `paths.py` | Resolución de rutas XDG frente a modo portable y protección `safe_join()` contra path traversal |
| `crypto.py` | Verificación RFC 8032 Ed25519 + Minisign (`Ed` / `ED` BLAKE2b-512) en Python puro y cálculo de hashes SHA-1/SHA-256/SHA-512 |
| `config.py` | Lectura y escritura atómica de `launcher-settings.json`, control de secuencia anti-rollback y validación de argumentos JVM |
| `keyring.py` | Almacenamiento de credenciales mediante Linux Secret Service (`secret-tool` / `libsecret`); sin respaldo en texto plano |
| `auth.py` | Flujo Microsoft OAuth2 PKCE + Xbox Live + XSTS + Minecraft Services, perfiles offline UUIDv3 y aviso sobre Discord |
| `manifest.py` | Descarga y verificación criptográfica de `launcher.json` (`.minisig`) y `pack.json` (índice Modrinth v1) |
| `java_runtime.py` | Detección de Java 21 (personalizado -> gestionado -> sistema) e instalación verificada de Eclipse Adoptium Temurin 21 JRE para Linux |
| `installer_core.py` | Sincronización paralela del modpack respetando políticas (`replace`/`keep-edits`/`once`), limpieza de obsoletos, instalación de librerías Linux de Minecraft `1.21.1` + Fabric `0.18.4`, extracción de nativos `.so`, assets de Mojang y reparación |
| `gpu.py` | Detección de GPUs híbridas y configuración de entorno para NVIDIA PRIME / `DRI_PRIME` |
| `lowmem.py` | Detección de RAM del sistema (`/proc/meminfo`), ajustes previos al arranque del Modo de poca memoria (`options.txt`, ModernFix, Xaero's World Map y mods opcionales con `optional.perf == "heavy"` respetando reactivaciones del usuario) y filtrado de flags G1GC |
| `news.py` | Cliente de `news.json` con verificación Minisign (`news.json.minisig`), filtrado de enlaces `https://`, control anti-rollback, respaldo local en caché y seguimiento de noticias sin leer |
| `optimizer.py` | Gestor de perfiles FPS del lado del cliente (`equilibrado.json`, `agresivo.json`), desactivación verificada solo sobre mods opcionales del pack, respaldo fresco borrado al restaurar y cambio limpio |
| `mods.py` | Gestión de mods opcionales (`mods/` <-> `optional-off/`) y detección de archivos `.jar` añadidos por el usuario |
| `launch.py` | Construcción del classpath Linux, expansión de argumentos JVM, limpieza del entorno, ejecución del juego, `launcher-game.log` y búsqueda de crash reports |
| `status.py` | Cliente Minecraft Server List Ping (SLP) para `cobbleworld.net` |
| `cli.py` | Parser de subcomandos y salida en terminal |
| `gui.py` | Interfaz gráfica GTK 3 que ejecuta tareas de red y disco en hilos secundarios mediante `GLib.idle_add` |

## Estructura de datos en ejecución

En modo instalado, la carpeta del juego por defecto es `$XDG_DATA_HOME/cobbleworld` (`~/.local/share/cobbleworld`). En modo portable se ubica en `./data` junto a `cobbleworld-portable.sh`.

```text
<game_dir>/
├── launcher-settings.json
├── launcher-game.log
├── options.txt
├── launcher-cache/         # Caché de manifiestos, sync-state.json, caché de noticias y secuencia anti-rollback
├── optimizer-profiles/     # Perfiles FPS editables (equilibrado.json, agresivo.json) y .backup-original/
├── runtime/                # JRE Java 21 Linux gestionado (.cw-java.json)
├── versions/               # JSON y JARs de Minecraft 1.21.1 y Fabric 0.18.4
├── libraries/              # Librerías Linux de Minecraft y Fabric
├── natives/                # Librerías nativas .so extraídas
├── assets/                 # Índice de recursos y objetos de Mojang
├── mods/                   # Mods activos del modpack + mods extra del usuario
├── optional-off/           # Mods opcionales desactivados
├── config/
├── resourcepacks/
├── datapacks/
├── logs/
└── crash-reports/
```

## Controles de seguridad

- **Integridad de manifiestos y noticias:** `launcher.json` y `news.json` se verifican con las claves públicas Minisign y los comentarios firmados esperados (`cobbleworld-role:launcher.json`, `cobbleworld-role:news.json`), validando anti-rollback (y expiración en `launcher.json`), y los enlaces de noticias se restringen exclusivamente a `https://`.
- **Integridad de descargas:** Todas las descargas exigen HTTPS desde una lista explícita de hosts permitidos (`packs.cobbleworld.net`, `cdn.modrinth.com`, Mojang, Fabric Maven, Adoptium/GitHub releases) y verifican SHA-512, SHA-256 o SHA-1 antes de reemplazar el archivo destino de forma atómica.
- **Seguridad en rutas y archivos comprimidos:** Las rutas de `pack.json`, las librerías de Fabric y la extracción de `.tar.gz`/`.jar` bloquean saltos de directorio y enlaces simbólicos fuera del destino.
- **Aislamiento al lanzar Java:** Se eliminan variables conflictivas (`JAVA_TOOL_OPTIONS`, `_JAVA_OPTIONS`, `CLASSPATH`, etc.), los flags extra de usuario pasan por una lista blanca y `--accessToken` se redacta en la cabecera de `launcher-game.log`.

## Modalidades de distribución

- **Instalado (`scripts/install.sh`):** Copia `launcher/cobbleworld_linux/` en `$XDG_DATA_HOME/cobbleworld-linux/`, crea `~/.local/bin/cobbleworld-linux`, instala el icono SVG y el archivo `.desktop`, y registra `install-manifest.json` para `scripts/uninstall.sh`.
- **Portable (`portable/build-portable.sh`):** Empaqueta exactamente el mismo directorio `launcher/cobbleworld_linux/` y `scripts/start.sh` junto a `cobbleworld-portable.sh`, que define `COBBLEWORLD_PORTABLE=1` y aísla todos los datos en `./data`.
