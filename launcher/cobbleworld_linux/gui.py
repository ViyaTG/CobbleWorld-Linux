"""Native GTK 3 GUI for CobbleWorld Launcher Linux (100% shared core)."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from . import __version__
from .auth import (
    get_discord_private_service_notice,
    load_saved_microsoft_session,
    login_microsoft_interactive,
    logout_microsoft,
    make_offline_account,
)
from .config import LauncherSettings, load_settings, save_settings, validate_extra_jvm_args
from .constants import DEFAULT_RAM_MB, MAX_RAM_MB, MIN_RAM_MB
from .gpu import apply_gpu_env, detect_gpus
from .installer_core import prepare_full_installation
from .java_runtime import ensure_java21, find_managed_java21, find_system_java21, install_managed_java21
from .keyring import detect_keyring, forget_all_accounts
from .launch import find_latest_crash_report, launch_game, open_path_in_desktop
from .lowmem import get_system_ram_mb, reset_low_memory_heavy_overrides, should_auto_enable_low_memory
from .manifest import LauncherManifest, PackManifest, fetch_and_verify_launcher_manifest, fetch_and_verify_pack_manifest
from .mods import list_mods_overview, set_optional_mod_enabled
from .news import NewsFeed, fetch_news_feed, has_unread_news, is_safe_https_url, mark_news_seen
from .optimizer import (
    OptimizerProfileInfo,
    apply_profile,
    get_active_profile_name,
    list_profiles,
    restore_original_configs,
)
from .paths import LauncherPaths
from .status import ping_minecraft_server

CSS_STYLE = b"""
window {
    background-color: #071526;
    color: #E0F2FE;
}
notebook > header {
    background-color: #0B1F38;
    border-bottom: 1px solid #1E3A5F;
}
notebook > header tab {
    padding: 8px 16px;
    color: #93C5FD;
}
notebook > header tab:checked {
    color: #FFFFFF;
    border-bottom: 2px solid #38BDF8;
}
.card {
    background-color: #0E243F;
    border: 1px solid #1E3A5F;
    border-radius: 10px;
    padding: 14px;
}
.title-label {
    font-size: 20px;
    font-weight: bold;
    color: #F0F9FF;
}
.muted-label {
    color: #94A3B8;
    font-size: 12px;
}
.play-btn {
    background-image: none;
    background-color: #0284C7;
    color: #FFFFFF;
    font-size: 15px;
    font-weight: bold;
    padding: 12px 24px;
    border-radius: 8px;
}
.play-btn:hover {
    background-color: #0EA5E9;
}
.danger-btn {
    background-image: none;
    background-color: #991B1B;
    color: #FFFFFF;
    border-radius: 6px;
}
"""


def launch_gui(paths: LauncherPaths) -> int:
    try:
        import gi

        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk
    except Exception as exc:
        print(
            f"No se pudo cargar la interfaz GTK 3 ({exc}).\n"
            "Instala PyGObject/GTK3 (Arch: python-gobject gtk3 | Debian/Ubuntu: python3-gi gir1.2-gtk-3.0)\n"
            "o utiliza la CLI completa: cobbleworld-linux --help",
            file=sys.stderr,
        )
        return 1

    paths.ensure_dirs()

    provider = Gtk.CssProvider()
    provider.load_from_data(CSS_STYLE)
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    class CobbleWorldWindow(Gtk.Window):
        def __init__(self) -> None:
            super().__init__(title=f"CobbleWorld Launcher Linux v{__version__} ({paths.mode})")
            self.set_default_size(860, 620)
            self.set_border_width(12)

            self.settings: LauncherSettings = load_settings(paths.config_file)
            self.launcher_manifest: LauncherManifest | None = None
            self.pack_manifest: PackManifest | None = None
            self.news_feed: NewsFeed | None = None
            self.optimizer_profiles: list[OptimizerProfileInfo] = []
            self.busy = False

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            self.add(root)

            # Header bar
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title = Gtk.Label(label="CobbleWorld Launcher para Linux")
            title.set_xalign(0.0)
            title.get_style_context().add_class("title-label")
            self.subtitle = Gtk.Label(
                label=f"Modo: {paths.mode.upper()}  |  Carpeta: {paths.game_dir}"
            )
            self.subtitle.set_xalign(0.0)
            self.subtitle.get_style_context().add_class("muted-label")
            title_box.pack_start(title, False, False, 0)
            title_box.pack_start(self.subtitle, False, False, 0)
            header.pack_start(title_box, True, True, 0)

            self.server_label = Gtk.Label(label="Comprobando servidor...")
            self.server_label.get_style_context().add_class("muted-label")
            header.pack_end(self.server_label, False, False, 0)
            root.pack_start(header, False, False, 0)

            # Notebook tabs
            self.notebook = Gtk.Notebook()
            root.pack_start(self.notebook, True, True, 0)

            self._build_play_tab()
            self._build_news_tab()
            self._build_mods_tab()
            self._build_settings_tab()
            self.notebook.connect("switch-page", self._on_switch_page)

            # Footer progress
            self.progress_bar = Gtk.ProgressBar()
            self.progress_bar.set_show_text(True)
            self.progress_bar.set_text("Listo")
            root.pack_start(self.progress_bar, False, False, 0)

            self.connect("destroy", Gtk.main_quit)
            self.show_all()
            self._refresh_initial_state()

        # ---- Tabs ----
        def _build_play_tab(self) -> None:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_border_width(12)

            # Account card
            acc_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            acc_card.get_style_context().add_class("card")
            acc_hdr = Gtk.Label(label="Cuenta y autenticación")
            acc_hdr.set_xalign(0.0)
            acc_card.pack_start(acc_hdr, False, False, 0)

            self.account_status_label = Gtk.Label(label="Comprobando sesión...")
            self.account_status_label.set_xalign(0.0)
            acc_card.pack_start(self.account_status_label, False, False, 0)

            acc_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_ms_login = Gtk.Button(label="Iniciar sesión Microsoft (Premium)")
            self.btn_ms_login.connect("clicked", self._on_ms_login)
            self.btn_ms_logout = Gtk.Button(label="Cerrar sesión Microsoft")
            self.btn_ms_logout.connect("clicked", self._on_ms_logout)
            acc_btns.pack_start(self.btn_ms_login, False, False, 0)
            acc_btns.pack_start(self.btn_ms_logout, False, False, 0)
            acc_card.pack_start(acc_btns, False, False, 0)

            off_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            off_row.pack_start(Gtk.Label(label="Usuario local/offline:"), False, False, 0)
            self.offline_entry = Gtk.Entry()
            self.offline_entry.set_placeholder_text("NombreMinecraft (3-16 caracteres)")
            self.offline_entry.set_text(self.settings.offline_username)
            off_row.pack_start(self.offline_entry, True, True, 0)
            self.chk_use_offline = Gtk.CheckButton(label="Usar modo offline")
            self.chk_use_offline.set_active(self.settings.account_mode == "offline")
            self.chk_use_offline.connect("toggled", self._on_offline_toggled)
            off_row.pack_start(self.chk_use_offline, False, False, 0)
            acc_card.pack_start(off_row, False, False, 0)

            discord_note = Gtk.Label(label=get_discord_private_service_notice())
            discord_note.set_line_wrap(True)
            discord_note.set_xalign(0.0)
            discord_note.get_style_context().add_class("muted-label")
            acc_card.pack_start(discord_note, False, False, 0)
            box.pack_start(acc_card, False, False, 0)

            # Pack status & actions
            pack_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pack_card.get_style_context().add_class("card")
            self.pack_info_label = Gtk.Label(label="Consultando manifiesto firmado launcher.json...")
            self.pack_info_label.set_xalign(0.0)
            pack_card.pack_start(self.pack_info_label, False, False, 0)

            action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            self.btn_play = Gtk.Button(label="JUGAR COBBLEWORLD")
            self.btn_play.get_style_context().add_class("play-btn")
            self.btn_play.connect("clicked", self._on_play)
            self.btn_sync = Gtk.Button(label="Actualizar / Sincronizar")
            self.btn_sync.connect("clicked", lambda _w: self._run_sync(repair=False))
            action_row.pack_start(self.btn_play, True, True, 0)
            action_row.pack_start(self.btn_sync, False, False, 0)
            pack_card.pack_start(action_row, False, False, 0)
            box.pack_start(pack_card, False, False, 0)

            # Activity log
            scroll = Gtk.ScrolledWindow()
            scroll.set_vexpand(True)
            self.log_view = Gtk.TextView()
            self.log_view.set_editable(False)
            self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            scroll.add(self.log_view)
            box.pack_start(scroll, True, True, 0)

            self.notebook.append_page(box, Gtk.Label(label="Jugar"))

        def _build_news_tab(self) -> None:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            box.set_border_width(12)

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.news_header_label = Gtk.Label(label="Cargando novedades oficiales de CobbleWorld...")
            self.news_header_label.set_xalign(0.0)
            top.pack_start(self.news_header_label, True, True, 0)
            btn_refresh = Gtk.Button(label="Actualizar novedades")
            btn_refresh.connect("clicked", lambda _w: self._load_news_async(force_online=True))
            top.pack_end(btn_refresh, False, False, 0)
            box.pack_start(top, False, False, 0)

            scroll = Gtk.ScrolledWindow()
            scroll.set_vexpand(True)
            self.news_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            scroll.add(self.news_list_box)
            box.pack_start(scroll, True, True, 0)

            self.news_tab_label = Gtk.Label(label="Novedades")
            self.news_page_index = self.notebook.append_page(box, self.news_tab_label)

        def _build_mods_tab(self) -> None:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            box.set_border_width(12)

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.mods_summary_label = Gtk.Label(label="Cargando lista de mods del modpack...")
            self.mods_summary_label.set_xalign(0.0)
            top_row.pack_start(self.mods_summary_label, True, True, 0)
            btn_reload = Gtk.Button(label="Recargar mods")
            btn_reload.connect("clicked", lambda _w: self._populate_mods())
            top_row.pack_end(btn_reload, False, False, 0)
            box.pack_start(top_row, False, False, 0)

            scroll = Gtk.ScrolledWindow()
            scroll.set_vexpand(True)
            self.mods_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            scroll.add(self.mods_list_box)
            box.pack_start(scroll, True, True, 0)

            self.extra_mods_label = Gtk.Label(label="")
            self.extra_mods_label.set_xalign(0.0)
            self.extra_mods_label.set_line_wrap(True)
            self.extra_mods_label.get_style_context().add_class("muted-label")
            box.pack_start(self.extra_mods_label, False, False, 0)

            self.notebook.append_page(box, Gtk.Label(label="Mods opcionales"))

        def _build_settings_tab(self) -> None:
            scroll = Gtk.ScrolledWindow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            box.set_border_width(12)
            scroll.add(box)

            # RAM
            ram_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            ram_card.get_style_context().add_class("card")
            self.ram_label = Gtk.Label(label=f"Memoria RAM para Minecraft: {self.settings.ram_mb} MB (Recomendado: {DEFAULT_RAM_MB} MB)")
            self.ram_label.set_xalign(0.0)
            ram_card.pack_start(self.ram_label, False, False, 0)
            self.ram_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, MIN_RAM_MB, MAX_RAM_MB, 512)
            self.ram_scale.set_value(self.settings.ram_mb)
            self.ram_scale.connect(
                "value-changed",
                lambda w: self.ram_label.set_text(
                    f"Memoria RAM para Minecraft: {int(w.get_value())} MB (Recomendado: {DEFAULT_RAM_MB} MB)"
                ),
            )
            ram_card.pack_start(self.ram_scale, False, False, 0)

            sys_ram_mb = get_system_ram_mb()
            sys_ram_gb = sys_ram_mb / 1024.0 if sys_ram_mb else 0.0
            self.chk_low_memory = Gtk.CheckButton(
                label="Modo de poca memoria (distancia 5, mods pesados off, mapa Xaero 120 regiones)"
            )
            self.chk_low_memory.set_active(self.settings.effective_low_memory())
            ram_card.pack_start(self.chk_low_memory, False, False, 0)
            if should_auto_enable_low_memory():
                lm_hint = f"Detectado {sys_ram_gb:.1f} GB de RAM: activado automáticamente (PCs de 8 GB o menos)."
            elif sys_ram_mb:
                lm_hint = f"RAM del sistema detectada: {sys_ram_gb:.1f} GB (desactivado por defecto; puedes activarlo manualmente)."
            else:
                lm_hint = "Ajuste de Launcher 1.1.5 para PCs con 8 GB de RAM o menos."
            low_mem_note = Gtk.Label(label=lm_hint)
            low_mem_note.set_xalign(0.0)
            low_mem_note.set_line_wrap(True)
            low_mem_note.get_style_context().add_class("muted-label")
            ram_card.pack_start(low_mem_note, False, False, 0)
            box.pack_start(ram_card, False, False, 0)

            # FPS Optimizer Profiles card
            opt_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            opt_card.get_style_context().add_class("card")
            opt_hdr = Gtk.Label(label="Perfiles de optimización FPS (100% cliente, activación manual)")
            opt_hdr.set_xalign(0.0)
            opt_card.pack_start(opt_hdr, False, False, 0)

            self.opt_status_label = Gtk.Label(label="Perfil activo: comprobando...")
            self.opt_status_label.set_xalign(0.0)
            self.opt_status_label.get_style_context().add_class("muted-label")
            opt_card.pack_start(self.opt_status_label, False, False, 0)

            opt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            opt_row.pack_start(Gtk.Label(label="Perfil:"), False, False, 0)
            self.opt_combo = Gtk.ComboBoxText()
            self.opt_combo.connect("changed", self._on_optimizer_selection_changed)
            opt_row.pack_start(self.opt_combo, True, True, 0)
            btn_opt_apply = Gtk.Button(label="Aplicar perfil")
            btn_opt_apply.connect("clicked", self._on_apply_optimizer_profile)
            btn_opt_restore = Gtk.Button(label="Restaurar originales")
            btn_opt_restore.connect("clicked", self._on_restore_optimizer_profile)
            btn_opt_dir = Gtk.Button(label="Abrir carpeta perfiles")
            btn_opt_dir.connect("clicked", lambda _w: open_path_in_desktop(paths.optimizer_dir))
            for b in (btn_opt_apply, btn_opt_restore, btn_opt_dir):
                opt_row.pack_start(b, False, False, 0)
            opt_card.pack_start(opt_row, False, False, 0)

            self.opt_desc_label = Gtk.Label(label="")
            self.opt_desc_label.set_xalign(0.0)
            self.opt_desc_label.set_line_wrap(True)
            self.opt_desc_label.get_style_context().add_class("muted-label")
            opt_card.pack_start(self.opt_desc_label, False, False, 0)
            box.pack_start(opt_card, False, False, 0)
            self._populate_optimizer_profiles()

            # Java & JVM args
            java_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            java_card.get_style_context().add_class("card")
            self.java_status_label = Gtk.Label(label="Comprobando Java 21...")
            self.java_status_label.set_xalign(0.0)
            java_card.pack_start(self.java_status_label, False, False, 0)

            java_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            java_row.pack_start(Gtk.Label(label="Java 21 propio (opcional):"), False, False, 0)
            self.java_path_entry = Gtk.Entry()
            self.java_path_entry.set_placeholder_text("Vacío = Adoptium Temurin 21 automático")
            self.java_path_entry.set_text(self.settings.custom_java_path)
            java_row.pack_start(self.java_path_entry, True, True, 0)
            btn_dl_java = Gtk.Button(label="Instalar Java 21")
            btn_dl_java.connect("clicked", self._on_install_java)
            java_row.pack_start(btn_dl_java, False, False, 0)
            java_card.pack_start(java_row, False, False, 0)

            jvm_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            jvm_row.pack_start(Gtk.Label(label="Argumentos extra de Java:"), False, False, 0)
            self.jvm_args_entry = Gtk.Entry()
            self.jvm_args_entry.set_placeholder_text("Ej: -XX:+UseZGC")
            self.jvm_args_entry.set_text(self.settings.extra_jvm_args)
            jvm_row.pack_start(self.jvm_args_entry, True, True, 0)
            java_card.pack_start(jvm_row, False, False, 0)

            wl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            wl_row.pack_start(Gtk.Label(label="Sesión gráfica Linux:"), False, False, 0)
            self.wayland_combo = Gtk.ComboBoxText()
            for opt in ("auto", "xwayland", "wayland"):
                self.wayland_combo.append(opt, opt)
            self.wayland_combo.set_active_id(self.settings.wayland_mode)
            wl_row.pack_start(self.wayland_combo, False, False, 0)

            wl_row.pack_start(Gtk.Label(label="GPU:"), False, False, 0)
            self.gpu_combo = Gtk.ComboBoxText()
            for opt, lbl in (("dedicated", "Dedicada (PRIME)"), ("auto", "Automática"), ("integrated", "Integrada")):
                self.gpu_combo.append(opt, lbl)
            self.gpu_combo.set_active_id(self.settings.gpu_mode)
            wl_row.pack_start(self.gpu_combo, False, False, 0)

            self.chk_auto_join = Gtk.CheckButton(label="Entrar directo al servidor CobbleWorld")
            self.chk_auto_join.set_active(self.settings.auto_join_server)
            wl_row.pack_start(self.chk_auto_join, False, False, 0)
            self.chk_close_play = Gtk.CheckButton(label="Cerrar launcher al iniciar")
            self.chk_close_play.set_active(self.settings.close_on_play)
            wl_row.pack_start(self.chk_close_play, False, False, 0)
            java_card.pack_start(wl_row, False, False, 0)

            gpu_info = detect_gpus()
            _, gpu_active = apply_gpu_env({}, gpu_mode=self.settings.gpu_mode, gpu_info=gpu_info)
            self.gpu_status_label = Gtk.Label(label=f"GPU detectada: {gpu_info.summary}  |  Activo: {gpu_active}")
            self.gpu_status_label.set_xalign(0.0)
            self.gpu_status_label.set_line_wrap(True)
            self.gpu_status_label.get_style_context().add_class("muted-label")
            java_card.pack_start(self.gpu_status_label, False, False, 0)
            box.pack_start(java_card, False, False, 0)

            # Maintenance buttons
            maint_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_save = Gtk.Button(label="Guardar ajustes")
            btn_save.connect("clicked", self._on_save_settings)
            btn_repair = Gtk.Button(label="Reparar instalación")
            btn_repair.connect("clicked", lambda _w: self._run_sync(repair=True))
            btn_folder = Gtk.Button(label="Abrir carpeta")
            btn_folder.connect("clicked", lambda _w: open_path_in_desktop(paths.game_dir))
            btn_log = Gtk.Button(label="Abrir último log")
            btn_log.connect("clicked", self._on_open_log)
            btn_forget = Gtk.Button(label="Olvidar cuentas")
            btn_forget.get_style_context().add_class("danger-btn")
            btn_forget.connect("clicked", self._on_forget_accounts)
            for b in (btn_save, btn_repair, btn_folder, btn_log, btn_forget):
                maint_row.pack_start(b, False, False, 0)
            box.pack_start(maint_row, False, False, 0)

            self.notebook.append_page(scroll, Gtk.Label(label="Ajustes y reparación"))

        # ---- Helpers ----
        def _append_log(self, text: str) -> None:
            def _do() -> bool:
                buf = self.log_view.get_buffer()
                end = buf.get_end_iter()
                buf.insert(end, text + "\n")
                return False

            GLib.idle_add(_do)

        def _set_progress(self, msg: str, frac: float) -> None:
            def _do() -> bool:
                self.progress_bar.set_fraction(max(0.0, min(1.0, frac)))
                self.progress_bar.set_text(msg)
                return False

            GLib.idle_add(_do)

        def _set_busy(self, busy: bool) -> None:
            self.busy = busy
            def _do() -> bool:
                self.btn_play.set_sensitive(not busy)
                self.btn_sync.set_sensitive(not busy)
                return False

            GLib.idle_add(_do)

        def _update_account_label(self) -> None:
            kr = detect_keyring()
            acc = load_saved_microsoft_session(client_id=self.settings.ms_client_id, auto_refresh=False)
            if self.settings.account_mode == "offline":
                user = self.settings.offline_username or "(sin nombre)"
                txt = f"Modo local/offline activo: {user}  |  Keyring: {kr.backend}"
            elif acc:
                txt = f"Sesión Microsoft activa: {acc.username}  |  Keyring: {kr.backend}"
            else:
                txt = f"Sin sesión Microsoft activa  |  Keyring: {kr.backend}"
            GLib.idle_add(self.account_status_label.set_text, txt)

        def _update_java_label(self) -> None:
            m = find_managed_java21(paths)
            s = find_system_java21()
            if m:
                txt = f"Java 21 gestionado listo: {m.executable}"
            elif s:
                txt = f"Java 21 del sistema detectado: {s.executable}"
            else:
                txt = "Java 21 no instalado aún (se descargará Adoptium Temurin 21 Linux automáticamente)."
            GLib.idle_add(self.java_status_label.set_text, txt)

        def _refresh_initial_state(self) -> None:
            self._update_account_label()
            self._update_java_label()

            def _worker() -> None:
                # Ping server
                st = ping_minecraft_server()
                if st.online:
                    GLib.idle_add(
                        self.server_label.set_text,
                        f"{st.host}: {st.players_online}/{st.players_max} jugadores ({st.latency_ms} ms)",
                    )
                else:
                    GLib.idle_add(self.server_label.set_text, f"{st.host}: sin conexión")

                # Fetch & verify manifests
                try:
                    lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
                    pack = fetch_and_verify_pack_manifest(paths, lm)
                    self.launcher_manifest = lm
                    self.pack_manifest = pack
                    GLib.idle_add(
                        self.pack_info_label.set_text,
                        f"Modpack {pack.version_id} verificado (Minisign OK) — Minecraft {pack.minecraft_version} + Fabric {pack.fabric_loader_version} ({len(pack.files)} archivos)",
                    )
                    self._append_log(f"Manifiesto verificado correctamente: pack {pack.version_id} (seq {lm.sequence}).")
                    GLib.idle_add(self._populate_mods)
                    self._load_news_async(force_online=False)
                except Exception as exc:
                    GLib.idle_add(self.pack_info_label.set_text, f"No se pudo verificar el manifiesto: {exc}")
                    self._append_log(f"Aviso manifiesto: {exc}")
                    self._load_news_async(force_online=False)

            threading.Thread(target=_worker, daemon=True).start()

        def _populate_mods(self) -> None:
            for child in self.mods_list_box.get_children():
                self.mods_list_box.remove(child)
            if not self.pack_manifest:
                self.mods_summary_label.set_text("Manifiesto no cargado todavía.")
                return
            ov = list_mods_overview(paths, self.pack_manifest)
            self.mods_summary_label.set_text(
                f"Mods obligatorios: {ov.required_count}  |  Mods opcionales: {len(ov.optional_mods)}"
            )
            for mod in ov.optional_mods:
                chk = Gtk.CheckButton(
                    label=f"{mod.filename}  ({'instalado' if mod.installed else 'pendiente de descarga'})"
                )
                chk.set_active(mod.enabled)
                chk.connect("toggled", self._on_toggle_optional_mod, mod.filename)
                self.mods_list_box.pack_start(chk, False, False, 0)
            if ov.user_extra_mods:
                self.extra_mods_label.set_text(
                    "Tus mods extra (el launcher no los modifica): " + ", ".join(ov.user_extra_mods)
                )
            else:
                self.extra_mods_label.set_text("No se detectaron mods extra del usuario en mods/.")
            self.mods_list_box.show_all()

        def _load_news_async(self, force_online: bool = False) -> None:
            def _worker() -> None:
                try:
                    url = self.launcher_manifest.news_url if self.launcher_manifest else ""
                    feed = fetch_news_feed(
                        paths,
                        news_url=url,
                        verify_signature=True,
                        allow_cached_fallback=not force_online,
                    )
                    self.news_feed = feed
                    GLib.idle_add(self._populate_news, feed)
                except Exception as exc:
                    GLib.idle_add(self.news_header_label.set_text, f"No se pudieron cargar las novedades: {exc}")

            threading.Thread(target=_worker, daemon=True).start()

        def _populate_news(self, feed: NewsFeed) -> None:
            for child in self.news_list_box.get_children():
                self.news_list_box.remove(child)
            unread = has_unread_news(paths, feed)
            self.news_tab_label.set_text("Novedades ●" if unread else "Novedades")
            self.news_header_label.set_text(f"Novedades oficiales de CobbleWorld ({len(feed.items)} publicaciones)")
            for item in feed.items:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                card.get_style_context().add_class("card")
                title_lbl = Gtk.Label()
                title_lbl.set_markup(
                    f"<b>{GLib.markup_escape_text(item.localized_title(self.settings.language))}</b>  "
                    f"<span foreground='#94A3B8'>({GLib.markup_escape_text(item.date)})</span>"
                )
                title_lbl.set_xalign(0.0)
                title_lbl.set_line_wrap(True)
                card.pack_start(title_lbl, False, False, 0)

                body_lbl = Gtk.Label(label=item.localized_body(self.settings.language))
                body_lbl.set_xalign(0.0)
                body_lbl.set_line_wrap(True)
                card.pack_start(body_lbl, False, False, 0)

                if is_safe_https_url(item.url):
                    link_btn = Gtk.LinkButton.new_with_label(item.url, item.url)
                    link_btn.set_halign(Gtk.Align.START)
                    card.pack_start(link_btn, False, False, 0)
                self.news_list_box.pack_start(card, False, False, 0)
            self.news_list_box.show_all()

        def _on_switch_page(self, _notebook: Gtk.Notebook, _page: Gtk.Widget, page_num: int) -> None:
            if page_num == self.news_page_index and self.news_feed is not None:
                mark_news_seen(paths, self.news_feed)
                self.news_tab_label.set_text("Novedades")

        def _populate_optimizer_profiles(self) -> None:
            self.optimizer_profiles = list_profiles(paths)
            active = get_active_profile_name(paths)
            self.opt_status_label.set_text(
                f"Estado actual: perfil '{active}' activo" if active else "Estado actual: configuración original (sin perfil aplicado)"
            )
            self.opt_combo.remove_all()
            for prof in self.optimizer_profiles:
                self.opt_combo.append(prof.name, f"{prof.title} ({prof.path.name})")
            if active:
                self.opt_combo.set_active_id(active)
            elif self.optimizer_profiles:
                self.opt_combo.set_active(0)
            self._on_optimizer_selection_changed(self.opt_combo)

        def _on_optimizer_selection_changed(self, combo: Gtk.ComboBoxText) -> None:
            sel = combo.get_active_id()
            prof = next((p for p in self.optimizer_profiles if p.name == sel), None)
            if prof:
                self.opt_desc_label.set_text(f"{prof.description}\nArchivo editable: {prof.path}")
            else:
                self.opt_desc_label.set_text("")

        def _on_apply_optimizer_profile(self, _widget: Gtk.Button) -> None:
            sel = self.opt_combo.get_active_id()
            if not sel:
                return
            try:
                changes = apply_profile(paths, sel, pack=self.pack_manifest)
                self.settings = load_settings(paths.config_file)
                self.jvm_args_entry.set_text(self.settings.extra_jvm_args)
                self._populate_optimizer_profiles()
                self._populate_mods()
                self._append_log(f"Perfil de optimización '{sel}' aplicado ({len(changes)} ajustes).")
                self._set_progress(f"Perfil '{sel}' aplicado.", 1.0)
            except Exception as exc:
                self._append_log(f"Error aplicando perfil '{sel}': {exc}")
                self._set_progress(f"Error: {exc}", 0.0)

        def _on_restore_optimizer_profile(self, _widget: Gtk.Button) -> None:
            try:
                changes = restore_original_configs(paths)
                self.settings = load_settings(paths.config_file)
                self.jvm_args_entry.set_text(self.settings.extra_jvm_args)
                self._populate_optimizer_profiles()
                self._populate_mods()
                self._append_log(f"Configuración original restaurada ({len(changes)} cambios).")
                self._set_progress("Configuración original restaurada.", 1.0)
            except Exception as exc:
                self._append_log(f"Error restaurando configuración: {exc}")
                self._set_progress(f"Error: {exc}", 0.0)

        # ---- Callbacks ----
        def _on_toggle_optional_mod(self, widget: Gtk.CheckButton, filename: str) -> None:
            if not self.pack_manifest:
                return
            try:
                _ok, msg = set_optional_mod_enabled(paths, self.pack_manifest, filename, widget.get_active())
                self._append_log(msg)
            except Exception as exc:
                self._append_log(f"Error cambiando mod {filename}: {exc}")

        def _on_offline_toggled(self, widget: Gtk.CheckButton) -> None:
            self.settings.account_mode = "offline" if widget.get_active() else "microsoft"
            self.settings.offline_username = self.offline_entry.get_text().strip()
            save_settings(paths.config_file, self.settings)
            self._update_account_label()

        def _on_ms_login(self, _widget: Gtk.Button) -> None:
            if self.busy:
                return
            self._set_busy(True)
            self._set_progress("Esperando inicio de sesión Microsoft en el navegador...", 0.2)

            def _worker() -> None:
                try:
                    acc = login_microsoft_interactive(
                        client_id=self.settings.ms_client_id,
                        on_url=lambda u: self._append_log(f"Abriendo navegador para Microsoft OAuth2: {u}"),
                    )
                    self.settings.account_mode = "microsoft"
                    save_settings(paths.config_file, self.settings)
                    GLib.idle_add(self.chk_use_offline.set_active, False)
                    self._update_account_label()
                    self._append_log(f"Sesión Microsoft iniciada: {acc.username}")
                    self._set_progress(f"Sesión iniciada: {acc.username}", 1.0)
                except Exception as exc:
                    self._append_log(f"Error Microsoft login: {exc}")
                    self._set_progress("Error en inicio de sesión", 0.0)
                finally:
                    self._set_busy(False)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_ms_logout(self, _widget: Gtk.Button) -> None:
            logout_microsoft()
            self._update_account_label()
            self._append_log("Sesión Microsoft eliminada del keyring.")

        def _on_save_settings(self, _widget: Gtk.Button) -> None:
            try:
                jvm_raw = self.jvm_args_entry.get_text().strip()
                validate_extra_jvm_args(jvm_raw)
                self.settings.ram_mb = int(self.ram_scale.get_value())
                self.settings.extra_jvm_args = jvm_raw
                self.settings.custom_java_path = self.java_path_entry.get_text().strip()
                self.settings.wayland_mode = self.wayland_combo.get_active_id() or "auto"
                self.settings.gpu_mode = self.gpu_combo.get_active_id() or "dedicated"
                was_low_mem = self.settings.effective_low_memory()
                self.settings.low_memory = self.chk_low_memory.get_active()
                if not was_low_mem and self.settings.effective_low_memory():
                    reset_low_memory_heavy_overrides(paths)
                self.settings.auto_join_server = self.chk_auto_join.get_active()
                self.settings.close_on_play = self.chk_close_play.get_active()
                self.settings.offline_username = self.offline_entry.get_text().strip()
                save_settings(paths.config_file, self.settings)
                gpu_info = detect_gpus()
                _, gpu_active = apply_gpu_env({}, gpu_mode=self.settings.gpu_mode, gpu_info=gpu_info)
                self.gpu_status_label.set_text(f"GPU detectada: {gpu_info.summary}  |  Activo: {gpu_active}")
                self._append_log("Ajustes guardados correctamente.")
                self._set_progress("Ajustes guardados.", 1.0)
            except Exception as exc:
                self._append_log(f"Error en ajustes: {exc}")
                self._set_progress(f"Error: {exc}", 0.0)

        def _on_install_java(self, _widget: Gtk.Button) -> None:
            if self.busy:
                return
            self._set_busy(True)

            def _worker() -> None:
                try:
                    info = install_managed_java21(paths, on_progress=self._set_progress)
                    self._append_log(f"Java 21 instalado: {info.executable} ({info.version_line})")
                    self._update_java_label()
                except Exception as exc:
                    self._append_log(f"Error instalando Java 21: {exc}")
                    self._set_progress("Error instalando Java 21", 0.0)
                finally:
                    self._set_busy(False)

            threading.Thread(target=_worker, daemon=True).start()

        def _run_sync(self, repair: bool) -> None:
            if self.busy:
                return
            self._set_busy(True)

            def _worker() -> None:
                try:
                    lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=False)
                    pack = fetch_and_verify_pack_manifest(paths, lm)
                    self.launcher_manifest = lm
                    self.pack_manifest = pack
                    pack_rep, mc_rep = prepare_full_installation(
                        paths, lm, pack, repair=repair, on_progress=self._set_progress
                    )
                    self._append_log(
                        f"{'Reparación' if repair else 'Sincronización'} finalizada: "
                        f"modpack(dl={pack_rep.downloaded}, ok={pack_rep.verified}, "
                        f"keep_edits={pack_rep.kept_edits}, bak={pack_rep.backed_up_edits}, "
                        f"once={pack_rep.kept_once}, del={pack_rep.removed}), "
                        f"mc/fabric(dl={mc_rep.downloaded}, ok={mc_rep.verified})."
                    )
                    GLib.idle_add(self._populate_mods)
                except Exception as exc:
                    self._append_log(f"Error en sincronización/reparación: {exc}")
                    self._set_progress("Error en sincronización", 0.0)
                finally:
                    self._set_busy(False)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_play(self, _widget: Gtk.Button) -> None:
            if self.busy:
                return
            self._on_save_settings(_widget)
            self._set_busy(True)

            def _worker() -> None:
                try:
                    if self.settings.account_mode == "offline":
                        account = make_offline_account(self.settings.offline_username)
                    else:
                        account = load_saved_microsoft_session(
                            client_id=self.settings.ms_client_id, auto_refresh=True
                        )
                        if not account:
                            raise RuntimeError(
                                "Inicia sesión con Microsoft o activa el modo offline con un nombre válido."
                            )

                    lm = fetch_and_verify_launcher_manifest(paths, verify_signature=True, allow_cached_fallback=True)
                    pack = fetch_and_verify_pack_manifest(paths, lm)
                    java_info = ensure_java21(
                        paths,
                        custom_java_path=self.settings.custom_java_path,
                        on_progress=self._set_progress,
                    )
                    self._update_java_label()
                    prepare_full_installation(paths, lm, pack, repair=False, on_progress=self._set_progress)
                    self._set_progress("Lanzando Minecraft 1.21.1 (Fabric)...", 1.0)
                    self._append_log(f"Iniciando Minecraft como {account.username} con {java_info.executable}...")
                    proc = launch_game(paths, self.settings, java_info, account, pack, launcher_manifest=lm, wait=False)
                    if self.settings.close_on_play:
                        GLib.idle_add(self.close)
                        return
                    code = proc.wait()
                    self._append_log(f"Minecraft finalizó (código {code}).")
                    if code != 0:
                        crash = find_latest_crash_report(paths)
                        if crash:
                            self._append_log(f"Crash report detectado: {crash}")
                except Exception as exc:
                    self._append_log(f"Error al lanzar: {exc}")
                    self._set_progress("Error al lanzar", 0.0)
                finally:
                    self._set_busy(False)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_open_log(self, _widget: Gtk.Button) -> None:
            if paths.game_log_file.is_file():
                open_path_in_desktop(paths.game_log_file)
            else:
                self._append_log("Aún no existe launcher-game.log: inicia el juego al menos una vez.")

        def _on_forget_accounts(self, _widget: Gtk.Button) -> None:
            forget_all_accounts()
            self._update_account_label()
            self._append_log("Cuentas borradas del keyring del sistema.")

    win = CobbleWorldWindow()
    Gtk.main()
    return 0
