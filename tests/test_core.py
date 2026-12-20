"""Unit and offline integration tests for CobbleWorld-Linux (no real credentials used)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

LAUNCHER_DIR = Path(__file__).resolve().parents[1] / "launcher"
sys.path.insert(0, str(LAUNCHER_DIR))

from cobbleworld_linux.auth import make_offline_account
from cobbleworld_linux.config import (
    LauncherSettings,
    load_settings,
    save_settings,
    validate_extra_jvm_args,
)
from cobbleworld_linux.constants import (
    BLOCKED_JAVA_ENV_VARS,
    EXPECTED_LAUNCHER_TRUSTED_COMMENT,
    EXPECTED_NEWS_TRUSTED_COMMENT,
    MINISIGN_PUBLIC_KEYS,
)
from cobbleworld_linux.crypto import verify_minisign
from cobbleworld_linux.gpu import GpuEnvironmentInfo, apply_gpu_env
from cobbleworld_linux.installer_core import _is_linux_rule_allowed, maven_coordinate_to_relpath, sync_modpack
from cobbleworld_linux.java_runtime import JavaInfo
from cobbleworld_linux.launch import build_launch_command, ensure_default_language_option
from cobbleworld_linux.lowmem import apply_low_memory_mode, filter_low_memory_jvm_args
from cobbleworld_linux.manifest import PackManifest
from cobbleworld_linux.mods import list_mods_overview, set_optional_mod_enabled
from cobbleworld_linux.news import NewsFeed, has_unread_news, is_safe_https_url, mark_news_seen
from cobbleworld_linux.optimizer import (
    apply_profile,
    ensure_default_profiles,
    get_active_profile_name,
    list_profiles,
    restore_original_configs,
)
from cobbleworld_linux.paths import resolve_paths, safe_join


class TestCore(unittest.TestCase):
    def test_paths_installed_vs_portable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_port = resolve_paths(portable=True, portable_root=root)
            self.assertEqual(p_port.mode, "portable")
            self.assertEqual(p_port.game_dir, (root / "data").resolve())

            p_inst = resolve_paths(portable=False, game_dir_override=root / "game")
            self.assertEqual(p_inst.mode, "installed")
            self.assertEqual(p_inst.game_dir, (root / "game").resolve())

            with self.assertRaises(ValueError):
                safe_join(root, "../escape.txt")
            self.assertEqual(safe_join(root, "mods/example.jar"), (root / "mods/example.jar").resolve())

    def test_jvm_args_validation(self) -> None:
        valid = validate_extra_jvm_args("-XX:+UseZGC -XX:+ZGenerational -XX:MaxGCPauseMillis=50")
        self.assertEqual(valid, ["-XX:+UseZGC", "-XX:+ZGenerational", "-XX:MaxGCPauseMillis=50"])

        for bad in (
            "-Xmx8G",
            "-Xms2G",
            "-javaagent:/tmp/bad.jar",
            "-XX:+UnknownFlag",
            "-Dsome.prop=1",
            " ".join(["-XX:+UseG1GC"] * 33),
        ):
            with self.assertRaises(ValueError):
                validate_extra_jvm_args(bad)

    def test_settings_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "launcher-settings.json"
            s = LauncherSettings(ram_mb=8192, extra_jvm_args="-XX:+UseZGC", close_on_play=True)
            save_settings(cfg, s)
            loaded = load_settings(cfg)
            self.assertEqual(loaded.ram_mb, 8192)
            self.assertEqual(loaded.extra_jvm_args, "-XX:+UseZGC")
            self.assertTrue(loaded.close_on_play)

    def test_offline_account_uuidv3(self) -> None:
        acc = make_offline_account("TestPlayer_01")
        self.assertEqual(acc.kind, "offline")
        self.assertEqual(len(acc.uuid_hex), 32)
        self.assertEqual(acc.uuid_hex[12], "3")  # UUID version 3
        with self.assertRaises(ValueError):
            make_offline_account("bad name!")

    def test_maven_and_linux_rules(self) -> None:
        self.assertEqual(
            maven_coordinate_to_relpath("org.ow2.asm:asm:9.9"),
            "org/ow2/asm/asm/9.9/asm-9.9.jar",
        )
        self.assertEqual(
            maven_coordinate_to_relpath("org.lwjgl:lwjgl:3.3.3:natives-linux"),
            "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3-natives-linux.jar",
        )
        self.assertTrue(_is_linux_rule_allowed([{"action": "allow", "os": {"name": "linux"}}]))
        self.assertFalse(_is_linux_rule_allowed([{"action": "allow", "os": {"name": "windows"}}]))
        self.assertFalse(_is_linux_rule_allowed([{"action": "allow", "os": {"name": "osx"}}]))

    def test_optional_mods_toggle_and_extra_mods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()
            pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.1-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [
                        {"path": "mods/req.jar", "hashes": {}, "env": {"client": "required"}, "downloads": []},
                        {"path": "mods/opt.jar", "hashes": {}, "env": {"client": "optional"}, "downloads": []},
                    ],
                }
            )
            (paths.mods_dir / "req.jar").write_bytes(b"req")
            (paths.mods_dir / "opt.jar").write_bytes(b"opt")
            (paths.mods_dir / "my-extra.jar").write_bytes(b"user")

            ov = list_mods_overview(paths, pack)
            self.assertEqual(ov.required_count, 1)
            self.assertEqual(len(ov.optional_mods), 1)
            self.assertTrue(ov.optional_mods[0].enabled)
            self.assertEqual(ov.user_extra_mods, ["my-extra.jar"])

            ok, _ = set_optional_mod_enabled(paths, pack, "opt.jar", False)
            self.assertTrue(ok)
            self.assertFalse((paths.mods_dir / "opt.jar").exists())
            self.assertTrue((paths.optional_off_dir / "opt.jar").is_file())
            self.assertTrue((paths.mods_dir / "my-extra.jar").is_file())

            ok2, _ = set_optional_mod_enabled(paths, pack, "opt.jar", True)
            self.assertTrue(ok2)
            self.assertTrue((paths.mods_dir / "opt.jar").is_file())

    def test_build_launch_command_and_env_sanitization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()

            mc_dir = paths.versions_dir / "1.21.1"
            fab_dir = paths.versions_dir / "fabric-loader-0.18.4-1.21.1"
            mc_dir.mkdir(parents=True, exist_ok=True)
            fab_dir.mkdir(parents=True, exist_ok=True)

            (mc_dir / "1.21.1.json").write_text(
                json.dumps(
                    {
                        "id": "1.21.1",
                        "mainClass": "net.minecraft.client.main.Main",
                        "assetIndex": {"id": "17", "sha1": "abc", "url": "https://piston-meta.mojang.com/17.json"},
                        "downloads": {"client": {"sha1": "def", "url": "https://piston-data.mojang.com/c.jar"}},
                        "arguments": {
                            "jvm": [
                                {"rules": [{"action": "allow", "os": {"name": "windows"}}], "value": "-DwinOnly=1"},
                                "-Djava.library.path=${natives_directory}",
                                "-cp",
                                "${classpath}",
                            ],
                            "game": ["--username", "${auth_player_name}", "--gameDir", "${game_directory}"],
                        },
                        "libraries": [
                            {
                                "name": "org.lwjgl:lwjgl:3.3.3:natives-linux",
                                "rules": [{"action": "allow", "os": {"name": "linux"}}],
                                "downloads": {"artifact": {"path": "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3-natives-linux.jar"}},
                            },
                            {
                                "name": "org.lwjgl:lwjgl:3.3.3:natives-windows",
                                "rules": [{"action": "allow", "os": {"name": "windows"}}],
                                "downloads": {"artifact": {"path": "org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3-natives-windows.jar"}},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (fab_dir / "fabric-loader-0.18.4-1.21.1.json").write_text(
                json.dumps(
                    {
                        "id": "fabric-loader-0.18.4-1.21.1",
                        "inheritsFrom": "1.21.1",
                        "mainClass": "net.fabricmc.loader.impl.launch.knot.KnotClient",
                        "arguments": {"jvm": ["-DFabricMcEmu= net.minecraft.client.main.Main "], "game": []},
                        "libraries": [{"name": "org.ow2.asm:asm:9.9", "url": "https://maven.fabricmc.net/", "sha512": "00"}],
                    }
                ),
                encoding="utf-8",
            )

            pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.1-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [],
                }
            )
            java_info = JavaInfo(Path("/usr/bin/java"), 21, 'openjdk version "21.0.13"', "managed")
            settings = LauncherSettings(ram_mb=6144, extra_jvm_args="-XX:+UseZGC", wayland_mode="xwayland")
            account = make_offline_account("TesterLinux")

            os.environ["JAVA_TOOL_OPTIONS"] = "-Xmx128m"
            try:
                cmd, env = build_launch_command(paths, settings, java_info, account, pack)
            finally:
                os.environ.pop("JAVA_TOOL_OPTIONS", None)

            self.assertIn("-Xmx6144M", cmd)
            self.assertIn("-XX:+UseZGC", cmd)
            self.assertNotIn("-XX:+UseG1GC", cmd)
            self.assertNotIn("-DwinOnly=1", cmd)
            self.assertIn("net.fabricmc.loader.impl.launch.knot.KnotClient", cmd)
            self.assertIn("--quickPlayMultiplayer", cmd)
            cp = cmd[cmd.index("-cp") + 1]
            self.assertIn("natives-linux.jar", cp)
            self.assertNotIn("natives-windows.jar", cp)
            self.assertIn("asm-9.9.jar", cp)
            for blocked in BLOCKED_JAVA_ENV_VARS:
                self.assertNotIn(blocked, env)
            self.assertNotIn("WAYLAND_DISPLAY", env)

            ensure_default_language_option(paths, "es")
            self.assertIn("lang:es_es", (paths.game_dir / "options.txt").read_text(encoding="utf-8"))

    def test_minisign_rejects_tampered_data(self) -> None:
        sample_sig = (
            "untrusted comment: signature from rsign secret key\n"
            "RUQn2sxhEOb8F7UomOfro+P9D1YRR/WpoSohc4nYV4gJzKDQ8TEhe09tRx/Mq5JJs2WJLBsWlbklnYvdxpy/HYxK8kGt9zOfHAA=\n"
            "trusted comment: cobbleworld-role:launcher.json\n"
            "MAZtT2m9cR5rgqZ0xYqjpwINXHGAp3I/6cDTtQOAKMkKAvLkl7W+W9TJpLmSqyva5KpHCdxFDoQZ426WI9mNCQ==\n"
        )
        ok, _ = verify_minisign(
            b'{"tampered":true}',
            sample_sig,
            MINISIGN_PUBLIC_KEYS,
            expected_trusted_comment=EXPECTED_LAUNCHER_TRUSTED_COMMENT,
        )
        self.assertFalse(ok)

    def test_dedicated_gpu_env_selection(self) -> None:
        hybrid_nv = GpuEnvironmentInfo(
            vendors=("0x10de", "0x1002"),
            has_nvidia=True,
            is_hybrid=True,
            descriptions=("NVIDIA GeForce RTX 4050", "AMD Radeon 680M"),
        )
        env_nv, _ = apply_gpu_env({}, gpu_mode="dedicated", gpu_info=hybrid_nv)
        self.assertEqual(env_nv["__NV_PRIME_RENDER_OFFLOAD"], "1")
        self.assertEqual(env_nv["__GLX_VENDOR_LIBRARY_NAME"], "nvidia")
        self.assertEqual(env_nv["__VK_LAYER_NV_optimus"], "NVIDIA_only")

        env_int, _ = apply_gpu_env(env_nv, gpu_mode="integrated", gpu_info=hybrid_nv)
        self.assertNotIn("__NV_PRIME_RENDER_OFFLOAD", env_int)
        self.assertNotIn("__GLX_VENDOR_LIBRARY_NAME", env_int)

        hybrid_amd = GpuEnvironmentInfo(
            vendors=("0x8086", "0x1002"),
            has_nvidia=False,
            is_hybrid=True,
            descriptions=("Intel", "AMD"),
        )
        env_amd, _ = apply_gpu_env({}, gpu_mode="dedicated", gpu_info=hybrid_amd)
        self.assertEqual(env_amd["DRI_PRIME"], "1")

    def test_low_memory_mode_heavy_metadata_and_user_reenable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()

            (paths.game_dir / "options.txt").write_text(
                "renderDistance:12\nsimulationDistance:8\nlang:es_es\n", encoding="utf-8"
            )
            (paths.mods_dir / "HeavyWorldMod-1.0.jar").write_bytes(b"heavy")
            (paths.mods_dir / "DistantHorizons-Required.jar").write_bytes(b"req")
            (paths.mods_dir / "LightOptional-1.0.jar").write_bytes(b"light")
            mf = paths.game_dir / "config" / "modernfix-mixins.properties"
            mf.parent.mkdir(parents=True, exist_ok=True)
            mf.write_text("# User overrides go here.\n", encoding="utf-8")
            xaero = paths.game_dir / "config" / "xaero" / "world-map" / "client.cfg"
            xaero.parent.mkdir(parents=True, exist_ok=True)
            xaero.write_text("max_loaded_regions = 300\n", encoding="utf-8")

            pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.8-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [
                        {
                            "path": "mods/HeavyWorldMod-1.0.jar",
                            "hashes": {},
                            "env": {"client": "optional"},
                            "optional": {"id": "heavy-world", "name": "Heavy World", "perf": "heavy"},
                            "downloads": [],
                        },
                        {
                            "path": "mods/DistantHorizons-Required.jar",
                            "hashes": {},
                            "env": {"client": "required"},
                            "downloads": [],
                        },
                        {
                            "path": "mods/LightOptional-1.0.jar",
                            "hashes": {},
                            "env": {"client": "optional"},
                            "optional": {"id": "light-opt", "name": "Light Opt", "perf": "light"},
                            "downloads": [],
                        },
                    ],
                }
            )

            changes = apply_low_memory_mode(paths, pack=pack)
            self.assertGreaterEqual(len(changes), 4)
            opts = (paths.game_dir / "options.txt").read_text(encoding="utf-8")
            self.assertIn("renderDistance:5", opts)
            self.assertIn("simulationDistance:5", opts)
            # Only optional.perf == "heavy" is parked; required and light optional stay untouched
            self.assertTrue((paths.optional_off_dir / "HeavyWorldMod-1.0.jar").is_file())
            self.assertTrue((paths.mods_dir / "DistantHorizons-Required.jar").is_file())
            self.assertTrue((paths.mods_dir / "LightOptional-1.0.jar").is_file())
            self.assertIn("mixin.perf.dynamic_resources=true", mf.read_text(encoding="utf-8"))
            self.assertIn("max_loaded_regions = 120", xaero.read_text(encoding="utf-8"))

            # If the player explicitly re-enables the heavy mod, low-memory mode must respect it
            ok, _ = set_optional_mod_enabled(paths, pack, "HeavyWorldMod-1.0.jar", True)
            self.assertTrue(ok)
            self.assertTrue((paths.mods_dir / "HeavyWorldMod-1.0.jar").is_file())
            apply_low_memory_mode(paths, pack=pack)
            self.assertTrue((paths.mods_dir / "HeavyWorldMod-1.0.jar").is_file())

            filtered = filter_low_memory_jvm_args(
                [
                    "-XX:+UseG1GC",
                    "-XX:G1PeriodicGCInterval=15000",
                    "-XX:MinHeapFreeRatio=10",
                    "-XX:MaxHeapFreeRatio=30",
                ],
                low_memory=True,
            )
            self.assertEqual(filtered, ["-XX:+UseG1GC"])

    def test_sync_policies_backup_on_pack_update_and_obsolete_cleanup(self) -> None:
        import hashlib
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()

            # Existing user files
            (paths.game_dir / "servers.dat").write_bytes(b"user-servers")
            cfg_same = paths.game_dir / "config" / "unchanged-pack.cfg"
            cfg_same.parent.mkdir(parents=True, exist_ok=True)
            cfg_same.write_bytes(b"user-edited-same")

            cfg_updated = paths.game_dir / "config" / "updated-pack.cfg"
            cfg_updated.write_bytes(b"user-edited-old")

            obsolete_mod = paths.mods_dir / "old-removed.jar"
            obsolete_mod.write_bytes(b"old-mod")
            extra_mod = paths.mods_dir / "my-custom.jar"
            extra_mod.write_bytes(b"custom")

            orig_same_sha1 = hashlib.sha1(b"pack-v1-same").hexdigest()
            orig_upd_sha1 = hashlib.sha1(b"pack-v1-upd").hexdigest()
            new_upd_bytes = b"pack-v2-upd-fixed"
            new_upd_sha1 = hashlib.sha1(new_upd_bytes).hexdigest()

            paths.sync_state_file.write_text(
                json.dumps(
                    {
                        "formatVersion": 1,
                        "packVersion": "1.0.4-beta",
                        "files": {
                            "servers.dat": {"policy": "once", "packSha1": hashlib.sha1(b"orig-srv").hexdigest()},
                            "config/unchanged-pack.cfg": {"policy": "keep-edits", "packSha1": orig_same_sha1},
                            "config/updated-pack.cfg": {"policy": "keep-edits", "packSha1": orig_upd_sha1},
                            "mods/old-removed.jar": {"policy": "replace", "packSha1": hashlib.sha1(b"old-mod").hexdigest()},
                        },
                    }
                ),
                encoding="utf-8",
            )

            pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.8-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [
                        {
                            "path": "servers.dat",
                            "hashes": {"sha1": hashlib.sha1(b"new-srv").hexdigest()},
                            "downloads": [],
                            "fileSize": 7,
                            "policy": "once",
                        },
                        {
                            "path": "config/unchanged-pack.cfg",
                            "hashes": {"sha1": orig_same_sha1},
                            "downloads": [],
                            "fileSize": len(b"pack-v1-same"),
                            "policy": "keep-edits",
                        },
                        {
                            "path": "config/updated-pack.cfg",
                            "hashes": {"sha1": new_upd_sha1},
                            "downloads": ["https://packs.cobbleworld.net/f/fake"],
                            "fileSize": len(new_upd_bytes),
                            "policy": "keep-edits",
                        },
                    ],
                }
            )

            def fake_download(_urls, dest, _hashes=None, _size=0):
                dest.write_bytes(new_upd_bytes)

            with patch("cobbleworld_linux.installer_core.download_file_verified", side_effect=fake_download):
                rep = sync_modpack(paths, pack, repair=False)

            self.assertEqual(rep.kept_once, 1)
            self.assertEqual(rep.kept_edits, 1)
            self.assertEqual(rep.backed_up_edits, 1)
            self.assertEqual(rep.downloaded, 1)
            self.assertEqual(rep.removed, 1)
            self.assertEqual((paths.game_dir / "servers.dat").read_bytes(), b"user-servers")
            self.assertEqual(cfg_same.read_bytes(), b"user-edited-same")
            # Updated pack config replaced disk copy and preserved player edits in .bak
            self.assertEqual(cfg_updated.read_bytes(), new_upd_bytes)
            self.assertEqual(
                (paths.game_dir / "config" / "updated-pack.cfg.bak").read_bytes(),
                b"user-edited-old",
            )
            self.assertFalse(obsolete_mod.exists())
            self.assertTrue(extra_mod.is_file())

    def test_optimizer_profiles_fresh_backup_and_optional_only_mods(self) -> None:
        import tomllib

        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()

            (paths.game_dir / "options.txt").write_text(
                "particles:0\nentityShadows:true\nentityDistanceScaling:1.0\nbiomeBlendRadius:3\n",
                encoding="utf-8",
            )
            cfg_dir = paths.game_dir / "config"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "entity_model_features.json").write_text(
                json.dumps({"allowedCEM": "ALL", "animationLODDistance": 20, "retainDetailOnLowFps": True}),
                encoding="utf-8",
            )
            (cfg_dir / "particle_core_config.toml").write_text(
                'version = 1\nbyTypeReductions = {  }\nmaxParticlesPerSheet = 3600\nasynchronousTicking = false\nreduceAllChance = 0.0\n',
                encoding="utf-8",
            )
            (cfg_dir / "sodium-options.json").write_text(
                json.dumps({"performance": {"chunk_builder_threads": 0}}),
                encoding="utf-8",
            )
            xaero = cfg_dir / "xaero" / "world-map" / "client.cfg"
            xaero.parent.mkdir(parents=True, exist_ok=True)
            xaero.write_text("max_loaded_regions = 300\n", encoding="utf-8")

            # One real optional mod + one required mod whose filename starts with "visuality"
            (paths.mods_dir / "visuality-0.7.7+1.21.jar").write_bytes(b"opt-jar")
            (paths.mods_dir / "visuality-required-addon.jar").write_bytes(b"req-jar")
            pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.8-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [
                        {
                            "path": "mods/visuality-0.7.7+1.21.jar",
                            "hashes": {},
                            "env": {"client": "optional"},
                            "optional": {"id": "visuality", "name": "Visuality", "perf": "light"},
                            "downloads": [],
                        },
                        {
                            "path": "mods/visuality-required-addon.jar",
                            "hashes": {},
                            "env": {"client": "required"},
                            "downloads": [],
                        },
                    ],
                }
            )

            ensure_default_profiles(paths)
            names = [p.name for p in list_profiles(paths)]
            self.assertIn("equilibrado", names)
            self.assertIn("agresivo", names)

            apply_profile(paths, "equilibrado", pack=pack)
            self.assertEqual(get_active_profile_name(paths), "equilibrado")
            self.assertTrue((paths.mods_dir / "visuality-0.7.7+1.21.jar").is_file())
            pc = tomllib.loads((cfg_dir / "particle_core_config.toml").read_text(encoding="utf-8"))
            self.assertTrue(pc["asynchronousTicking"])
            self.assertEqual(pc["maxParticlesPerSheet"], 1500)
            sod = json.loads((cfg_dir / "sodium-options.json").read_text(encoding="utf-8"))
            self.assertEqual(sod["performance"]["chunk_builder_threads"], 4)

            apply_profile(paths, "agresivo", pack=pack)
            self.assertEqual(get_active_profile_name(paths), "agresivo")
            # Optional mod parked by optional.id; required mod with same prefix MUST stay in mods/
            self.assertTrue((paths.optional_off_dir / "visuality-0.7.7+1.21.jar").is_file())
            self.assertTrue((paths.mods_dir / "visuality-required-addon.jar").is_file())
            emf = json.loads((cfg_dir / "entity_model_features.json").read_text(encoding="utf-8"))
            self.assertEqual(emf["allowedCEM"], "OFF")

            restore_original_configs(paths)
            self.assertIsNone(get_active_profile_name(paths))
            # Backup folder must be deleted on restore so future pack updates are never rolled back
            self.assertFalse((paths.optimizer_dir / ".backup-original").exists())
            self.assertTrue((paths.mods_dir / "visuality-0.7.7+1.21.jar").is_file())
            self.assertIn("max_loaded_regions = 300", xaero.read_text(encoding="utf-8"))

            # Simulate a pack update changing xaero default to 200, then re-apply and restore
            xaero.write_text("max_loaded_regions = 200\n", encoding="utf-8")
            apply_profile(paths, "equilibrado", pack=pack)
            self.assertIn("max_loaded_regions = 120", xaero.read_text(encoding="utf-8"))
            restore_original_configs(paths)
            self.assertIn("max_loaded_regions = 200", xaero.read_text(encoding="utf-8"))

    def test_news_minisign_https_links_and_unread_tracking(self) -> None:
        sample_sig = (
            "untrusted comment: signature from rsign secret key\n"
            "RUQn2sxhEOb8F2jVAwrEZPaBYjsFMgRxo6MtCOUhG3tlw4hDCGz6MwY8610zqdeAXRwGuFtGxE0M1zHUefygqr0cCQRX8Adg6w8=\n"
            "trusted comment: cobbleworld-role:news.json\n"
            "ntT38YGnspIIdfyf5DsXmCVOsaQgS3uwcO2iCW7SjzABJoN5zOiKblXSGWNJo4yWYh4WwbZJwH8xcNp/WrQVAQ==\n"
        )
        ok, _ = verify_minisign(
            b'{"tampered":true}',
            sample_sig,
            MINISIGN_PUBLIC_KEYS,
            expected_trusted_comment=EXPECTED_NEWS_TRUSTED_COMMENT,
        )
        self.assertFalse(ok)

        self.assertTrue(is_safe_https_url("https://discord.cobbleworld.net"))
        self.assertFalse(is_safe_https_url("http://insecure.example.com"))
        self.assertFalse(is_safe_https_url("file:///etc/passwd"))
        self.assertFalse(is_safe_https_url("javascript:alert(1)"))

        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()
            feed = NewsFeed.from_dict(
                {
                    "formatVersion": 1,
                    "published": 1797746019,
                    "items": [
                        {"date": "2026-12-20", "title": "OK", "body": "Safe", "url": "https://discord.cobbleworld.net"},
                        {"date": "2026-12-20", "title": "Bad", "body": "Unsafe", "url": "file:///etc/passwd"},
                    ],
                }
            )
            self.assertEqual(feed.items[0].url, "https://discord.cobbleworld.net")
            self.assertEqual(feed.items[1].url, "")
            self.assertTrue(has_unread_news(paths, feed))
            mark_news_seen(paths, feed)
            self.assertFalse(has_unread_news(paths, feed))

    def test_sync_preserves_parked_optional_across_jar_rename_and_promotion(self) -> None:
        import hashlib
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_paths(portable=True, portable_root=Path(tmp))
            paths.ensure_dirs()

            # 1. Heavy optional parked in optional-off/ (old jar name)
            (paths.optional_off_dir / "DistantHorizons-3.3.3.jar").write_bytes(b"dh-333")
            # 2. Optional previously marked parked in state, but player manually moved it back to mods/
            (paths.mods_dir / "fallingleaves-1.0.jar").write_bytes(b"fl-10")
            # 3. Optional parked in optional-off/ that gets promoted to required in the new pack
            (paths.optional_off_dir / "promo-1.0.jar").write_bytes(b"promo-10")
            # 4. Legacy optional parked in optional-off/ whose sync-state entry lacks optionalId (backfilled via pack.prev.json)
            (paths.optional_off_dir / "legacy-1.0.jar").write_bytes(b"leg-10")

            paths.sync_state_file.write_text(
                json.dumps(
                    {
                        "formatVersion": 1,
                        "packVersion": "1.0.8-beta",
                        "files": {
                            "mods/DistantHorizons-3.3.3.jar": {
                                "policy": "replace",
                                "packSha1": hashlib.sha1(b"dh-333").hexdigest(),
                                "optionalId": "distant-horizons",
                                "parked": True,
                            },
                            "mods/fallingleaves-1.0.jar": {
                                "policy": "replace",
                                "packSha1": hashlib.sha1(b"fl-10").hexdigest(),
                                "optionalId": "falling-leaves",
                                "parked": True,
                            },
                            "mods/promo-1.0.jar": {
                                "policy": "replace",
                                "packSha1": hashlib.sha1(b"promo-10").hexdigest(),
                                "optionalId": "promo-mod",
                                "parked": True,
                            },
                            "mods/legacy-1.0.jar": {
                                "policy": "replace",
                                "packSha1": hashlib.sha1(b"leg-10").hexdigest(),
                                "parked": True,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            (paths.cache_dir / "pack.prev.json").write_text(
                json.dumps(
                    {
                        "files": [
                            {
                                "path": "mods/legacy-1.0.jar",
                                "env": {"client": "optional"},
                                "optional": {"id": "legacy-opt"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            new_payloads = {
                "DistantHorizons-3.3.4.jar": b"dh-334",
                "fallingleaves-1.1.jar": b"fl-11",
                "promo-1.1.jar": b"promo-11",
                "legacy-1.1.jar": b"leg-11",
            }

            new_pack = PackManifest.from_dict(
                {
                    "formatVersion": 1,
                    "game": "minecraft",
                    "versionId": "1.0.9-beta",
                    "name": "CobbleWorld",
                    "dependencies": {"minecraft": "1.21.1", "fabric-loader": "0.18.4"},
                    "files": [
                        {
                            "path": "mods/DistantHorizons-3.3.4.jar",
                            "hashes": {"sha1": hashlib.sha1(new_payloads["DistantHorizons-3.3.4.jar"]).hexdigest()},
                            "downloads": ["https://packs.cobbleworld.net/f/dh"],
                            "fileSize": len(new_payloads["DistantHorizons-3.3.4.jar"]),
                            "env": {"client": "optional"},
                            "optional": {"id": "distant-horizons", "name": "Distant Horizons", "perf": "heavy"},
                            "policy": "replace",
                        },
                        {
                            "path": "mods/fallingleaves-1.1.jar",
                            "hashes": {"sha1": hashlib.sha1(new_payloads["fallingleaves-1.1.jar"]).hexdigest()},
                            "downloads": ["https://packs.cobbleworld.net/f/fl"],
                            "fileSize": len(new_payloads["fallingleaves-1.1.jar"]),
                            "env": {"client": "optional"},
                            "optional": {"id": "falling-leaves", "name": "Falling Leaves", "perf": "light"},
                            "policy": "replace",
                        },
                        {
                            "path": "mods/promo-1.1.jar",
                            "hashes": {"sha1": hashlib.sha1(new_payloads["promo-1.1.jar"]).hexdigest()},
                            "downloads": ["https://packs.cobbleworld.net/f/promo"],
                            "fileSize": len(new_payloads["promo-1.1.jar"]),
                            "env": {"client": "required"},
                            "policy": "replace",
                        },
                        {
                            "path": "mods/legacy-1.1.jar",
                            "hashes": {"sha1": hashlib.sha1(new_payloads["legacy-1.1.jar"]).hexdigest()},
                            "downloads": ["https://packs.cobbleworld.net/f/leg"],
                            "fileSize": len(new_payloads["legacy-1.1.jar"]),
                            "env": {"client": "optional"},
                            "optional": {"id": "legacy-opt", "name": "Legacy Opt", "perf": "light"},
                            "policy": "replace",
                        },
                    ],
                }
            )

            def fake_download(_urls, dest, _hashes=None, _size=0):
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(new_payloads[dest.name])

            with patch("cobbleworld_linux.installer_core.download_file_verified", side_effect=fake_download):
                rep = sync_modpack(paths, new_pack, repair=False)

            self.assertEqual(rep.downloaded, 4)
            self.assertEqual(rep.removed, 4)

            # 1. Heavy parked mod stays parked under new jar name, old jar removed
            self.assertTrue((paths.optional_off_dir / "DistantHorizons-3.3.4.jar").is_file())
            self.assertFalse((paths.mods_dir / "DistantHorizons-3.3.4.jar").exists())
            self.assertFalse((paths.optional_off_dir / "DistantHorizons-3.3.3.jar").exists())

            # 2. Manually re-enabled mod stays active in mods/ under new jar name
            self.assertTrue((paths.mods_dir / "fallingleaves-1.1.jar").is_file())
            self.assertFalse((paths.optional_off_dir / "fallingleaves-1.1.jar").exists())
            self.assertFalse((paths.mods_dir / "fallingleaves-1.0.jar").exists())

            # 3. Promoted mod is installed into mods/ and old parked copy removed
            self.assertTrue((paths.mods_dir / "promo-1.1.jar").is_file())
            self.assertFalse((paths.optional_off_dir / "promo-1.0.jar").exists())

            # 4. Legacy state backfilled via pack.prev.json stays parked under new jar name
            self.assertTrue((paths.optional_off_dir / "legacy-1.1.jar").is_file())
            self.assertFalse((paths.mods_dir / "legacy-1.1.jar").exists())
            self.assertFalse((paths.optional_off_dir / "legacy-1.0.jar").exists())

            # Verify sync-state.json saved optionalId for future updates
            saved = json.loads(paths.sync_state_file.read_text(encoding="utf-8"))["files"]
            self.assertEqual(saved["mods/DistantHorizons-3.3.4.jar"]["optionalId"], "distant-horizons")
            self.assertTrue(saved["mods/DistantHorizons-3.3.4.jar"]["parked"])
            self.assertEqual(saved["mods/fallingleaves-1.1.jar"]["optionalId"], "falling-leaves")
            self.assertFalse(saved["mods/fallingleaves-1.1.jar"]["parked"])


if __name__ == "__main__":
    unittest.main()
