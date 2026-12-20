# Guía de instalación y uso para jugadores

*Leer en [inglés](installation.md).*

Esta guía explica paso a paso cómo instalar y jugar **CobbleWorld** en Linux desde cero, incluso si casi nunca usas la terminal.

## ¿Qué modalidad me conviene?

- **Instalación estándar (recomendada):** Instala el launcher para tu usuario, añade **CobbleWorld Launcher** al menú de aplicaciones y permite crear un acceso directo en el Escritorio.
- **Modo portable:** Guarda todo dentro de una sola carpeta (Java 21, mods, ajustes, mundos y logs quedan en `data/`). Es útil si quieres llevarlo en un disco externo o probarlo sin instalar nada en tu sistema.

## Paso 1: Descargar el proyecto

Tienes dos formas de descargarlo:

### Opción A: Descargar ZIP (la más sencilla, sin usar Git)

1. Abre https://github.com/ViyaTG/CobbleWorld-Linux en tu navegador.
2. Haz clic en el botón verde **Code** y elige **Download ZIP**.
3. Descomprime `CobbleWorld-Linux-main.zip` donde prefieras (por ejemplo, en Descargas).
4. Abre una terminal dentro de la carpeta descomprimida (en la mayoría de gestores de archivos basta con clic derecho dentro de la carpeta -> **Abrir en terminal**).

### Opción B: Clonar con Git

```bash
git clone https://github.com/ViyaTG/CobbleWorld-Linux.git
cd CobbleWorld-Linux
```

## Paso 2: Instalar (o generar versión portable)

### Instalación estándar

Ejecuta el script correspondiente a tu distribución. La opción `--install-deps` instala automáticamente los paquetes recomendados (GTK 3 para la ventana gráfica y `libsecret` para guardar tu sesión de Microsoft de forma segura).

**Arch Linux / CachyOS / EndeavourOS / Manjaro:**

```bash
./installer/install-arch.sh --install-deps
```

**Ubuntu / Debian / Linux Mint / Pop!_OS:**

```bash
./installer/install-debian.sh --install-deps
```

**Otras distribuciones Linux:**

Asegúrate de tener instalados Python 3.10+, GTK 3 (`PyGObject`), `libsecret` (`secret-tool`) y `xdg-utils`, y ejecuta:

```bash
./scripts/install.sh
```

Durante la instalación te preguntará si también quieres un acceso directo en el Escritorio.

### Modo portable

Si prefieres no instalar el launcher en el sistema:

```bash
./portable/build-portable.sh
```

Esto genera la carpeta lista para usar `dist/CobbleWorld-Linux-Portable/`. Puedes mover esa carpeta a donde quieras y abrir el launcher ejecutando:

```bash
./dist/CobbleWorld-Linux-Portable/cobbleworld-portable.sh
```

## Paso 3: Abrir el launcher e iniciar sesión

1. Abre **CobbleWorld Launcher** desde tu menú de aplicaciones (o ejecuta `cobbleworld-linux` en una terminal).
2. En la pestaña **Jugar**, haz clic en **Iniciar sesión Microsoft (Premium)**.
3. Se abrirá tu navegador en la página oficial de Microsoft. Al terminar, puedes cerrar la pestaña y volver al launcher.
4. Tu sesión queda guardada en el llavero/keyring del sistema (nunca en un archivo de texto plano).

> **Sobre el inicio de sesión con Discord:** La autenticación con Discord depende de servicios privados de CobbleWorld y no está soportada en este launcher comunitario. Para cuentas premium usa el inicio de sesión con Microsoft; para probar en un jugador puedes activar el modo offline con un nombre local.

## Paso 4: Ajustar la RAM y empezar a jugar

1. Entra en la pestaña **Ajustes y reparación** si quieres cambiar la memoria asignada:
   - **Recomendado:** `6144 MB` (6 GB) en equipos con 12 GB o más de RAM.
   - **Equipos con 8 GB de RAM:** `4096 MB` (4 GB) y cierra pestañas pesadas del navegador mientras juegas.
2. Haz clic en **Guardar ajustes** si modificaste algo.
3. Vuelve a **Jugar** y pulsa **JUGAR COBBLEWORLD**.

En el **primer arranque**, el launcher descargará automáticamente:

- Java 21 para Linux (solo si no tienes ya Java 21 instalado).
- Minecraft `1.21.1`, Fabric Loader `0.18.4` y el modpack de CobbleWorld (~1.5 GB en total).

Esta primera descarga puede tardar unos minutos según tu conexión. A partir de la segunda vez el juego arrancará mucho más rápido.

## Tareas habituales

### Actualizar el modpack

Pulsa **Actualizar / Sincronizar** en el launcher (o ejecuta `cobbleworld-linux update`). Solo se descargarán los archivos nuevos o modificados.

### Activar o desactivar mods opcionales

Abre la pestaña **Mods opcionales** y marca o desmarca los mods que quieras (por ejemplo Distant Horizons, Jade, AppleSkin o Fullbright). Los mods desactivados se mueven a `optional-off/` para que las actualizaciones no los vuelvan a activar.

Si añades tus propios mods `.jar` en la carpeta `mods/`, el launcher no los toca.

### Reparar si algo falla

Si Minecraft no arranca o algún archivo se dañó, entra en **Ajustes y reparación** y pulsa **Reparar instalación** (o ejecuta `cobbleworld-linux repair`). El launcher verifica el hash de cada archivo y vuelve a descargar lo que falte o esté corrupto, sin borrar tus mundos.

### Dónde están tus mundos, capturas y logs

Pulsa **Abrir carpeta** en la pestaña de ajustes para abrir la carpeta del juego directamente:

- **Modo instalado:** `~/.local/share/cobbleworld/`
- **Modo portable:** `<carpeta-portable>/data/`

El registro del juego se guarda en `launcher-game.log` y los reportes de fallo en `crash-reports/`.

### Desinstalar

Ejecuta el desinstalador desde la terminal:

```bash
~/.local/share/cobbleworld-linux/scripts/uninstall.sh
```

Borrará tus sesiones guardadas del keyring, eliminará los archivos y accesos directos del launcher y te preguntará si deseas conservar o borrar la carpeta del juego (mundos, capturas y ajustes).

En modo portable, ejecuta `./cobbleworld-portable.sh --forget-accounts` si quieres limpiar tu sesión del keyring y después borra la carpeta portable.

## Problemas frecuentes

### No se abre la ventana gráfica del launcher

Comprueba que tienes instalados GTK 3 y PyGObject:

- **Arch / CachyOS:** `sudo pacman -S --needed python-gobject gtk3`
- **Ubuntu / Debian:** `sudo apt install -y python3-gi gir1.2-gtk-3.0`

Incluso sin GTK 3 puedes usar todo desde la terminal con `cobbleworld-linux play`.

### El inicio de sesión de Microsoft no puede guardar la sesión

Asegúrate de tener `libsecret` (`secret-tool`) instalado y tu llavero de escritorio (GNOME Keyring o KWallet) desbloqueado:

- **Arch / CachyOS:** `sudo pacman -S --needed libsecret`
- **Ubuntu / Debian:** `sudo apt install -y libsecret-tools`

### `cobbleworld-linux: command not found` en la terminal

El comando se instala en `~/.local/bin/cobbleworld-linux`. Puedes abrir **CobbleWorld Launcher** desde el menú de aplicaciones, ejecutar `~/.local/bin/cobbleworld-linux`, o añadir `~/.local/bin` a tu variable `PATH`.

### Fallos de ventana, ratón o gráficos en Wayland

Entra en **Ajustes y reparación**, cambia **Sesión gráfica Linux** de `auto` a `xwayland`, pulsa **Guardar ajustes** y vuelve a iniciar el juego.

### FPS inestables o tirones en servidores multijugador

Abre **Ajustes y reparación** y prueba los perfiles de optimización del lado del cliente (`equilibrado` o `agresivo`), o activa el **Modo de poca memoria** si tu equipo tiene 8 GB de RAM o menos. Consulta la guía de [Perfiles de optimización de FPS](optimization.es.md) para ver qué configuración modifica cada perfil.
