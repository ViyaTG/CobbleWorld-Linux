"""Client-side FPS optimization profiles (equilibrado & agresivo) with safe backup & restore."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import load_settings, save_settings, validate_extra_jvm_args
from .paths import LauncherPaths, safe_join

BACKUP_DIR_NAME = ".backup-original"
ACTIVE_STATE_FILE = ".active-profile.json"


@dataclass
class OptimizerProfileInfo:
    name: str
    title: str
    description: str
    path: Path
    is_active: bool = False


DEFAULT_PROFILES: dict[str, dict[str, Any]] = {
    "equilibrado": {
        "name": "equilibrado",
        "title": "Equilibrado (120 FPS estables)",
        "description": (
            "Mantiene intactos los Pokémon y la estética bonita, pero elimina partículas duplicadas "
            "(Particular / Subtle Effects / Visuality), baja la distancia LOD de animaciones vanilla (EMF/ETF), "
            "activa Particle Core asíncrono, pasa LambDynamicLights a fast, recorta rayos de Sound Physics, "
            "limita el mapa Xaero a 120 regiones y activa ZGC generacional en Java 21."
        ),
        "launcher": {
            "extra_jvm_args": "-XX:+UseZGC -XX:+ZGenerational",
        },
        "optional_mods": {
            "disable_prefixes": [],
        },
        "options_txt": {
            "particles": "1",
            "biomeBlendRadius": "2",
        },
        "json_patches": {
            "config/entity_model_features.json": {
                "animationLODDistance": 10,
                "retainDetailOnLowFps": False,
                "modelUpdateFrequency": "Slow",
            },
            "config/entity_texture_features.json": {
                "textureUpdateFrequency_V2": "Slow",
            },
            "config/entityculling.json": {
                "tracingDistance": 96,
                "solidLeaves": True,
            },
            "config/particlerain/config.json": {
                "perf": {
                    "maxParticleAmount": 350,
                    "particleDensity": 50,
                    "particleStormDensity": 80,
                    "particleDistance": 12,
                },
            },
            "config/visuality.json": {
                "waterCircles": {
                    "enabled": False,
                },
                "shinyArmorEnabled": False,
                "shinyBlocksEnabled": False,
            },
        },
        "toml_patches": {
            "config/particle_core_config.toml": {
                "": {
                    "maxParticlesPerSheet": 1500,
                    "particleRenderDistanceMultiplier": 0.65,
                    "asynchronousTicking": True,
                    "reduceAllChance": 0.25,
                    "byTypeReductions": {
                        "minecraft:smoke": 0.5,
                        "minecraft:large_smoke": 0.5,
                        "minecraft:campfire_cosy_smoke": 0.5,
                        "minecraft:splash": 0.5,
                        "minecraft:rain": 0.5,
                        "minecraft:mycelium": 0.75,
                        "minecraft:ash": 0.75,
                        "minecraft:white_ash": 0.75,
                    },
                },
            },
            "config/particular-common.toml": {
                "general.enabledEffects": {
                    "cascades": False,
                    "waterfallSpray": False,
                    "fireflies": False,
                    "fallingLeaves": False,
                    "chestBubbles": False,
                    "barrelBubbles": False,
                    "rainRipples": False,
                    "waterDripRipples": False,
                },
            },
            "config/subtle_effects/general.toml": {
                "": {
                    "particleRenderDistance": 4,
                    "leavesLandOnGround": False,
                    "leavesLandOnWater": False,
                    "leavesLandingOnWaterRipples": False,
                },
            },
            "config/subtle_effects/entities.toml": {
                "": {
                    "entityUpdateFrequency": 40,
                },
                "dustClouds": {
                    "playerRunning": False,
                    "mobRunning": False,
                    "mobFell": False,
                },
                "sleeping": {
                    "villagersHaveSleepingZs": False,
                    "otherMobsHaveSleepingZs": False,
                },
                "splashes": {
                    "secondarySplash": False,
                    "secondarySplashRipples": False,
                },
            },
            "config/subtle_effects/environment.toml": {
                "fireflies": {
                    "firefliesEnabled": False,
                },
                "waterfalls": {
                    "largeWaterfallsEnabled": False,
                    "forceSpawnMediumWaterfallParticles": False,
                    "forceSpawnLargeWaterfallParticles": False,
                },
            },
            "config/lambdynlights.toml": {
                "": {
                    "mode": "fast",
                },
                "light_sources": {
                    "firefly": False,
                    "beam": False,
                },
            },
        },
        "properties_patches": {
            "config/sound_physics_remastered/soundphysics.properties": {
                "environment_evaluation_ray_count": "16",
                "environment_evaluation_ray_bounces": "2",
                "max_occlusion_rays": "8",
            },
            "config/modernfix-mixins.properties": {
                "mixin.perf.dynamic_resources": "true",
            },
        },
        "spaced_kv_patches": {
            "config/xaero/world-map/client.cfg": {
                "max_loaded_regions": "120",
            },
        },
    },
    "agresivo": {
        "name": "agresivo",
        "title": "Agresivo (máxima estabilidad / 120 FPS planos)",
        "description": (
            "Prioriza estabilidad total de FPS en zonas con muchos jugadores/mobs (100% cliente, el servidor "
            "no cambia y los Pokémon de Cobblemon siguen funcionando normal): desactiva animaciones CEM vanilla "
            "(Fresh Animations/Moves), recorta partículas ambientales al mínimo, apaga Sound Physics, desactiva "
            "mods opcionales cosméticos pesados (Visuality, SmoothPlayerAnimations, 3D Skin Layers, Watut), "
            "quita sombras de entidades, reduce distancia de entidades al 75% y activa ZGC generacional."
        ),
        "launcher": {
            "extra_jvm_args": "-XX:+UseZGC -XX:+ZGenerational",
        },
        "optional_mods": {
            "disable_prefixes": [
                "visuality",
                "SmoothPlayerAnimations",
                "skinlayers3d",
                "watut",
            ],
        },
        "options_txt": {
            "particles": "2",
            "entityShadows": "false",
            "entityDistanceScaling": "0.75",
            "biomeBlendRadius": "1",
        },
        "json_patches": {
            "config/entity_model_features.json": {
                "allowedCEM": "OFF",
                "animationLODDistance": 6,
                "retainDetailOnLowFps": False,
                "retainDetailOnLargerMobs": False,
                "modelUpdateFrequency": "Slow",
            },
            "config/entity_texture_features.json": {
                "textureUpdateFrequency_V2": "Never",
                "enableBlinking": False,
                "enableEmissiveBlockEntities": False,
            },
            "config/notenoughanimations.json": {
                "enableAnimationSmoothing": False,
                "enableInWorldMapRendering": False,
                "enableLadderAnimation": False,
                "enableEatDrinkAnimation": False,
                "enableCrawlingAnimation": False,
            },
            "config/entityculling.json": {
                "tracingDistance": 64,
                "solidLeaves": True,
                "sleepDelay": 5,
            },
            "config/particlerain/config.json": {
                "perf": {
                    "maxParticleAmount": 100,
                    "particleDensity": 20,
                    "particleStormDensity": 35,
                    "particleDistance": 8,
                },
            },
            "config/visuality.json": {
                "slimeEnabled": False,
                "chargeEnabled": False,
                "sparkleEnabled": False,
                "soulEnabled": False,
                "hitParticlesEnabled": False,
                "shinyArmorEnabled": False,
                "shinyBlocksEnabled": False,
                "waterCircles": {
                    "enabled": False,
                },
            },
            "config/sodium-extra-options.json": {
                "animation_settings": {
                    "sculk_sensor": False,
                },
                "particle_settings": {
                    "rain_splash": False,
                },
            },
        },
        "toml_patches": {
            "config/particle_core_config.toml": {
                "": {
                    "maxParticlesPerSheet": 600,
                    "particleRenderDistanceMultiplier": 0.5,
                    "asynchronousTicking": True,
                    "reduceAllChance": 0.5,
                    "reduceDecreasedChance": 0.5,
                    "byTypeReductions": {
                        "minecraft:smoke": 1.0,
                        "minecraft:large_smoke": 1.0,
                        "minecraft:campfire_cosy_smoke": 1.0,
                        "minecraft:splash": 1.0,
                        "minecraft:rain": 1.0,
                        "minecraft:mycelium": 1.0,
                        "minecraft:ash": 1.0,
                        "minecraft:white_ash": 1.0,
                        "minecraft:crimson_spore": 1.0,
                        "minecraft:warped_spore": 1.0,
                        "minecraft:spore_blossom_air": 1.0,
                        "minecraft:ambient_entity_effect": 1.0,
                    },
                },
            },
            "config/particular-common.toml": {
                "general.enabledEffects": {
                    "waterSplash": False,
                    "cascades": False,
                    "waterfallSpray": False,
                    "fireflies": False,
                    "fallingLeaves": False,
                    "caveDust": False,
                    "chestBubbles": False,
                    "soulSandBubbles": False,
                    "barrelBubbles": False,
                    "poppingBubbles": False,
                    "rainRipples": False,
                    "waterDripRipples": False,
                    "emissiveLavaDrips": False,
                    "lavaSplash": False,
                },
            },
            "config/subtle_effects/general.toml": {
                "": {
                    "particleRenderDistance": 3,
                    "dropLandInFluidRipples": False,
                    "growingHearts": False,
                    "poppingHearts": False,
                    "poppingBubbles": False,
                    "leavesLandOnGround": False,
                    "leavesLandOnWater": False,
                    "leavesLandingOnWaterRipples": False,
                },
            },
            "config/subtle_effects/entities.toml": {
                "": {
                    "entityUpdateFrequency": 60,
                    "slimeTrails": False,
                    "magmaCubeTrails": False,
                    "underwaterEntityPoofBubbles": False,
                },
                "sleeping": {
                    "playersHaveSleepingZs": False,
                    "villagersHaveSleepingZs": False,
                    "foxesHaveSleepingZs": False,
                    "batsHaveSleepingZs": False,
                    "catsHaveSleepingZs": False,
                    "otherMobsHaveSleepingZs": False,
                },
                "humanoids": {
                    "NPCsHavePotionRings": False,
                },
                "dustClouds": {
                    "playerFell": False,
                    "mobFell": False,
                    "playerRunning": False,
                    "mobRunning": False,
                },
                "splashes": {
                    "splashEffects": False,
                    "splashRipples": False,
                    "splashDroplets": False,
                    "secondarySplash": False,
                    "secondarySplashRipples": False,
                },
            },
            "config/subtle_effects/environment.toml": {
                "biomes": {
                    "mushroomSporeDensity": 0.0,
                    "pollenDensity": 0.0,
                    "sculkDustDensity": 0.0,
                },
                "fireflies": {
                    "firefliesEnabled": False,
                },
                "waterfalls": {
                    "waterfallsEnabled": False,
                    "smallWaterfallsEnabled": False,
                    "largeWaterfallsEnabled": False,
                    "forceSpawnMediumWaterfallParticles": False,
                    "forceSpawnLargeWaterfallParticles": False,
                },
            },
            "config/lambdynlights.toml": {
                "": {
                    "mode": "fast",
                },
                "light_sources": {
                    "entities": False,
                    "firefly": False,
                    "beam": False,
                    "glowing_effect": False,
                },
            },
        },
        "properties_patches": {
            "config/sound_physics_remastered/soundphysics.properties": {
                "enabled": "false",
            },
            "config/modernfix-mixins.properties": {
                "mixin.perf.dynamic_resources": "true",
            },
        },
        "spaced_kv_patches": {
            "config/xaero/world-map/client.cfg": {
                "max_loaded_regions": "120",
            },
        },
    },
}


def ensure_default_profiles(paths: LauncherPaths, overwrite: bool = False) -> list[Path]:
    """Create default editable JSON optimization profiles in optimizer-profiles/."""
    paths.optimizer_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, data in DEFAULT_PROFILES.items():
        p = paths.optimizer_dir / f"{name}.json"
        if overwrite or not p.is_file():
            p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            written.append(p)
    return written


def get_active_profile_name(paths: LauncherPaths) -> str | None:
    state_file = paths.optimizer_dir / ACTIVE_STATE_FILE
    if not state_file.is_file():
        return None
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        name = data.get("active_profile")
        return str(name) if name else None
    except Exception:
        return None


def list_profiles(paths: LauncherPaths) -> list[OptimizerProfileInfo]:
    """Ensure defaults exist and list all available JSON profiles in optimizer-profiles/."""
    ensure_default_profiles(paths, overwrite=False)
    active = get_active_profile_name(paths)
    results: list[OptimizerProfileInfo] = []
    for p in sorted(paths.optimizer_dir.glob("*.json")):
        if p.name.startswith("."):
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name") or p.stem)
            title = str(raw.get("title") or name)
            desc = str(raw.get("description") or "")
            results.append(
                OptimizerProfileInfo(
                    name=name,
                    title=title,
                    description=desc,
                    path=p,
                    is_active=(name == active or p.stem == active),
                )
            )
        except Exception:
            continue
    return results


def _resolve_profile_path(paths: LauncherPaths, profile_name_or_path: str) -> Path:
    ensure_default_profiles(paths, overwrite=False)
    cand = Path(profile_name_or_path)
    if cand.is_file():
        return cand.resolve()
    stem = profile_name_or_path[:-5] if profile_name_or_path.endswith(".json") else profile_name_or_path
    target = paths.optimizer_dir / f"{stem}.json"
    if target.is_file():
        return target
    raise FileNotFoundError(
        f"No se encontró el perfil '{profile_name_or_path}' en {paths.optimizer_dir}. "
        f"Perfiles disponibles: {', '.join(p.name for p in list_profiles(paths))}"
    )


def _collect_managed_files(profile: dict[str, Any]) -> list[str]:
    rels: set[str] = set()
    if profile.get("options_txt"):
        rels.add("options.txt")
    for section in ("json_patches", "toml_patches", "properties_patches", "spaced_kv_patches"):
        mapping = profile.get(section)
        if isinstance(mapping, dict):
            rels.update(str(k).replace("\\", "/") for k in mapping.keys())
    return sorted(rels)


def _backup_dir(paths: LauncherPaths) -> Path:
    return paths.optimizer_dir / BACKUP_DIR_NAME


def _ensure_backup_for_files(paths: LauncherPaths, rel_paths: list[str]) -> None:
    """Snapshot original files, launcher JVM args, and optional mod state before first modification."""
    bdir = _backup_dir(paths)
    bdir.mkdir(parents=True, exist_ok=True)
    meta_file = bdir / "backup-meta.json"
    if meta_file.is_file():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    else:
        settings = load_settings(paths.config_file)
        active_mods = sorted(p.name for p in paths.mods_dir.glob("*.jar")) if paths.mods_dir.is_dir() else []
        parked_mods = sorted(p.name for p in paths.optional_off_dir.glob("*.jar")) if paths.optional_off_dir.is_dir() else []
        meta = {
            "extra_jvm_args": settings.extra_jvm_args,
            "active_mods": active_mods,
            "parked_mods": parked_mods,
            "files": {},
        }

    files_meta: dict[str, str] = meta.setdefault("files", {})
    for rel in rel_paths:
        if rel in files_meta:
            continue
        src = safe_join(paths.game_dir, rel)
        if src.is_file():
            dst = safe_join(bdir / "game", rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            files_meta[rel] = "copied"
        else:
            files_meta[rel] = "absent"

    meta_file.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def restore_original_configs(paths: LauncherPaths) -> list[str]:
    """Restore all files, JVM args, and optional mods from the pre-optimization backup."""
    bdir = _backup_dir(paths)
    meta_file = bdir / "backup-meta.json"
    if not meta_file.is_file():
        return ["No hay respaldo previo de optimización (ya estás en la configuración original)."]

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    changes: list[str] = []

    # 1. Restore game/config files
    for rel, state in sorted((meta.get("files") or {}).items()):
        dest = safe_join(paths.game_dir, rel)
        if state == "copied":
            src = safe_join(bdir / "game", rel)
            if src.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                changes.append(f"Restaurado {rel}")
        elif state == "absent" and dest.is_file():
            dest.unlink()
            changes.append(f"Eliminado {rel} (no existía antes)")

    # 2. Restore launcher extra_jvm_args
    settings = load_settings(paths.config_file)
    orig_jvm = str(meta.get("extra_jvm_args", ""))
    if settings.extra_jvm_args != orig_jvm:
        settings.extra_jvm_args = orig_jvm
        save_settings(paths.config_file, settings)
        changes.append(f"JVM args restaurados: {orig_jvm!r}")

    # 3. Restore optional mods that were moved by a profile
    orig_active = set(meta.get("active_mods") or [])
    orig_parked = set(meta.get("parked_mods") or [])
    paths.mods_dir.mkdir(parents=True, exist_ok=True)
    paths.optional_off_dir.mkdir(parents=True, exist_ok=True)
    for fname in sorted(orig_active):
        active_p = paths.mods_dir / fname
        parked_p = paths.optional_off_dir / fname
        if not active_p.is_file() and parked_p.is_file():
            shutil.move(str(parked_p), str(active_p))
            changes.append(f"Mod reactivado: {fname}")
    for fname in sorted(orig_parked):
        active_p = paths.mods_dir / fname
        parked_p = paths.optional_off_dir / fname
        if active_p.is_file() and not parked_p.is_file():
            shutil.move(str(active_p), str(parked_p))
            changes.append(f"Mod devuelto a optional-off/: {fname}")

    state_file = paths.optimizer_dir / ACTIVE_STATE_FILE
    state_file.unlink(missing_ok=True)
    return changes


def _deep_merge_dict(base: dict, patch: dict) -> dict:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge_dict(base[k], v)
        else:
            base[k] = v
    return base


def _patch_json_file(path: Path, patch: dict[str, Any]) -> bool:
    if not path.is_file():
        return False
    raw_text = path.read_text(encoding="utf-8", errors="replace")
    # Handle trailing commas that EMF/ETF sometimes emit in JSON
    cleaned = re.sub(r",\s*([}\]])", r"\1", raw_text)
    data = json.loads(cleaned)
    _deep_merge_dict(data, patch)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def _format_toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, str):
        escaped = val.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(val, list):
        return "[" + ", ".join(_format_toml_value(x) for x in val) + "]"
    if isinstance(val, dict):
        if not val:
            return "{ }"
        parts = []
        for k, v in val.items():
            k_esc = str(k).replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'"{k_esc}" = {_format_toml_value(v)}')
        return "{ " + ", ".join(parts) + " }"
    raise TypeError(f"Tipo TOML no soportado: {type(val)}")


def _patch_toml_file(path: Path, sections_patch: dict[str, dict[str, Any]]) -> bool:
    """Patch TOML keys inside specific [section] headers while preserving comments and formatting."""
    if not path.is_file():
        return False
    raw = path.read_text(encoding="utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()

    sec_re = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
    kv_re = re.compile(r"^(\s*)([A-Za-z0-9_.-]+)(\s*=\s*)(.*)$")

    remaining: dict[str, dict[str, Any]] = {
        sec: dict(vals) for sec, vals in sections_patch.items() if isinstance(vals, dict)
    }

    current_sec = ""
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        ms = sec_re.match(ln)
        if ms:
            # Before leaving previous section, append any remaining keys for it
            if current_sec in remaining and remaining[current_sec]:
                for rk, rv in list(remaining[current_sec].items()):
                    out.append(f"{rk} = {_format_toml_value(rv)}")
                remaining[current_sec].clear()
            current_sec = ms.group(1).strip()
            out.append(ln)
            i += 1
            continue

        mk = kv_re.match(ln)
        if mk and current_sec in remaining and mk.group(2) in remaining[current_sec]:
            indent, key, eq_part, rest = mk.group(1), mk.group(2), mk.group(3), mk.group(4)
            new_val = remaining[current_sec].pop(key)
            out.append(f"{indent}{key} = {_format_toml_value(new_val)}")
            # Skip continuation lines if original value was a multiline array/inline-table
            rest_strip = rest.split("#", 1)[0].strip()
            open_b = rest_strip.count("[") - rest_strip.count("]")
            open_c = rest_strip.count("{") - rest_strip.count("}")
            i += 1
            while i < len(lines) and (open_b > 0 or open_c > 0):
                nxt = lines[i].split("#", 1)[0]
                open_b += nxt.count("[") - nxt.count("]")
                open_c += nxt.count("{") - nxt.count("}")
                i += 1
            continue

        out.append(ln)
        i += 1

    # Flush remaining keys for current section or missing sections
    if current_sec in remaining and remaining[current_sec]:
        for rk, rv in list(remaining[current_sec].items()):
            out.append(f"{rk} = {_format_toml_value(rv)}")
        remaining[current_sec].clear()

    for sec, vals in remaining.items():
        if not vals:
            continue
        if sec:
            out.append("")
            out.append(f"[{sec}]")
        for rk, rv in vals.items():
            out.append(f"{rk} = {_format_toml_value(rv)}")

    path.write_text(newline.join(out) + newline, encoding="utf-8")
    return True


def _patch_kv_file(path: Path, updates: dict[str, str], sep: str) -> bool:
    if not path.is_file():
        return False
    raw = path.read_text(encoding="utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()
    remaining = dict(updates)
    out: list[str] = []
    for ln in lines:
        replaced = False
        stripped = ln.strip()
        if not stripped.startswith("#"):
            for k in list(remaining.keys()):
                if sep == ":":
                    if ln.startswith(f"{k}:"):
                        out.append(f"{k}:{remaining.pop(k)}")
                        replaced = True
                        break
                elif sep == "=":
                    if stripped.startswith(f"{k}="):
                        out.append(f"{k}={remaining.pop(k)}")
                        replaced = True
                        break
                elif sep == " = ":
                    if re.match(rf"^\s*{re.escape(k)}\s*=", ln):
                        out.append(f"{k} = {remaining.pop(k)}")
                        replaced = True
                        break
        if not replaced:
            out.append(ln)
    for k, v in remaining.items():
        out.append(f"{k}{sep}{v}")
    path.write_text(newline.join(out) + newline, encoding="utf-8")
    return True


def apply_profile(paths: LauncherPaths, profile_name_or_path: str) -> list[str]:
    """Safely switch to a chosen optimization profile (restoring original baseline first)."""
    profile_path = _resolve_profile_path(paths, profile_name_or_path)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if not isinstance(profile, dict):
        raise ValueError(f"Perfil inválido: {profile_path}")

    # Collect all files touched by ANY default profile + this profile so backup is complete
    all_files = set(_collect_managed_files(profile))
    for def_prof in DEFAULT_PROFILES.values():
        all_files.update(_collect_managed_files(def_prof))
    _ensure_backup_for_files(paths, sorted(all_files))

    # Restore clean baseline first so switching between profiles never mixes leftovers
    if get_active_profile_name(paths) is not None:
        restore_original_configs(paths)

    applied: list[str] = []

    # 1. options.txt
    opts = profile.get("options_txt")
    if isinstance(opts, dict) and opts:
        if _patch_kv_file(paths.game_dir / "options.txt", {k: str(v) for k, v in opts.items()}, sep=":"):
            applied.append(f"options.txt ({len(opts)} ajustes)")

    # 2. JSON configs
    for rel, patch in (profile.get("json_patches") or {}).items():
        target = safe_join(paths.game_dir, rel)
        if _patch_json_file(target, patch):
            applied.append(rel)

    # 3. TOML configs
    for rel, sec_patch in (profile.get("toml_patches") or {}).items():
        target = safe_join(paths.game_dir, rel)
        if _patch_toml_file(target, sec_patch):
            applied.append(rel)

    # 4. .properties configs (key=value)
    for rel, kv in (profile.get("properties_patches") or {}).items():
        target = safe_join(paths.game_dir, rel)
        if _patch_kv_file(target, {k: str(v) for k, v in kv.items()}, sep="="):
            applied.append(rel)

    # 5. Spaced key = value configs (e.g. Xaero client.cfg)
    for rel, kv in (profile.get("spaced_kv_patches") or {}).items():
        target = safe_join(paths.game_dir, rel)
        if _patch_kv_file(target, {k: str(v) for k, v in kv.items()}, sep=" = "):
            applied.append(rel)

    # 6. Optional mods to park in optional-off/
    disable_prefixes = (profile.get("optional_mods") or {}).get("disable_prefixes") or []
    if disable_prefixes and paths.mods_dir.is_dir():
        paths.optional_off_dir.mkdir(parents=True, exist_ok=True)
        for jar in sorted(paths.mods_dir.glob("*.jar")):
            low = jar.name.lower()
            if any(low.startswith(str(pref).lower()) for pref in disable_prefixes):
                dst = paths.optional_off_dir / jar.name
                if dst.exists():
                    dst.unlink()
                shutil.move(str(jar), str(dst))
                applied.append(f"Mod opcional desactivado: {jar.name}")

    # 7. Launcher JVM args (validated against security whitelist)
    launcher_cfg = profile.get("launcher") or {}
    if "extra_jvm_args" in launcher_cfg:
        jvm_str = str(launcher_cfg["extra_jvm_args"]).strip()
        validate_extra_jvm_args(jvm_str)
        settings = load_settings(paths.config_file)
        settings.extra_jvm_args = jvm_str
        save_settings(paths.config_file, settings)
        applied.append(f"JVM args: {jvm_str or '(predeterminado)'}")

    state_file = paths.optimizer_dir / ACTIVE_STATE_FILE
    prof_name = str(profile.get("name") or profile_path.stem)
    state_file.write_text(
        json.dumps({"active_profile": prof_name, "path": str(profile_path)}, indent=2) + "\n",
        encoding="utf-8",
    )
    return applied
