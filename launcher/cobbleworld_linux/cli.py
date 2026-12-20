"""Unified CLI entrypoint for CobbleWorld Launcher Linux (installed & portable modes)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .auth import (
    get_discord_private_service_notice,
    load_saved_microsoft_session,
    login_microsoft_interactive,
    logout_microsoft,
    make_offline_account,
)
from .config import load_settings, save_settings, validate_extra_jvm_args
from .constants import MAX_RAM_MB, MIN_RAM_MB
from .gpu import apply_gpu_env, detect_gpus
from .installer_core import prepare_full_installation
from .java_runtime import ensure_java21, find_managed_java21, find_system_java21, install_managed_java21
from .keyring import detect_keyring, forget_all_accounts
from .launch import find_latest_crash_report, launch_game
from .lowmem import get_system_ram_mb, reset_low_memory_heavy_overrides
from .manifest import fetch_and_verify_launcher_manifest, fetch_and_verify_pack_manifest
from .mods import list_mods_overview, set_optional_mod_enabled
from .news import fetch_news_feed, has_unread_news, is_safe_https_url, mark_news_seen
from .optimizer import (
    apply_profile,
    ensure_default_profiles,
    get_active_profile_name,
    list_profiles,
    restore_original_configs,
)
from .paths import LauncherPaths, resolve_paths
from .status import ping_minecraft_server


def _cli_progress(msg: str, frac: float) -> None:
    pct = int(max(0.0, min(1.0, frac)) * 100)
    print(f"[{pct:3d}%] {msg}", flush=True)


def _cmd_info(paths: LauncherPaths) -> int:
    settings = load_settings(paths.config_file)
    kr = detect_keyring()
    managed_java = find_managed_java21(paths)
    sys_java = find_system_java21()
    ms_acc = load_saved_microsoft_session(client_id=settings.ms_client_id, auto_refresh=False)
    gpu_info = detect_gpus()
    _, gpu_label = apply_gpu_env({}, gpu_mode=settings.gpu_mode, gpu_info=gpu_info)

    print(f"CobbleWorld-Linux v{__version__}")
    print(f"  Modo:              {paths.mode}")
    print(f"  Carpeta del juego: {paths.game_dir}")
    print(f"  Configuración:     {paths.config_file}")
    print(f"  Keyring:           {kr.backend} ({'OK' if kr.available else 'NO DISPONIBLE'})")
    print(f"  Java 21 gestionado:{' ' + str(managed_java.executable) if managed_java else ' no instalado aún'}")
    print(f"  Java 21 sistema:   {' ' + str(sys_java.executable) if sys_java else ' no detectado'}")
    print(f"  GPUs detectadas:   {gpu_info.summary}")
    print(f"  Modo GPU activo:   {settings.gpu_mode} -> {gpu_label}")
    print(f"  Cuenta Microsoft:  {ms_acc.username if ms_acc else 'no iniciada'}")
    sys_ram = get_system_ram_mb()
    low_mem_src = "automático" if settings.low_memory is None else "manual"
    print(f"  RAM configurada:   {settings.ram_mb} MB (RAM sistema: {sys_ram} MB)")
    print(f"  Modo poca memoria: {'ACTIVO' if settings.effective_low_memory() else 'inactivo'} ({low_mem_src})")
    print(f"  Perfil FPS activo: {get_active_profile_name(paths) or 'original (sin perfil aplicado)'}")
    print(f"  Aviso Discord:     {get_discord_private_service_notice()}")
    return 0


def _cmd_status(paths: LauncherPaths) -> int:
    host = "cobbleworld.net"
    try:
        lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
        host = lm.server
    except Exception:
        pass
    st = ping_minecraft_server(host)
    if st.online:
        print(f"Servidor {st.host}:{st.port} EN LÍNEA | Jugadores: {st.players_online}/{st.players_max} | Latencia: {st.latency_ms} ms | Versión: {st.version}")
        return 0
    print(f"Servidor {st.host}:{st.port} NO ALCANZABLE: {st.error}")
    return 1


def _cmd_sync(paths: LauncherPaths, repair: bool) -> int:
    paths.ensure_dirs()
    _cli_progress("Verificando manifiesto oficial launcher.json (Minisign)...", 0.01)
    lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=False)
    _cli_progress(f"Manifiesto verificado (pack {lm.pack_version}, seq {lm.sequence}). Descargando pack.json...", 0.03)
    pack = fetch_and_verify_pack_manifest(paths, lm)
    pack_rep, mc_rep = prepare_full_installation(paths, lm, pack, repair=repair, on_progress=_cli_progress)
    label = "Reparación" if repair else "Sincronización"
    print(
        f"{label} completada: modpack (descargados={pack_rep.downloaded}, verificados={pack_rep.verified}, "
        f"reparados={pack_rep.repaired}, keep_edits={pack_rep.kept_edits}, respaldados={pack_rep.backed_up_edits}, "
        f"once={pack_rep.kept_once}, eliminados={pack_rep.removed}, opcionales_off={pack_rep.skipped_optional}) | "
        f"Minecraft/Fabric/Assets (descargados={mc_rep.downloaded}, verificados={mc_rep.verified})."
    )
    return 0


def _cmd_play(paths: LauncherPaths, offline_user: str | None, no_sync: bool) -> int:
    paths.ensure_dirs()
    settings = load_settings(paths.config_file)

    lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
    pack = fetch_and_verify_pack_manifest(paths, lm)

    if offline_user:
        account = make_offline_account(offline_user)
    elif settings.account_mode == "offline" and settings.offline_username:
        account = make_offline_account(settings.offline_username)
    else:
        account = load_saved_microsoft_session(client_id=settings.ms_client_id, auto_refresh=True)
        if not account:
            print("No hay sesión Microsoft guardada. Ejecuta 'auth login-microsoft' o usa '--offline <usuario>'.", file=sys.stderr)
            return 2

    java_info = ensure_java21(paths, custom_java_path=settings.custom_java_path, on_progress=_cli_progress)
    print(f"Java 21 seleccionado ({java_info.source}): {java_info.executable}")

    if not no_sync:
        prepare_full_installation(paths, lm, pack, repair=False, on_progress=_cli_progress)

    print(f"Lanzando CobbleWorld ({pack.version_id} | MC {pack.minecraft_version} | Fabric {pack.fabric_loader_version}) como {account.username}...")
    proc = launch_game(paths, settings, java_info, account, pack, launcher_manifest=lm, wait=True)
    print(f"Minecraft finalizó con código {proc.returncode}. Log: {paths.game_log_file}")
    if proc.returncode != 0:
        crash = find_latest_crash_report(paths)
        if crash:
            print(f"Último crash report detectado: {crash}")
    return proc.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cobbleworld-linux",
        description="CobbleWorld Launcher nativo para Linux (modalidad instalada y portable).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--portable", action="store_true", help="Ejecuta en modo portable (datos en ./data).")
    parser.add_argument("--portable-dir", type=Path, default=None, help="Directorio raíz para modo portable.")
    parser.add_argument("--game-dir", type=Path, default=None, help="Sobrescribe el directorio de datos del juego.")
    parser.add_argument(
        "--forget-accounts",
        action="store_true",
        help="Elimina las cuentas guardadas en el keyring del sistema y sale (compatible con desinstalador).",
    )

    sub = parser.add_subparsers(dest="command")
    sub.add_parser("gui", help="Abre la interfaz gráfica GTK 3.")
    sub.add_parser("info", help="Muestra estado del launcher, rutas, Java y keyring.")
    sub.add_parser("status", help="Consulta el estado del servidor CobbleWorld.")
    sub.add_parser("sync", help="Descarga y sincroniza modpack, Minecraft 1.21.1, Fabric y assets.")
    sub.add_parser("repair", help="Verifica integridad de todos los archivos y repara los dañados/faltantes.")
    sub.add_parser("update", help="Comprueba actualizaciones firmadas en launcher.json y actualiza el modpack.")
    sub.add_parser("news", help="Muestra las novedades oficiales de CobbleWorld (news.json).")
    sub.add_parser("logs", help="Muestra la ruta del último log y crash report.")

    play_p = sub.add_parser("play", help="Sincroniza (opcional) y lanza CobbleWorld nativamente en Linux.")
    play_p.add_argument("--offline", type=str, default=None, help="Lanza en modo local/offline con este nombre.")
    play_p.add_argument("--no-sync", action="store_true", help="Omite la verificación/descarga antes de lanzar.")

    auth_p = sub.add_parser("auth", help="Gestión de cuentas (Microsoft OAuth2, offline y aviso Discord).")
    auth_sub = auth_p.add_subparsers(dest="auth_cmd", required=True)
    auth_sub.add_parser("status", help="Muestra el estado de sesión y keyring.")
    auth_sub.add_parser("login-microsoft", help="Inicia sesión con Microsoft (OAuth2 PKCE en navegador).")
    auth_sub.add_parser("logout", help="Cierra la sesión Microsoft y borra tokens del keyring.")
    off_p = auth_sub.add_parser("set-offline", help="Configura usuario local/offline.")
    off_p.add_argument("username", help="Nombre de usuario Minecraft (3-16 caracteres).")
    auth_sub.add_parser("discord-info", help="Información sobre la dependencia privada de Discord.")

    java_p = sub.add_parser("java", help="Gestión de Java 21 para Linux.")
    java_sub = java_p.add_subparsers(dest="java_cmd", required=True)
    java_sub.add_parser("status", help="Comprueba Java 21 gestionado y del sistema.")
    java_sub.add_parser("install", help="Descarga e instala Adoptium Temurin 21 JRE para Linux.")

    mods_p = sub.add_parser("mods", help="Gestión de mods opcionales y mods extra del usuario.")
    mods_sub = mods_p.add_subparsers(dest="mods_cmd", required=True)
    mods_sub.add_parser("list", help="Lista mods requeridos, opcionales (activos/inactivos) y mods extra.")
    en_p = mods_sub.add_parser("enable", help="Activa un mod opcional.")
    en_p.add_argument("filename", help="Nombre exacto del .jar opcional.")
    dis_p = mods_sub.add_parser("disable", help="Desactiva un mod opcional (lo mueve a optional-off/).")
    dis_p.add_argument("filename", help="Nombre exacto del .jar opcional.")

    cfg_p = sub.add_parser("config", help="Configuración de RAM, argumentos JVM, Java y Wayland.")
    cfg_sub = cfg_p.add_subparsers(dest="cfg_cmd", required=True)
    cfg_sub.add_parser("show", help="Muestra la configuración actual.")
    ram_p = cfg_sub.add_parser("set-ram", help="Configura la memoria RAM en MB.")
    ram_p.add_argument("ram_mb", type=int)
    jvm_p = cfg_sub.add_parser("set-jvm", help="Configura argumentos extra de Java (validados).")
    jvm_p.add_argument("jvm_args", nargs=argparse.REMAINDER, help="Cadena de argumentos (ej. '-XX:+UseZGC'). Usa '' para limpiar.")
    javap = cfg_sub.add_parser("set-java", help="Configura ruta personalizada a ejecutable java 21 ('' = automático).")
    javap.add_argument("path")
    wlp = cfg_sub.add_parser("set-wayland", help="Modo gráfico Linux: auto, xwayland o wayland.")
    wlp.add_argument("mode", choices=["auto", "xwayland", "wayland"])
    gpup = cfg_sub.add_parser("set-gpu", help="Selección de GPU: dedicated (por defecto), auto o integrated.")
    gpup.add_argument("mode", choices=["dedicated", "auto", "integrated"])
    lmp = cfg_sub.add_parser("set-low-memory", help="Modo de poca memoria (1.1.5): auto, on u off.")
    lmp.add_argument("mode", choices=["auto", "on", "off"])

    opt_p = sub.add_parser("optimize", help="Perfiles manuales de optimización FPS (equilibrado / agresivo / restaurar).")
    opt_sub = opt_p.add_subparsers(dest="opt_cmd", required=True)
    opt_sub.add_parser("list", help="Lista los perfiles de optimización disponibles en optimizer-profiles/.")
    opt_apply = opt_sub.add_parser("apply", help="Aplica un perfil de optimización (crea respaldo automático antes).")
    opt_apply.add_argument("profile", help="Nombre del perfil (ej. equilibrado, agresivo) o ruta a archivo .json.")
    opt_sub.add_parser("restore", help="Restaura la configuración original previa a aplicar perfiles.")
    opt_init = opt_sub.add_parser("init", help="Genera los archivos de perfil predeterminados en optimizer-profiles/.")
    opt_init.add_argument("--overwrite", action="store_true", help="Sobrescribe los archivos predeterminados.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if "set-jvm" in raw_argv:
        idx = raw_argv.index("set-jvm")
        if idx + 1 < len(raw_argv) and raw_argv[idx + 1] not in ("-h", "--help", "--"):
            raw_argv.insert(idx + 1, "--")
    args = parser.parse_args(raw_argv)
    paths = resolve_paths(
        portable=args.portable,
        portable_root=args.portable_dir,
        game_dir_override=args.game_dir,
    )

    if args.forget_accounts:
        forget_all_accounts()
        print("Cuentas eliminadas del keyring del sistema.")
        return 0

    cmd = args.command
    if cmd is None:
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            cmd = "gui"
        else:
            parser.print_help()
            return 0

    try:
        if cmd == "gui":
            from .gui import launch_gui

            return launch_gui(paths)
        if cmd == "info":
            return _cmd_info(paths)
        if cmd == "status":
            return _cmd_status(paths)
        if cmd == "sync":
            return _cmd_sync(paths, repair=False)
        if cmd == "repair":
            return _cmd_sync(paths, repair=True)
        if cmd == "update":
            lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=False)
            print(f"Manifiesto verificado: pack={lm.pack_version}, secuencia={lm.sequence}, launcher_win_oficial={lm.update.get('version')}")
            return _cmd_sync(paths, repair=False)
        if cmd == "news":
            settings = load_settings(paths.config_file)
            news_url = None
            try:
                lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
                news_url = lm.news_url
            except Exception:
                pass
            feed = fetch_news_feed(paths, news_url=news_url or "", verify_signature=True, allow_cached_fallback=True)
            unread = has_unread_news(paths, feed)
            print(f"Novedades de CobbleWorld ({len(feed.items)} entradas{', NUEVAS' if unread else ''}):")
            for item in feed.items:
                print(f"\n[{item.date}] {item.localized_title(settings.language)}")
                print(f"  {item.localized_body(settings.language)}")
                if is_safe_https_url(item.url):
                    print(f"  Enlace: {item.url}")
            mark_news_seen(paths, feed)
            return 0
        if cmd == "optimize":
            if args.opt_cmd == "init":
                written = ensure_default_profiles(paths, overwrite=args.overwrite)
                print(f"Carpeta de perfiles: {paths.optimizer_dir}")
                for p in written:
                    print(f"  Creado: {p}")
                if not written:
                    print("Los perfiles predeterminados ya existían (usa --overwrite para regenerarlos).")
                return 0
            if args.opt_cmd == "list":
                profs = list_profiles(paths)
                active = get_active_profile_name(paths)
                print(f"Carpeta de perfiles: {paths.optimizer_dir}")
                print(f"Estado actual: {active or 'original (sin perfil aplicado)'}\n")
                for prof in profs:
                    mark = " [ACTIVO]" if prof.is_active else ""
                    print(f"- {prof.name}{mark}: {prof.title}")
                    print(f"  Archivo: {prof.path}")
                    if prof.description:
                        print(f"  {prof.description}")
                return 0
            if args.opt_cmd == "apply":
                changes = apply_profile(paths, args.profile)
                print(f"Perfil '{args.profile}' aplicado ({len(changes)} ajustes):")
                for ch in changes:
                    print(f"  - {ch}")
                print("Usa 'cobbleworld-linux optimize restore' si quieres volver a la configuración original.")
                return 0
            if args.opt_cmd == "restore":
                changes = restore_original_configs(paths)
                print("Restauración completada:")
                for ch in changes:
                    print(f"  - {ch}")
                return 0
        if cmd == "logs":
            print(f"Log del juego: {paths.game_log_file} ({'existe' if paths.game_log_file.is_file() else 'aún no generado'})")
            crash = find_latest_crash_report(paths)
            print(f"Último crash report: {crash if crash else 'ninguno'}")
            return 0
        if cmd == "play":
            return _cmd_play(paths, args.offline, args.no_sync)
        if cmd == "auth":
            settings = load_settings(paths.config_file)
            if args.auth_cmd == "status":
                kr = detect_keyring()
                acc = load_saved_microsoft_session(client_id=settings.ms_client_id, auto_refresh=False)
                print(f"Keyring: {kr.backend} -> {kr.detail}")
                print(f"Modo activo: {settings.account_mode}")
                print(f"Sesión Microsoft: {acc.username + ' (' + acc.formatted_uuid + ')' if acc else 'no iniciada'}")
                print(f"Usuario offline: {settings.offline_username or '(no configurado)'}")
                return 0
            if args.auth_cmd == "login-microsoft":
                print("Abriendo navegador para iniciar sesión con Microsoft...")
                acc = login_microsoft_interactive(
                    client_id=settings.ms_client_id,
                    on_url=lambda u: print(f"Si el navegador no se abre automáticamente, visita:\n  {u}"),
                )
                settings.account_mode = "microsoft"
                save_settings(paths.config_file, settings)
                print(f"Sesión iniciada correctamente como {acc.username} ({acc.formatted_uuid}). Guardada en keyring.")
                return 0
            if args.auth_cmd == "logout":
                logout_microsoft()
                print("Sesión Microsoft eliminada del keyring.")
                return 0
            if args.auth_cmd == "set-offline":
                acc = make_offline_account(args.username)
                settings.account_mode = "offline"
                settings.offline_username = acc.username
                save_settings(paths.config_file, settings)
                print(f"Cuenta local/offline configurada: {acc.username} (UUID {acc.formatted_uuid}).")
                return 0
            if args.auth_cmd == "discord-info":
                print(get_discord_private_service_notice())
                return 0
        if cmd == "java":
            if args.java_cmd == "status":
                m = find_managed_java21(paths)
                s = find_system_java21()
                print(f"Java 21 gestionado: {m.executable} ({m.version_line})" if m else "Java 21 gestionado: no instalado")
                print(f"Java 21 del sistema: {s.executable} ({s.version_line})" if s else "Java 21 del sistema: no detectado")
                return 0
            if args.java_cmd == "install":
                info = install_managed_java21(paths, on_progress=_cli_progress)
                print(f"Java 21 instalado en: {info.executable} ({info.version_line})")
                return 0
        if cmd == "mods":
            lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
            pack = fetch_and_verify_pack_manifest(paths, lm)
            if args.mods_cmd == "list":
                ov = list_mods_overview(paths, pack)
                print(f"Mods obligatorios del modpack: {ov.required_count}")
                print(f"Mods opcionales ({len(ov.optional_mods)}):")
                for mod in ov.optional_mods:
                    state = "ACTIVO" if mod.enabled else ("DESACTIVADO" if mod.installed else "NO DESCARGADO")
                    print(f"  [{state:13s}] {mod.filename}")
                print(f"Tus mods extra ({len(ov.user_extra_mods)}):")
                for name in ov.user_extra_mods:
                    print(f"  + {name}")
                return 0
            if args.mods_cmd == "enable":
                ok, msg = set_optional_mod_enabled(paths, pack, args.filename, True)
                print(msg)
                return 0 if ok else 1
            if args.mods_cmd == "disable":
                ok, msg = set_optional_mod_enabled(paths, pack, args.filename, False)
                print(msg)
                return 0 if ok else 1
        if cmd == "config":
            settings = load_settings(paths.config_file)
            if args.cfg_cmd == "show":
                for k, v in settings.to_dict().items():
                    print(f"  {k}: {v}")
                return 0
            if args.cfg_cmd == "set-ram":
                if not (MIN_RAM_MB <= args.ram_mb <= MAX_RAM_MB):
                    raise ValueError(f"La RAM debe estar entre {MIN_RAM_MB} y {MAX_RAM_MB} MB.")
                settings.ram_mb = args.ram_mb
                save_settings(paths.config_file, settings)
                print(f"RAM actualizada a {settings.ram_mb} MB.")
                return 0
            if args.cfg_cmd == "set-jvm":
                tokens = list(args.jvm_args)
                if tokens and tokens[0] == "--":
                    tokens = tokens[1:]
                raw_jvm = " ".join(tokens).strip()
                validate_extra_jvm_args(raw_jvm)
                settings.extra_jvm_args = raw_jvm
                save_settings(paths.config_file, settings)
                print(f"Argumentos extra de Java guardados: {settings.extra_jvm_args!r}")
                return 0
            if args.cfg_cmd == "set-java":
                settings.custom_java_path = args.path.strip()
                save_settings(paths.config_file, settings)
                print(f"Ruta Java personalizada guardada: {settings.custom_java_path or '(automático)'}")
                return 0
            if args.cfg_cmd == "set-wayland":
                settings.wayland_mode = args.mode
                save_settings(paths.config_file, settings)
                print(f"Modo gráfico Wayland guardado: {settings.wayland_mode}")
                return 0
            if args.cfg_cmd == "set-gpu":
                settings.gpu_mode = args.mode
                save_settings(paths.config_file, settings)
                _, label = apply_gpu_env({}, gpu_mode=settings.gpu_mode)
                print(f"Modo GPU guardado: {settings.gpu_mode} ({label})")
                return 0
            if args.cfg_cmd == "set-low-memory":
                was_enabled = settings.effective_low_memory()
                settings.low_memory = None if args.mode == "auto" else (args.mode == "on")
                if not was_enabled and settings.effective_low_memory():
                    reset_low_memory_heavy_overrides(paths)
                save_settings(paths.config_file, settings)
                print(
                    f"Modo de poca memoria guardado: {args.mode} "
                    f"(efectivo: {'ACTIVO' if settings.effective_low_memory() else 'inactivo'})."
                )
                return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
