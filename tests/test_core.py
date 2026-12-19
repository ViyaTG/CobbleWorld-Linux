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
    MINISIGN_PUBLIC_KEYS,
)
from cobbleworld_linux.crypto import verify_minisign
from cobbleworld_linux.gpu import GpuEnvironmentInfo, apply_gpu_env
from cobbleworld_linux.installer_core import _is_linux_rule_allowed, maven_coordinate_to_relpath
from cobbleworld_linux.java_runtime import JavaInfo
from cobbleworld_linux.launch import build_launch_command, ensure_default_language_option
from cobbleworld_linux.manifest import PackManifest
from cobbleworld_linux.mods import list_mods_overview, set_optional_mod_enabled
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


if __name__ == "__main__":
    unittest.main()
