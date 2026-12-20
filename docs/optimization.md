# FPS Optimization Profiles

*Read this in [Spanish](optimization.es.md).*

CobbleWorld includes several client-side visual mods (custom vanilla mob animations, dynamic lighting, acoustic reverb, and multiple overlapping particle systems). On multiplayer servers with crowded areas, these effects can bottleneck the Minecraft render thread and cause frame rate drops even on capable GPUs.

The launcher includes two optional, editable optimization profiles stored as JSON files inside `<game_dir>/optimizer-profiles/` (`~/.local/share/cobbleworld/optimizer-profiles/` in installed mode, or `./data/optimizer-profiles/` in portable mode):

- `equilibrado.json` (Balanced)
- `agresivo.json` (Aggressive)

Neither profile is applied automatically. You activate them manually when you want to test or compare them.

## How profiles work

- **Client-side only:** Every change affects local rendering, audio, or JVM garbage collection. Server behavior is unchanged, and Cobblemon Pokémon models and animations are left intact.
- **Fresh backup and clean restore:** Each time you apply a profile, the launcher snapshots the current on-disk files, extra JVM arguments, and any pack-declared optional mods the profile disables in `optimizer-profiles/.backup-original/`. Switching directly from one profile to another restores that baseline first, and running **Restaurar originales** (`cobbleworld-linux optimize restore`) deletes `.backup-original/` so future modpack updates are never rolled back to older configs.
- **Preserved across modpack updates:** Modpack synchronization respects `keep-edits` and `once` file policies from `pack.json`. Local edits are preserved whenever the pack's own copy hasn't changed; if a modpack update ships a newer version of a `keep-edits` config, the launcher backs up your edited copy to `.bak` and installs the updated config so official fixes always reach you.
- **Strict optional-mod matching:** Profiles only disable mods explicitly marked as `env.client == "optional"` in `pack.json` (matched by `optional.id`, never by filename prefix), leaving required and user-added mods untouched.

## Using profiles

Close Minecraft before applying, switching, or restoring a profile so the game does not overwrite `options.txt` on exit.

### From the desktop GUI

1. Open `cobbleworld-linux`.
2. Go to **Ajustes y reparación** (*Settings and repair*).
3. In the **Perfiles de optimización FPS** card, select `equilibrado` or `agresivo`.
4. Click **Aplicar perfil** to apply it, **Restaurar originales** to revert everything to your original setup, or **Abrir carpeta perfiles** to inspect or edit the JSON files directly.

### From the CLI

```bash
cobbleworld-linux optimize list              # List available profiles and active status
cobbleworld-linux optimize apply equilibrado # Apply the balanced profile
cobbleworld-linux optimize apply agresivo    # Switch cleanly to the aggressive profile
cobbleworld-linux optimize restore           # Restore original configs, mods, and JVM args
cobbleworld-linux optimize init              # Create default JSON files if missing
```

You can also pass a path to your own custom JSON file:

```bash
cobbleworld-linux optimize apply /path/to/custom-profile.json
```

---

## Profile 1: `equilibrado.json` (Balanced)

Designed to smooth out frame drops (for example, dipping from 120 FPS down to 90 FPS in hubs or near water/forests) while keeping the game visually close to default.

### What it changes

| Area | File | Changes applied |
| --- | --- | --- |
| Minecraft video | `options.txt` | `particles: 1` (Decreased), `biomeBlendRadius: 2` |
| Mob animations (EMF) | `config/entity_model_features.json` | `animationLODDistance: 10`, `retainDetailOnLowFps: false`, `modelUpdateFrequency: "Slow"` |
| Mob textures (ETF) | `config/entity_texture_features.json` | `textureUpdateFrequency_V2: "Slow"` |
| Entity culling | `config/entityculling.json` | `tracingDistance: 96`, `solidLeaves: true` |
| Particle Core | `config/particle_core_config.toml` | `asynchronousTicking = true`, `maxParticlesPerSheet = 1500`, `particleRenderDistanceMultiplier = 0.65`, `reduceAllChance = 0.25`, and `byTypeReductions` reducing smoke, campfire smoke, splash, rain (`0.5`), and mycelium/ash (`0.75`) |
| Particular | `config/particular-common.toml` | Disables duplicate `cascades`, `waterfallSpray`, `fireflies`, `fallingLeaves`, `chestBubbles`, `barrelBubbles`, `rainRipples`, and `waterDripRipples` |
| Subtle Effects | `config/subtle_effects/general.toml`, `entities.toml`, `environment.toml` | `particleRenderDistance = 4`, disables ground/water leaf effects, sets `entityUpdateFrequency = 40`, disables running/fall dust clouds, mob sleeping Zs, secondary splash ripples, fireflies, and large/forced waterfall particles |
| Particle Rain | `config/particlerain/config.json` | `maxParticleAmount: 350`, `particleDensity: 50`, `particleStormDensity: 80`, `particleDistance: 12` |
| Visuality | `config/visuality.json` | Disables `waterCircles`, `shinyArmorEnabled`, and `shinyBlocksEnabled` (keeps hit particles) |
| Sodium | `config/sodium-options.json` | `chunk_builder_threads: 4` (faster chunk rebuilds on dimension switches) |
| Dynamic lights | `config/lambdynlights.toml` | `mode = "fast"`, disables `firefly` and `beam` light sources |
| Sound Physics | `config/sound_physics_remastered/soundphysics.properties` | Cuts raytracing load: `environment_evaluation_ray_count=16`, `environment_evaluation_ray_bounces=2`, `max_occlusion_rays=8` |
| ModernFix | `config/modernfix-mixins.properties` | Ensures `mixin.perf.dynamic_resources=true` |
| Xaero's World Map | `config/xaero/world-map/client.cfg` | `max_loaded_regions = 120` (down from `300`) |
| Optional mods | `mods/` | None disabled |
| JVM garbage collector | `launcher-settings.json` | Sets `extra_jvm_args` to `-XX:+UseZGC -XX:+ZGenerational` |

### What to expect

- **Visuals:** Pokémon, Fresh Animations up close, dynamic hand lighting, rain particles, and combat hit effects remain visible. The main visible difference is less ambient clutter (no duplicate falling leaves, fewer waterfall/firefly particles, and simpler distant vanilla mob animations).
- **Performance:** Noticeably steadier frame pacing in multiplayer hubs, near rivers/waterfalls, and when opening the full-screen world map (`X`). Generational ZGC also reduces garbage collection micro-stutters on Java 21.

---

## Profile 2: `agresivo.json` (Aggressive)

Designed to maximize frame stability in crowded areas or on tighter CPU budgets by stripping out heavy client-side animations, ambient particles, and audio raytracing.

### What it changes

| Area | File | Changes applied |
| --- | --- | --- |
| Minecraft video | `options.txt` | `particles: 2` (Minimal), `entityShadows: false`, `entityDistanceScaling: 0.75`, `biomeBlendRadius: 1` |
| Mob animations (EMF) | `config/entity_model_features.json` | `allowedCEM: "OFF"`, `animationLODDistance: 6`, `retainDetailOnLowFps: false`, `retainDetailOnLargerMobs: false`, `modelUpdateFrequency: "Slow"` |
| Mob textures (ETF) | `config/entity_texture_features.json` | `textureUpdateFrequency_V2: "Never"`, `enableBlinking: false`, `enableEmissiveBlockEntities: false` |
| Player animations | `config/notenoughanimations.json` | Disables `enableAnimationSmoothing`, `enableInWorldMapRendering`, `enableLadderAnimation`, `enableEatDrinkAnimation`, and `enableCrawlingAnimation` |
| Entity culling | `config/entityculling.json` | `tracingDistance: 64`, `solidLeaves: true`, `sleepDelay: 5` |
| Particle Core | `config/particle_core_config.toml` | `asynchronousTicking = true`, `maxParticlesPerSheet = 600`, `particleRenderDistanceMultiplier = 0.5`, `reduceAllChance = 0.5`, `reduceDecreasedChance = 0.5`, and `byTypeReductions` set to `1.0` (hidden) for smoke, splash, rain, mycelium, ash, spores, and ambient entity effects |
| Particular | `config/particular-common.toml` | Disables all ambient effects (`waterSplash`, `cascades`, `fireflies`, `fallingLeaves`, bubbles, ripples, lava drips/splashes) |
| Subtle Effects | `config/subtle_effects/general.toml`, `entities.toml`, `environment.toml` | `particleRenderDistance = 3`, `entityUpdateFrequency = 60`, disables fluid ripples, leaf effects, hearts, slime/magma trails, sleeping Zs, NPC potion rings, dust clouds, splashes, biome spores/pollen, fireflies, and waterfalls |
| Particle Rain | `config/particlerain/config.json` | `maxParticleAmount: 100`, `particleDensity: 20`, `particleStormDensity: 35`, `particleDistance: 8` |
| Visuality | `config/visuality.json` | Disables all particle effects |
| Sodium Extra | `config/sodium-extra-options.json` | Disables `rain_splash` particles and `sculk_sensor` texture animation |
| Dynamic lights | `config/lambdynlights.toml` | `mode = "fast"`, disables `entities`, `firefly`, `beam`, and `glowing_effect` dynamic lights |
| Sound Physics | `config/sound_physics_remastered/soundphysics.properties` | `enabled=false` |
| ModernFix | `config/modernfix-mixins.properties` | Ensures `mixin.perf.dynamic_resources=true` |
| Xaero's World Map | `config/xaero/world-map/client.cfg` | `max_loaded_regions = 120` |
| Optional mods | `mods/` -> `optional-off/` | Parks pack-declared optional IDs `visuality`, `smooth-player-animations`, `3d-skin-layers`, and `watut` |
| JVM garbage collector | `launcher-settings.json` | Sets `extra_jvm_args` to `-XX:+UseZGC -XX:+ZGenerational` |

### What to expect

- **Visuals:** Vanilla Minecraft mobs fall back to standard animations (Fresh Animations / Fresh Moves are turned off via EMF), player models use standard animations without 3D skin layers, entity ground shadows are off, distant entities disappear slightly earlier (`75%` distance), ambient particles are minimal, and cave/room reverb is off. **Cobblemon Pokémon continue rendering and animating normally.**
- **Performance:** Significantly lower CPU usage on the render thread when surrounded by many players, NPCs, and mobs. Best choice if `equilibrado` still drops frames in busy server areas.

---

## Customizing profiles

Both files in `<game_dir>/optimizer-profiles/` are plain JSON. You can edit any value (for example, keeping `Sound Physics` enabled or adjusting `byTypeReductions` in `particle_core_config.toml` to hide specific particle IDs) and re-run `cobbleworld-linux optimize apply <name>` to apply your changes.

If you want to verify what is still using frame time in-game:

- Press **`Shift + F3`** to watch the real-time render pie chart (`gameRenderer -> level -> entities` vs. `particles` vs. `terrain`).
- Press **`F3 + L`** for a 10-second profiling snapshot saved under `<game_dir>/debug/`.

## Low Memory Mode vs. Optimization Profiles

The launcher also provides **Low Memory Mode** (`cobbleworld-linux config set-low-memory on`, or the checkbox under **Settings > Memory**), which targets systems with **8 GB of RAM or less** (enabled automatically on those machines). Before launch, it caps `renderDistance` and `simulationDistance` to `5`, disables optional mods marked `"optional.perf": "heavy"` in `pack.json` (respecting if the player later re-enables them), enables ModernFix dynamic resources, caps Xaero's World Map at `120` loaded regions, and strips periodic G1 heap-shrinking flags.

On systems with 16 GB of RAM or more, leave Low Memory Mode off and use `equilibrado` or `agresivo` to tune CPU and frame stability without shrinking render distance to 5 chunks.
