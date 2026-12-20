# CobbleWorld Launcher para Linux

*Leer en [inglés](README.md).*

Launcher nativo para Linux, desarrollado de forma comunitaria y no oficial, para el modpack **CobbleWorld** (Minecraft `1.21.1`, Fabric Loader `0.18.4`).

> **Aviso:** Este es un proyecto comunitario independiente creado para ayudar a jugadores de Linux a ejecutar el modpack de CobbleWorld de forma nativa. No está afiliado, mantenido ni respaldado por CobbleWorld, Mojang AB ni Microsoft.

Ejecuta Minecraft de forma nativa en Linux con Java 21 para Linux y librerías LWJGL nativas, sin depender de Wine. Tanto el instalador de usuario como la versión portable comparten el mismo núcleo en Python 3 (solo biblioteca estándar), con interfaz de escritorio GTK 3 y CLI completa.

## Características

- **Verificación de manifiestos firmados:** Descarga `launcher.json` y valida su firma Minisign (Ed25519 / BLAKE2b-512), fecha de expiración, secuencia anti-rollback y hash SHA-256 de `pack.json`.
- **Sincronización incremental y reparación del modpack:** Descarga y comprueba únicamente los archivos nuevos o modificados del modpack (SHA-512 / SHA-1), respeta las políticas `replace`, `keep-edits` (conserva tus cambios locales y, si el pack actualiza un archivo de configuración, guarda una copia `.bak` del jugador e instala la versión nueva) y `once`, limpia archivos obsoletos eliminados en nuevas versiones e instala Minecraft `1.21.1`, Fabric Loader `0.18.4`, nativos para Linux y recursos de Mojang. El modo de reparación revisa todos los archivos y vuelve a descargar los que falten o estén dañados.
- **Java 21 gestionado para Linux:** Detecta una instalación local de Java 21 o descarga y verifica Eclipse Adoptium Temurin 21 JRE para Linux (`x64` / `aarch64`), con soporte para indicar un ejecutable Java propio.
- **Gestión de mods opcionales:** Activa o desactiva mods opcionales moviéndolos entre `mods/` y `optional-off/`, sin tocar los mods extra añadidos por el usuario.
- **Memoria RAM, Modo de poca memoria y argumentos JVM:** Permite ajustar la memoria del juego (`6144 MB` por defecto), incluye Modo de poca memoria (se activa solo en PCs con 8 GB de RAM o menos: limita distancia de renderizado/simulación a `5`, desactiva los mods opcionales marcados con `optional.perf: "heavy"` en `pack.json` respetando si el jugador los vuelve a activar, limita el mapa de Xaero a `120` regiones, activa recursos dinámicos en ModernFix y filtra flags de G1GC que provocan tirones) y valida argumentos extra de GC limpiando variables conflictivas de Java antes de lanzar.
- **Perfiles de optimización FPS (100 % cliente):** Incluye dos perfiles editables en JSON (`equilibrado` y `agresivo`) para activar, alternar o restaurar manualmente con respaldo fresco en cada aplicación (y limpieza del respaldo al restaurar). Consulta [docs/optimization.es.md](docs/optimization.es.md) para ver cada ajuste que modifican y qué esperar de cada perfil.
- **Novedades oficiales firmadas:** Consulta `news.json` verificando su firma Minisign (`news.json.minisig`, `cobbleworld-role:news.json`), filtrando enlaces a `https://` y mostrando noticias sin leer en la pestaña **Novedades** de la interfaz gráfica y en la CLI (`cobbleworld-linux news`).
- **Cuentas Microsoft y modo offline:** Soporta inicio de sesión Microsoft OAuth2 PKCE guardado en el keyring del sistema mediante `secret-tool` (libsecret), además de perfiles locales offline. Nunca guarda tokens en texto plano.
- **Estado del servidor y registros:** Consulta `cobbleworld.net` por protocolo Minecraft Server List Ping, guarda la salida del juego en `launcher-game.log` y localiza informes de error (`crash-reports`).
- **Modo instalado y modo portable:** Se instala por usuario en directorios XDG (sin `root`) o se ejecuta de forma autocontenida desde una sola carpeta.

## Requisitos

- **Obligatorio:** Python `3.10` o superior (no requiere paquetes de `pip`).
- **Recomendado (para la GUI y sesiones persistentes de Microsoft):**
  - GTK 3 con PyGObject (`gi`)
  - `libsecret` (`secret-tool`)
  - `xdg-utils` (`xdg-open`)

Instalar paquetes recomendados en Arch Linux / CachyOS:

```bash
sudo pacman -S --needed python-gobject gtk3 libsecret xdg-utils
```

Instalar paquetes recomendados en Debian / Ubuntu:

```bash
sudo apt update && sudo apt install -y python3-gi gir1.2-gtk-3.0 libsecret-tools xdg-utils
```

Si GTK 3 no está instalado, la interfaz de línea de comandos funciona con normalidad.

## Instalación

> ¿Buscas una guía paso a paso pensada para jugadores (incluyendo descarga en ZIP sin Git, primer arranque y solución de problemas)? Consulta la [Guía de instalación y uso para jugadores](docs/installation.es.md).

Primero clona el repositorio (o descarga y descomprime el ZIP desde GitHub):

```bash
git clone https://github.com/ViyaTG/CobbleWorld-Linux.git
cd CobbleWorld-Linux
```

### Instalación estándar por usuario

El instalador copia el launcher en `~/.local/share/cobbleworld-linux`, crea `~/.local/bin/cobbleworld-linux` y registra el acceso en el menú de aplicaciones. No requiere permisos de administrador salvo que uses `--install-deps` en los scripts específicos de distribución.

**Arch Linux / CachyOS:**

```bash
./installer/install-arch.sh
# O instalar antes los paquetes recomendados del sistema:
./installer/install-arch.sh --install-deps
```

**Debian / Ubuntu:**

```bash
./installer/install-debian.sh
# O instalar antes los paquetes recomendados del sistema:
./installer/install-debian.sh --install-deps
```

**Instalador genérico para Linux:**

```bash
./scripts/install.sh --check-deps
./scripts/install.sh
```

Opciones útiles del instalador: `--prefix DIR`, `--bin-dir DIR`, `--desktop-icon`, `--no-desktop-icon`, `--launch`, `--yes`.

Para desinstalar:

```bash
~/.local/share/cobbleworld-linux/scripts/uninstall.sh
```

El desinstalador borra las sesiones del keyring del sistema (`--forget-accounts`), elimina los archivos y accesos directos del launcher y pregunta si deseas conservar o eliminar la carpeta del juego (`~/.local/share/cobbleworld`).

### Modo portable

Genera una carpeta portable autocontenida y su archivo `.tar.gz` a partir del núcleo compartido:

```bash
./portable/build-portable.sh
```

Ejecútalo desde `dist/CobbleWorld-Linux-Portable/`:

```bash
./cobbleworld-portable.sh
```

En modo portable, Java 21, caché, ajustes, mods, mundos y logs se guardan dentro de `./data`.

## Uso

Ejecútalo sin argumentos en una sesión gráfica para abrir la ventana GTK 3:

```bash
cobbleworld-linux
```

O utiliza directamente la CLI:

```bash
cobbleworld-linux info                         # Muestra rutas, modo, keyring y estado de Java 21
cobbleworld-linux status                       # Consulta el estado de cobbleworld.net
cobbleworld-linux news                         # Muestra las novedades oficiales de CobbleWorld
cobbleworld-linux auth login-microsoft         # Inicia sesión con Microsoft (OAuth2 PKCE)
cobbleworld-linux auth status                  # Comprueba sesión activa y estado del keyring
cobbleworld-linux auth set-offline MiUsuario   # Configura un perfil local offline
cobbleworld-linux java install                 # Descarga Adoptium Temurin 21 JRE para Linux
cobbleworld-linux sync                         # Descarga o actualiza incrementalmente modpack, Minecraft, Fabric y assets
cobbleworld-linux update                       # Comprueba el manifiesto firmado y aplica actualizaciones incrementales
cobbleworld-linux repair                       # Verifica hashes y repara archivos faltantes o dañados
cobbleworld-linux mods list                    # Lista mods obligatorios, opcionales y mods extra
cobbleworld-linux mods disable <mod.jar>       # Desactiva un mod opcional
cobbleworld-linux mods enable <mod.jar>        # Vuelve a activar un mod opcional
cobbleworld-linux optimize list                # Lista los perfiles de optimización FPS disponibles
cobbleworld-linux optimize apply equilibrado   # Aplica el perfil equilibrado (con respaldo automático)
cobbleworld-linux optimize apply agresivo      # Cambia de forma limpia al perfil agresivo
cobbleworld-linux optimize restore             # Restaura configs, mods opcionales y argumentos JVM originales
cobbleworld-linux config show                  # Muestra la configuración actual
cobbleworld-linux config set-ram 6144          # Ajusta memoria RAM en MB (2048-32768)
cobbleworld-linux config set-low-memory auto   # Modo de poca memoria: auto (<=8 GB), on u off
cobbleworld-linux config set-jvm "-XX:+UseZGC" # Configura flags extra de GC validados
cobbleworld-linux config set-java /ruta/java   # Usa un binario Java 21 propio ("" = automático)
cobbleworld-linux config set-wayland auto      # Modo gráfico: auto, xwayland o wayland
cobbleworld-linux config set-gpu dedicated     # Selección de GPU: dedicated (PRIME), auto o integrated
cobbleworld-linux play                         # Sincroniza (salvo --no-sync) y lanza Minecraft
cobbleworld-linux logs                         # Muestra las rutas del último log y crash report
cobbleworld-linux --forget-accounts            # Borra sesiones guardadas del keyring del sistema
```

Opciones globales antes de cualquier subcomando: `--portable`, `--portable-dir DIR`, `--game-dir DIR`.

## Configuración y variables de entorno

Los ajustes se guardan en `launcher-settings.json` dentro de la carpeta del juego (`~/.local/share/cobbleworld` en modo instalado o `./data` en modo portable).

Variables de entorno soportadas:

- `COBBLEWORLD_PORTABLE`: Definir a `1` para forzar el modo portable.
- `COBBLEWORLD_PORTABLE_DIR`: Sobrescribe el directorio raíz en modo portable.
- `COBBLEWORLD_GAME_DIR`: Sobrescribe el directorio de datos del juego en modo instalado.
- `XDG_DATA_HOME`: Directorio base XDG para los archivos del launcher y del juego.

## Limitaciones conocidas

- **Inicio de sesión con Discord:** La autenticación mediante Discord de CobbleWorld depende de servicios privados del servidor y no está implementada en este launcher. Utiliza inicio de sesión Microsoft (premium) o modo local offline.
- **Requisito de keyring para sesiones Microsoft:** Persistir sesiones Microsoft requiere un servicio Secret Service activo (`secret-tool` / `libsecret`). El launcher evita deliberadamente guardar credenciales en archivos de texto plano.

## Estructura del proyecto

```text
CobbleWorld-Linux/
├── installer/          # Wrappers de distribución, entrada .desktop e icono SVG
├── portable/           # Lanzador portable y script de empaquetado
├── launcher/           # Núcleo compartido en Python, GUI GTK 3 y CLI
├── scripts/            # install.sh, start.sh, update.sh, uninstall.sh
├── tests/              # Batería de pruebas unitarias
└── docs/               # Documentación técnica (EN / ES)
```

Consulta [docs/architecture.es.md](docs/architecture.es.md) para ver los módulos, el flujo de datos y las validaciones de seguridad. Para conocer los perfiles de optimización FPS y los cambios exactos de configuración, revisa [docs/optimization.es.md](docs/optimization.es.md).

## Contribuir

Revisa [CONTRIBUTING.es.md](CONTRIBUTING.es.md) para preparar el entorno de desarrollo, ejecutar pruebas y enviar cambios.
