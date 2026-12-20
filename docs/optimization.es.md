# Perfiles de optimización de FPS

*Leer en [inglés](optimization.md).*

CobbleWorld incluye varios mods visuales del lado del cliente (animaciones personalizadas para mobs vanilla, iluminación dinámica, reverberación acústica y varios sistemas de partículas solapados). En servidores multijugador con zonas concurridas, estos efectos pueden saturar el hilo de renderizado de Minecraft y provocar caídas de FPS incluso con tarjetas gráficas potentes.

El launcher incluye dos perfiles opcionales y editables en formato JSON dentro de `<game_dir>/optimizer-profiles/` (`~/.local/share/cobbleworld/optimizer-profiles/` en modo instalado o `./data/optimizer-profiles/` en modo portable):

- `equilibrado.json` (Equilibrado)
- `agresivo.json` (Agresivo)

Ninguno de los dos se aplica de forma automática: puedes activarlos manualmente cuando quieras probarlos y compararlos.

## Cómo funcionan los perfiles

- **100 % del lado del cliente:** Todos los cambios afectan únicamente al renderizado local, al audio o al recolector de basura de Java. El comportamiento del servidor no cambia y los modelos y animaciones de los Pokémon de Cobblemon permanecen intactos.
- **Respaldo fresco y restauración limpia:** Cada vez que aplicas un perfil, el launcher guarda una copia actual de los archivos modificados, tus argumentos JVM previos y los mods opcionales del pack que desactiva el perfil en `optimizer-profiles/.backup-original/`. Al cambiar de un perfil a otro restaura primero esa base y, al pulsar **Restaurar originales** (`cobbleworld-linux optimize restore`), borra `.backup-original/` para que tras una actualización del modpack nunca se restauren configuraciones antiguas.
- **Compatible con actualizaciones del modpack:** La sincronización respeta las políticas `keep-edits` y `once` de `pack.json`. Si el modpack no cambió su copia de un archivo, conserva tus ajustes; si una nueva versión del modpack actualiza un archivo `keep-edits`, el launcher respalda tu versión en `.bak` e instala la nueva para que siempre recibas las correcciones oficiales.
- **Solo mods opcionales declarados:** Los perfiles mueven únicamente mods marcados explícitamente como `env.client == "optional"` en `pack.json` (mediante `optional.id`, nunca por prefijo de nombre), sin tocar mods obligatorios ni mods extra del usuario.

## Cómo activar o restaurar perfiles

Cierra Minecraft antes de aplicar, cambiar o restaurar un perfil para que el juego no sobrescriba `options.txt` al cerrarse.

### Desde la interfaz gráfica

1. Abre `cobbleworld-linux`.
2. Ve a **Ajustes y reparación**.
3. En la sección **Perfiles de optimización FPS**, elige `equilibrado` o `agresivo`.
4. Pulsa **Aplicar perfil** para activarlo, **Restaurar originales** para volver a tu configuración inicial o **Abrir carpeta perfiles** para revisar o editar los archivos JSON directamente.

### Desde la terminal (CLI)

```bash
cobbleworld-linux optimize list              # Lista los perfiles disponibles y cuál está activo
cobbleworld-linux optimize apply equilibrado # Aplica el perfil equilibrado
cobbleworld-linux optimize apply agresivo    # Cambia de forma limpia al perfil agresivo
cobbleworld-linux optimize restore           # Restaura configs, mods opcionales y JVM originales
cobbleworld-linux optimize init              # Genera los archivos JSON predeterminados si faltan
```

También puedes pasar la ruta a tu propio archivo JSON personalizado:

```bash
cobbleworld-linux optimize apply /ruta/a/mi-perfil.json
```

---

## Perfil 1: `equilibrado.json` (Equilibrado)

Pensado para estabilizar caídas de FPS (por ejemplo, bajones de 120 a 90 FPS en zonas pobladas, bosques o cerca de agua) manteniendo el aspecto visual muy parecido al original.

### Configuraciones que cambia

| Área | Archivo | Cambios aplicados |
| --- | --- | --- |
| Vídeo de Minecraft | `options.txt` | `particles: 1` (Disminuidas), `biomeBlendRadius: 2` |
| Animaciones de mobs (EMF) | `config/entity_model_features.json` | `animationLODDistance: 10`, `retainDetailOnLowFps: false`, `modelUpdateFrequency: "Slow"` |
| Texturas de mobs (ETF) | `config/entity_texture_features.json` | `textureUpdateFrequency_V2: "Slow"` |
| Ocultación de entidades | `config/entityculling.json` | `tracingDistance: 96`, `solidLeaves: true` |
| Particle Core | `config/particle_core_config.toml` | `asynchronousTicking = true`, `maxParticlesPerSheet = 1500`, `particleRenderDistanceMultiplier = 0.65`, `reduceAllChance = 0.25` y `byTypeReductions` reduciendo humo, humo de hoguera, salpicaduras, lluvia (`0.5`) y micelio/ceniza (`0.75`) |
| Particular | `config/particular-common.toml` | Desactiva efectos duplicados: `cascades`, `waterfallSpray`, `fireflies`, `fallingLeaves`, `chestBubbles`, `barrelBubbles`, `rainRipples` y `waterDripRipples` |
| Subtle Effects | `config/subtle_effects/general.toml`, `entities.toml`, `environment.toml` | `particleRenderDistance = 4`, desactiva hojas en suelo/agua, sube `entityUpdateFrequency = 40`, quita nubes de polvo al correr/caer, Zzz de mobs durmiendo, ondas secundarias de salpicadura, luciérnagas y cascadas grandes/forzadas |
| Particle Rain | `config/particlerain/config.json` | `maxParticleAmount: 350`, `particleDensity: 50`, `particleStormDensity: 80`, `particleDistance: 12` |
| Visuality | `config/visuality.json` | Desactiva `waterCircles`, `shinyArmorEnabled` y `shinyBlocksEnabled` (conserva las partículas de golpe) |
| Sodium | `config/sodium-options.json` | `chunk_builder_threads: 4` (acelera la reconstrucción de chunks al cambiar de dimensión) |
| Luces dinámicas | `config/lambdynlights.toml` | `mode = "fast"`, desactiva luz dinámica en `firefly` y `beam` |
| Sound Physics | `config/sound_physics_remastered/soundphysics.properties` | Reduce la carga de rayos: `environment_evaluation_ray_count=16`, `environment_evaluation_ray_bounces=2`, `max_occlusion_rays=8` |
| ModernFix | `config/modernfix-mixins.properties` | Asegura `mixin.perf.dynamic_resources=true` |
| Xaero's World Map | `config/xaero/world-map/client.cfg` | `max_loaded_regions = 120` (baja desde `300`) |
| Mods opcionales | `mods/` | No desactiva ninguno |
| Recolector de basura JVM | `launcher-settings.json` | Define `extra_jvm_args` como `-XX:+UseZGC -XX:+ZGenerational` |

### Qué esperar de este perfil

- **Aspecto visual:** Los Pokémon, Fresh Animations de cerca, la luz dinámica en mano, las partículas de lluvia y los efectos de golpe se conservan. El cambio visible principal es menos saturación ambiental (sin hojas cayendo duplicadas, menos partículas en cascadas/luciérnagas y animaciones de mobs vanilla más simples a media distancia).
- **Rendimiento:** Tiempos de fotograma más estables en zonas con jugadores, cerca de ríos o cascadas y al abrir el mapa completo (`X`). ZGC generacional en Java 21 también reduce micro-tirones del recolector de basura.

---

## Perfil 2: `agresivo.json` (Agresivo)

Pensado para priorizar la máxima estabilidad de FPS en zonas muy pobladas o equipos con CPU más justa, eliminando animaciones vanilla pesadas, partículas ambientales y raytracing de audio.

### Configuraciones que cambia

| Área | Archivo | Cambios aplicados |
| --- | --- | --- |
| Vídeo de Minecraft | `options.txt` | `particles: 2` (Mínimas), `entityShadows: false`, `entityDistanceScaling: 0.75`, `biomeBlendRadius: 1` |
| Animaciones de mobs (EMF) | `config/entity_model_features.json` | `allowedCEM: "OFF"`, `animationLODDistance: 6`, `retainDetailOnLowFps: false`, `retainDetailOnLargerMobs: false`, `modelUpdateFrequency: "Slow"` |
| Texturas de mobs (ETF) | `config/entity_texture_features.json` | `textureUpdateFrequency_V2: "Never"`, `enableBlinking: false`, `enableEmissiveBlockEntities: false` |
| Animaciones de jugadores | `config/notenoughanimations.json` | Desactiva `enableAnimationSmoothing`, `enableInWorldMapRendering`, `enableLadderAnimation`, `enableEatDrinkAnimation` y `enableCrawlingAnimation` |
| Ocultación de entidades | `config/entityculling.json` | `tracingDistance: 64`, `solidLeaves: true`, `sleepDelay: 5` |
| Particle Core | `config/particle_core_config.toml` | `asynchronousTicking = true`, `maxParticlesPerSheet = 600`, `particleRenderDistanceMultiplier = 0.5`, `reduceAllChance = 0.5`, `reduceDecreasedChance = 0.5` y `byTypeReductions` en `1.0` (ocultas) para humo, salpicaduras, lluvia, micelio, ceniza, esporas y efectos ambientales |
| Particular | `config/particular-common.toml` | Desactiva todos los efectos ambientales (`waterSplash`, `cascades`, `fireflies`, `fallingLeaves`, burbujas, ondas y gotas/salpicaduras de lava) |
| Subtle Effects | `config/subtle_effects/general.toml`, `entities.toml`, `environment.toml` | `particleRenderDistance = 3`, `entityUpdateFrequency = 60`, desactiva ondas de fluidos, hojas, corazones, rastros de slime/magma, Zzz, anillos de poción de NPCs, polvo al moverse, salpicaduras, esporas/polen, luciérnagas y cascadas |
| Particle Rain | `config/particlerain/config.json` | `maxParticleAmount: 100`, `particleDensity: 20`, `particleStormDensity: 35`, `particleDistance: 8` |
| Visuality | `config/visuality.json` | Desactiva todas las partículas del mod |
| Sodium Extra | `config/sodium-extra-options.json` | Desactiva partículas `rain_splash` y la animación de textura `sculk_sensor` |
| Luces dinámicas | `config/lambdynlights.toml` | `mode = "fast"`, desactiva luces dinámicas en `entities`, `firefly`, `beam` y `glowing_effect` |
| Sound Physics | `config/sound_physics_remastered/soundphysics.properties` | `enabled=false` |
| ModernFix | `config/modernfix-mixins.properties` | Asegura `mixin.perf.dynamic_resources=true` |
| Xaero's World Map | `config/xaero/world-map/client.cfg` | `max_loaded_regions = 120` |
| Mods opcionales | `mods/` -> `optional-off/` | Desactiva los IDs opcionales declarados en el pack: `visuality`, `smooth-player-animations`, `3d-skin-layers` y `watut` |
| Recolector de basura JVM | `launcher-settings.json` | Define `extra_jvm_args` como `-XX:+UseZGC -XX:+ZGenerational` |

### Qué esperar de este perfil

- **Aspecto visual:** Los mobs normales de Minecraft vuelven a sus animaciones estándar (Fresh Animations / Fresh Moves se desactivan mediante EMF), los jugadores usan animaciones vanilla sin capas 3D en la skin, se ocultan las sombras circulares bajo las entidades, las entidades lejanas dejan de dibujarse un poco antes (`75 %` de distancia), las partículas ambientales se reducen al mínimo y se desactiva la reverberación acústica. **Los Pokémon de Cobblemon siguen renderizándose y animándose con normalidad.**
- **Rendimiento:** Reducción clara del uso de CPU en el hilo de renderizado cuando hay muchos jugadores, NPCs y mobs cerca. Es la mejor opción si con `equilibrado` sigues notando caídas en zonas muy cargadas del servidor.

---

## Personalizar los perfiles

Ambos archivos en `<game_dir>/optimizer-profiles/` son JSON estándar. Puedes modificar cualquier valor (por ejemplo, dejar activado `Sound Physics` o añadir partículas concretas en `byTypeReductions` de `particle_core_config.toml`) y volver a ejecutar `cobbleworld-linux optimize apply <nombre>`.

Si quieres comprobar dentro del juego qué sigue consumiendo tiempo de fotograma:

- Pulsa **`Shift + F3`** para ver el gráfico circular en tiempo real (`gameRenderer -> level -> entities` frente a `particles` y `terrain`).
- Pulsa **`F3 + L`** para grabar un perfilado de 10 segundos en `<game_dir>/debug/`.

## Modo de poca memoria frente a perfiles de optimización

El launcher también incluye el **Modo de poca memoria** (`cobbleworld-linux config set-low-memory on` o la casilla en **Ajustes > Memoria**), pensado para equipos con **8 GB de RAM o menos** (en esos PCs se activa solo). Antes de iniciar el juego limita `renderDistance` y `simulationDistance` a `5`, desactiva los mods opcionales marcados con `"optional.perf": "heavy"` en `pack.json` (respetando si el jugador los vuelve a activar), activa `mixin.perf.dynamic_resources=true`, limita el mapa de Xaero a `120` regiones cargadas y filtra flags periódicos de G1GC que provocan tirones.

En equipos con 16 GB de RAM o más, conviene mantener el Modo de poca memoria desactivado y usar `equilibrado` o `agresivo` para mejorar la estabilidad de FPS sin bajar la distancia de renderizado a 5 chunks.
