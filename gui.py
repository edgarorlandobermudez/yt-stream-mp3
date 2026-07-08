#!/usr/bin/env python3
"""
gui.py — Interfaz gráfica para yt-stream-mp3
Requiere:  pip install customtkinter
Ejecutar:  python3 gui.py
"""

import threading
import subprocess
import sys
import os
from pathlib import Path
import customtkinter as ctk
from tkinter import filedialog, messagebox, ttk

from settings_store import (
    DEFAULT_MAX_PATH_LENGTH,
    DEFAULT_LAST_SOURCE,
    DEFAULT_LAST_QUALITY,
    load_last_playlist_folder,
    load_last_limit,
    load_recent_output_dirs,
    load_recent_limits,
    load_output_dir,
    load_last_source,
    load_last_quality,
    load_max_path_length,
    save_last_limit,
    save_last_playlist_folder,
    save_output_dir,
    save_last_source,
    save_last_quality,
    save_max_path_length,
)

# Motor de descarga
from yt_mp3 import (
    MAX_SAFE_PATH_LENGTH,
    _cleanup_temp_source_files,
    _determine_dest_dir,
    _extract_flat,
    _incremental_setup,
    _parse_artist_title,
    _rename_id_files,
    _safe_track_path,
    _save_manifest,
    set_max_safe_path_length,
    _write_id3_tags,
)
import yt_dlp

# Spotify resolver (no requiere API keys)
try:
    from spotify_resolver import (
        is_spotify_url,
        parse_spotify_url,
        playlist_info_and_tracks,
        track_from_id,
        album_tracks_from_id,
    )
    import requests as _req
    _SPOTIFY_AVAILABLE = True
except ImportError:
    _SPOTIFY_AVAILABLE = False

try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Configuración visual
# ---------------------------------------------------------------------------
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

ACCENT   = "#e53935"
ACCENT2  = "#ff6f61"
BG       = "#0f0f12"
SURFACE  = "#1a1a22"
CARD     = "#22222e"
BORDER   = "#2e2e3e"
TEXT     = "#f0f0f5"
MUTED    = "#8888aa"
GREEN    = "#4caf7d"
SPOTIFY  = "#1db954"   # Spotify brand green
SPOTIFY2 = "#1ed760"

QUALITY_OPTIONS = {
    "64": "64 kbps — Bajo",
    "128": "128 kbps — Normal",
    "192": "192 kbps — Alta",
    "256": "256 kbps — Muy alta",
    "320": "320 kbps — Máxima",
}

DOWNLOADS_DEFAULT = Path(__file__).parent / "descargas"


# ---------------------------------------------------------------------------
# Lógica de descarga (hilo separado)
# ---------------------------------------------------------------------------


def _write_spotify_tags_gui(path: Path, track: dict, track_number: int | None = None) -> None:
    """Escribe tags ID3 desde metadatos Spotify, incluyendo portada de álbum."""
    try:
        from mutagen.id3 import (
            ID3, ID3NoHeaderError, TIT2, TPE1, TALB, TDRC, TRCK, APIC,
        )
        try:
            tags = ID3(str(path))
        except ID3NoHeaderError:
            tags = ID3()
        name = track.get('name', '')
        artist = track.get('artist', '')
        album = track.get('album_name', '')
        year = track.get('year', '') or (
            track.get('release_date', '')[:4] if track.get('release_date') else ''
        )
        if name:
            tags['TIT2'] = TIT2(encoding=3, text=name)
        if artist:
            tags['TPE1'] = TPE1(encoding=3, text=artist)
        if album:
            tags['TALB'] = TALB(encoding=3, text=album)
        if year:
            tags['TDRC'] = TDRC(encoding=3, text=year)
        if track_number:
            tags['TRCK'] = TRCK(encoding=3, text=str(track_number))
        cover_url = track.get('cover_url')
        if cover_url and _SPOTIFY_AVAILABLE:
            try:
                resp = _req.get(cover_url, timeout=10)
                if resp.ok:
                    mime = resp.headers.get('content-type', 'image/jpeg').split(';')[0].strip()
                    tags['APIC:'] = APIC(
                        encoding=3, mime=mime, type=3, desc='Cover', data=resp.content
                    )
            except Exception:
                pass
        tags.save(str(path))
    except Exception:
        pass


def run_spotify_download(url, quality, limit, playlist_folder, output_dir,
                         on_log, on_progress, on_track_done, on_finish,
                         stop_event: threading.Event | None = None,
                         max_path_length=MAX_SAFE_PATH_LENGTH):
    """Descarga una canción/álbum/playlist de Spotify buscando en YouTube."""
    set_max_safe_path_length(max_path_length)
    if not _SPOTIFY_AVAILABLE:
        on_log("❌ spotify_resolver no disponible. Instala: pip install requests")
        on_finish(0)
        return

    if stop_event and stop_event.is_set():
        on_log("⏹ Descarga detenida")
        on_finish(0)
        return

    on_log("🟢 Resolviendo en Spotify…")
    parsed = parse_spotify_url(url)
    if not parsed:
        on_log("❌ URL de Spotify inválida.")
        on_finish(0)
        return

    kind, sid = parsed
    playlist_name: str | None = None
    try:
        if kind == 'playlist':
            playlist_name, tracks = playlist_info_and_tracks(sid)
            on_log(f"🎵 Playlist: {playlist_name} — {len(tracks)} canciones")
        elif kind == 'track':
            track = track_from_id(sid)
            tracks = [track]
            on_log(f"🎵 Canción: {track.get('artist')} - {track.get('name')}")
        elif kind == 'album':
            tracks = album_tracks_from_id(sid)
            playlist_name = tracks[0].get('album_name') if tracks else None
            on_log(f"💿 Álbum: {playlist_name} — {len(tracks)} canciones")
        else:
            on_log(f"❌ Tipo de Spotify no soportado: {kind}")
            on_finish(0)
            return
    except Exception as exc:
        on_log(f"❌ Error al resolver Spotify: {exc}")
        on_finish(0)
        return

    if limit:
        tracks = tracks[:limit]

    total = len(tracks)
    if not total:
        on_log("⚠ No se encontraron canciones.")
        on_finish(0)
        return

    is_col = total > 1
    flat_info = {"title": playlist_name} if playlist_name else {}
    dest_dir = _determine_dest_dir(output_dir, is_col, playlist_folder, flat_info)

    ok = 0
    for idx, track in enumerate(tracks, start=1):
        if stop_event and stop_event.is_set():
            on_log("⏹ Descarga detenida por el usuario")
            on_finish(ok)
            return

        artist = track.get('artist', '')
        name = track.get('name', '')
        query = f"ytsearch1:{artist} - {name}"
        on_log(f"🔍 [{idx}/{total}] {artist} - {name}")

        current = {"last_file": None}

        def progress_hook(d, _idx=idx, _total=total):
            if stop_event and stop_event.is_set():
                raise yt_dlp.utils.DownloadCancelled("Detenida")
            if d["status"] == "downloading":
                downloaded = d.get("downloaded_bytes", 0)
                total_b = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                speed = d.get("speed") or 0
                if total_b:
                    pct = downloaded / total_b * 100
                    global_pct = ((_idx - 1) / _total * 100 + pct / _total)
                    on_progress(global_pct, _idx, _total, speed / 1024)
            elif d["status"] == "finished":
                on_log("  ✅ Convirtiendo a MP3…")

        opts: dict = {
            "format": "bestaudio/best",
            "outtmpl": str(output_dir / "%(id)s.%(ext)s"),
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": quality},
                {"key": "FFmpegMetadata", "add_metadata": True},
            ],
            "progress_hooks": [progress_hook],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "ignoreerrors": True,
        }

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(query, download=True) or {}
        except yt_dlp.utils.DownloadCancelled:
            on_log("⏹ Descarga detenida por el usuario")
            on_finish(ok)
            return
        except Exception as exc:
            on_log(f"  ⚠ Error: {artist} - {name}: {exc}")
            continue

        entries = list(info.get("entries") or [])
        entry = next((e for e in entries if e), None) or (info if info.get("id") else None)
        if not entry:
            on_log(f"  ⚠ No encontrado en YouTube: {artist} - {name}")
            continue

        video_id = entry.get("id", "")
        tmp_mp3 = output_dir / f"{video_id}.mp3"
        if not tmp_mp3.exists():
            on_log(f"  ⚠ Archivo no generado: {artist} - {name}")
            continue

        try:
            new_path = _safe_track_path(dest_dir, artist, name)
        except ValueError as exc:
            on_log(f"  ⚠ {exc}")
            continue
        counter = 1
        while new_path.exists() and new_path != tmp_mp3:
            try:
                new_path = _safe_track_path(dest_dir, artist, name, counter=counter)
            except ValueError as exc:
                on_log(f"  ⚠ {exc}")
                break
            counter += 1
        else:
            tmp_mp3.rename(new_path)
            _write_spotify_tags_gui(new_path, track, idx if is_col else None)
            _cleanup_temp_source_files(output_dir, video_id)

            size_mb = round(new_path.stat().st_size / 1_048_576, 1)
            on_track_done(artist, name, size_mb, str(new_path))
            ok += 1

    label = "Playlist" if kind == "playlist" else ("Álbum" if kind == "album" else "Canción")
    on_log(f"🎉 {label} de Spotify: {ok}/{total} descargadas")
    on_finish(ok)

def run_download(url, quality, limit, playlist_folder, output_dir,
                 on_log, on_progress, on_track_done, on_finish,
                 max_path_length=MAX_SAFE_PATH_LENGTH):
    """Ejecuta la descarga en un hilo separado y envía callbacks a la GUI."""
    set_max_safe_path_length(max_path_length)
    try:
        on_log(f"🔍 Analizando URL…")
        flat_info, flat_entries = _extract_flat(url, limit)
        total = len(flat_entries)
        is_playlist = total > 1
        effective = min(total, limit) if (limit and total) else (total or 1)

        if is_playlist:
            suffix = " (limitado)" if limit and limit < total else ""
            on_log(f"📋 Playlist: {effective} canciones{suffix}")
        else:
            on_log("🎵 Video individual detectado")

        # Determinar carpeta destino y preparar descarga incremental
        dest_dir = _determine_dest_dir(output_dir, is_playlist, playlist_folder, flat_info)

        archive_path = None
        manifest: dict[str, str] = {}
        already_have: set[str] = set()

        if flat_entries:
            manifest, already_have, archive_path = _incremental_setup(
                dest_dir, flat_entries, output_dir=output_dir, log_fn=on_log,
            )
            to_download = effective - len(already_have)

            if to_download <= 0:
                on_log("✔ Todas las canciones ya están descargadas")
                if archive_path:
                    archive_path.unlink(missing_ok=True)
                on_finish(0)
                return
        else:
            to_download = effective

        current = {"index": 0, "last_file": None}

        def progress_hook(d):
            if d["status"] == "downloading":
                fname = d.get("filename")
                if fname and fname != current["last_file"]:
                    current["last_file"] = fname
                    current["index"] += 1
                    on_log(f"⬇  [{current['index']}/{to_download}] descargando…")

                downloaded = d.get("downloaded_bytes", 0)
                total_b = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                speed = d.get("speed") or 0
                if total_b:
                    pct = downloaded / total_b * 100
                    speed_kb = speed / 1024
                    global_pct = ((current["index"] - 1) / to_download * 100
                                  + pct / to_download)
                    on_progress(global_pct, current["index"], to_download, speed_kb)
            elif d["status"] == "finished":
                on_log("  ✅ Convirtiendo a MP3…")

        outtmpl = str(output_dir / "%(id)s.%(ext)s")
        opts = {
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "postprocessors": [
                {"key": "FFmpegExtractAudio",
                 "preferredcodec": "mp3", "preferredquality": quality},
                {"key": "FFmpegMetadata", "add_metadata": True},
            ],
            "progress_hooks": [progress_hook],
            "quiet": True,
            "no_warnings": True,
            "ignoreerrors": True,
        }
        if limit:
            opts["playlistend"] = limit
        if archive_path:
            opts["download_archive"] = str(archive_path)

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True) or {}

        # list() fuerza materialización de LazyList/generadores de yt-dlp
        entries = list(info.get("entries") or []) if is_playlist else [info]
        entries = [e for e in entries if e]

        ok = 0
        for idx, entry in enumerate(entries, start=1):
            video_id = entry.get("id", "")
            tmp_mp3 = output_dir / f"{video_id}.mp3"
            if not tmp_mp3.exists():
                continue

            artist, title = _parse_artist_title(entry)
            try:
                new_path = _safe_track_path(dest_dir, artist, title)
            except ValueError as exc:
                on_log(f"  ⚠ {exc}")
                continue
            counter = 1
            while new_path.exists() and new_path != tmp_mp3:
                try:
                    new_path = _safe_track_path(dest_dir, artist, title, counter=counter)
                except ValueError as exc:
                    on_log(f"  ⚠ {exc}")
                    break
                counter += 1
            else:
                tmp_mp3.rename(new_path)
                _write_id3_tags(new_path, entry, idx if is_playlist else None)
                _cleanup_temp_source_files(output_dir, video_id)

                # Registrar en manifiesto
                manifest[video_id] = str(new_path.relative_to(dest_dir))
                _save_manifest(dest_dir, manifest)

                size_mb = round(new_path.stat().st_size / 1_048_576, 1)
                on_track_done(artist, title, size_mb, str(new_path))
                ok += 1

        # Safety net: renombrar archivos huérfanos con nombre de video ID
        orphans, manifest = _rename_id_files(
            output_dir, dest_dir, manifest, is_playlist, log_fn=on_log,
            flat_entries=flat_entries,
        )
        ok += orphans

        if archive_path:
            archive_path.unlink(missing_ok=True)

        skipped = len(already_have)
        if is_playlist and skipped:
            msg = f"🎉 Listo: {ok} nuevas, {skipped} existentes — {ok + skipped}/{effective} total"
        elif is_playlist:
            msg = f"🎉 Listo: {ok}/{effective} canciones"
        else:
            msg = "🎧 Descarga completada"
        on_log(msg)
        on_finish(ok)

    except Exception as exc:
        on_log(f"❌ Error: {exc}")
        on_finish(0)


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("🎵 yt-stream-mp3")
        self.geometry("720x820")
        self.minsize(560, 640)
        self.configure(fg_color=BG)

        self._output_dir = load_output_dir(DOWNLOADS_DEFAULT)
        self._output_dir.mkdir(exist_ok=True)
        self._downloading = False
        self._files: list[dict] = []
        self._source = load_last_source() or DEFAULT_LAST_SOURCE
        self._stop_event = threading.Event()
        self._max_path_length = load_max_path_length()
        self._quality = load_last_quality()
        self._limit = load_last_limit()
        self._recent_limits = load_recent_limits()
        self._recent_output_dirs = load_recent_output_dirs()
        self._playlist_folder = load_last_playlist_folder()

        self._build_ui()
        self._load_files()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # ── Header ──────────────────────────────────────────────────────
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, padx=24, pady=(20, 4), sticky="ew")
        ctk.CTkLabel(hdr, text="🎵 yt-stream-mp3",
                     font=ctk.CTkFont(size=26, weight="bold"),
                     text_color=TEXT).pack(side="left")
        ctk.CTkLabel(hdr, text="Descargador de MP3",
                     font=ctk.CTkFont(size=13), text_color=MUTED).pack(
                         side="left", padx=(12, 0), pady=(6, 0))

        # ── Form card ───────────────────────────────────────────────────
        form = ctk.CTkFrame(self, fg_color=CARD,
                            corner_radius=12, border_width=1,
                            border_color=BORDER)
        form.grid(row=1, column=0, padx=24, pady=8, sticky="ew")
        form.grid_columnconfigure((0, 1, 2), weight=1)

        # ── Source selector (YouTube / Spotify) ─────────────────────────
        src_row = ctk.CTkFrame(form, fg_color="transparent")
        src_row.grid(row=0, column=0, columnspan=3, padx=18, pady=(14, 6), sticky="w")
        ctk.CTkLabel(src_row, text="Fuente:", text_color=MUTED,
                     font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 10))
        self.btn_yt = ctk.CTkButton(
            src_row, text="▶ YouTube", width=120, height=30,
            fg_color=ACCENT, hover_color=ACCENT2, text_color="white",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._set_source('youtube'))
        self.btn_yt.pack(side="left", padx=2)
        self.btn_sp = ctk.CTkButton(
            src_row, text="🟢 Spotify", width=120, height=30,
            fg_color=SURFACE, hover_color=BORDER, text_color=MUTED,
            border_width=1, border_color=BORDER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._set_source('spotify'))
        self.btn_sp.pack(side="left", padx=2)
        if not _SPOTIFY_AVAILABLE:
            self.btn_sp.configure(state="disabled", text="🟢 Spotify (instala requests)")

        # URL
        self.url_label = ctk.CTkLabel(form, text="URL de YouTube (video o playlist)",
                     text_color=MUTED, font=ctk.CTkFont(size=12))
        self.url_label.grid(row=1, column=0, columnspan=3,
                            padx=18, pady=(4, 2), sticky="w")
        self.url_entry = ctk.CTkEntry(
            form, placeholder_text="https://www.youtube.com/watch?v=…",
            height=40, fg_color=SURFACE, border_color=BORDER,
            text_color=TEXT, font=ctk.CTkFont(size=13))
        self.url_entry.grid(row=2, column=0, columnspan=3,
                            padx=18, pady=(0, 10), sticky="ew")
        self.url_entry.bind("<Return>", lambda _: self._start_download())

        # Calidad
        ctk.CTkLabel(form, text="Calidad", text_color=MUTED,
                     font=ctk.CTkFont(size=12)
                     ).grid(row=3, column=0, padx=18, pady=(0, 2), sticky="w")
        self.quality_var = ctk.StringVar(value=QUALITY_OPTIONS.get(self._quality, QUALITY_OPTIONS[DEFAULT_LAST_QUALITY]))
        self.quality_menu = ctk.CTkOptionMenu(
            form,
            values=list(QUALITY_OPTIONS.values()),
            variable=self.quality_var,
            fg_color=SURFACE, button_color=ACCENT,
            button_hover_color=ACCENT2, text_color=TEXT,
            font=ctk.CTkFont(size=12),
            command=self._persist_quality)
        self.quality_menu.grid(row=4, column=0, padx=18,
                               pady=(0, 12), sticky="ew")

        # Límite
        ctk.CTkLabel(form, text="Límite de canciones",
                     text_color=MUTED, font=ctk.CTkFont(size=12)
                     ).grid(row=3, column=1, padx=8, pady=(0, 2), sticky="w")
        self.limit_entry = ctk.CTkEntry(
            form, placeholder_text="Sin límite",
            height=36, fg_color=SURFACE, border_color=BORDER,
            text_color=TEXT, font=ctk.CTkFont(size=12))
        if self._limit:
            self.limit_entry.insert(0, str(self._limit))
        self.limit_entry.grid(row=4, column=1, padx=8,
                              pady=(0, 12), sticky="ew")
        self.limit_entry.bind("<FocusOut>", lambda _e: self._persist_limit())
        self.limit_entry.bind("<Return>", lambda _e: self._persist_limit())
        self.limit_history = ttk.Combobox(
            form,
            values=[str(v) for v in self._recent_limits],
            width=12,
            state="normal",
        )
        self.limit_history.grid(row=4, column=2, padx=(4, 18), pady=(0, 12), sticky="ew")
        self.limit_history.bind("<<ComboboxSelected>>", self._apply_limit_history)
        self._sync_limit_history()

        # Longitud máxima de ruta
        ctk.CTkLabel(form, text="Longitud máxima de ruta",
                     text_color=MUTED, font=ctk.CTkFont(size=12)
                     ).grid(row=5, column=0, columnspan=3,
                            padx=18, pady=(0, 2), sticky="w")
        self.max_path_entry = ctk.CTkEntry(
            form, placeholder_text=str(MAX_SAFE_PATH_LENGTH),
            height=36, fg_color=SURFACE, border_color=BORDER,
            text_color=TEXT, font=ctk.CTkFont(size=12))
        max_path_default = str(self._max_path_length)
        self.max_path_entry.insert(0, max_path_default)
        self.max_path_entry.grid(row=6, column=0, columnspan=3,
                                 padx=18, pady=(0, 12), sticky="ew")
        self.max_path_entry.bind("<FocusOut>", lambda _e: self._persist_settings())
        self.max_path_entry.bind("<Return>", lambda _e: self._persist_settings())

        # Carpeta salida
        ctk.CTkLabel(form, text="Carpeta de salida",
                     text_color=MUTED, font=ctk.CTkFont(size=12)
                     ).grid(row=7, column=0, columnspan=3,
                            padx=(18, 18), pady=(0, 2), sticky="w")
        self.output_history = ttk.Combobox(
            form,
            values=[str(v) for v in self._recent_output_dirs],
            state="normal",
            width=40,
        )
        self.output_history.grid(row=8, column=0, columnspan=2,
                                 padx=(18, 8), pady=(0, 12), sticky="ew")
        self.output_history.bind("<<ComboboxSelected>>", self._apply_output_history)
        self.output_history.bind("<FocusOut>", lambda _e: self._persist_output_dir())
        self.output_history.bind("<Return>", lambda _e: self._persist_output_dir())
        if self._output_dir:
            self.output_history.set(str(self._output_dir))
        self.folder_btn = ctk.CTkButton(
            form, text="📂",
            fg_color=SURFACE, hover_color=BORDER, text_color=TEXT,
            border_width=1, border_color=BORDER, height=36, width=52,
            font=ctk.CTkFont(size=11),
            command=self._pick_folder)
        self.folder_btn.grid(row=8, column=2,
                             padx=(0, 18), pady=(0, 12), sticky="ew")

        # Toggle subcarpeta playlist
        tog_row = ctk.CTkFrame(form, fg_color="transparent")
        tog_row.grid(row=9, column=0, columnspan=3,
                     padx=18, pady=(0, 14), sticky="w")
        self.playlist_folder_var = ctk.BooleanVar(value=self._playlist_folder)
        ctk.CTkSwitch(tog_row, text="Crear subcarpeta por playlist",
                      variable=self.playlist_folder_var,
                      progress_color=ACCENT,
                      text_color=MUTED,
                      font=ctk.CTkFont(size=12),
                      command=self._persist_playlist_folder).pack(side="left")

        # Botón descargar
        self.dl_btn = ctk.CTkButton(
            form, text="⬇  Descargar MP3",
            height=44, fg_color=ACCENT, hover_color=ACCENT2,
            text_color="white",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_download)
        self.dl_btn.grid(row=10, column=0, columnspan=3,
                         padx=18, pady=(0, 18), sticky="ew")

        # ── Progress card ───────────────────────────────────────────────
        prog_frame = ctk.CTkFrame(self, fg_color=CARD,
                                  corner_radius=12, border_width=1,
                                  border_color=BORDER)
        prog_frame.grid(row=2, column=0, padx=24, pady=4, sticky="ew")
        prog_frame.grid_columnconfigure(0, weight=1)

        prog_top = ctk.CTkFrame(prog_frame, fg_color="transparent")
        prog_top.grid(row=0, column=0, padx=18, pady=(14, 4), sticky="ew")
        prog_top.grid_columnconfigure(0, weight=1)
        self.prog_label = ctk.CTkLabel(
            prog_top, text="En espera…",
            text_color=MUTED, font=ctk.CTkFont(size=12), anchor="w")
        self.prog_label.grid(row=0, column=0, sticky="w")
        self.prog_pct = ctk.CTkLabel(
            prog_top, text="0%",
            text_color=TEXT, font=ctk.CTkFont(size=12, weight="bold"))
        self.prog_pct.grid(row=0, column=1, sticky="e")

        self.clear_log_btn = ctk.CTkButton(
            prog_top, text="🧹 Limpiar historial (log)",
            width=132, height=26,
            fg_color=SURFACE, hover_color=BORDER, text_color=TEXT,
            border_width=1, border_color=BORDER,
            font=ctk.CTkFont(size=11),
            command=self._clear_log)
        self.clear_log_btn.grid(row=0, column=2, padx=(10, 0), sticky="e")

        self.prog_bar = ctk.CTkProgressBar(
            prog_frame, progress_color=ACCENT,
            fg_color=BORDER, height=8)
        self.prog_bar.grid(row=1, column=0, padx=18, pady=(0, 8), sticky="ew")
        self.prog_bar.set(0)

        self.log_box = ctk.CTkTextbox(
            prog_frame, height=100, fg_color=SURFACE,
            border_color=BORDER, border_width=1,
            text_color="#aaaacc", font=ctk.CTkFont(family="monospace", size=11),
            wrap="word", state="disabled")
        self.log_box.grid(row=2, column=0, padx=18, pady=(0, 14), sticky="ew")

        # ── Files card ──────────────────────────────────────────────────
        files_outer = ctk.CTkFrame(self, fg_color=CARD,
                                   corner_radius=12, border_width=1,
                                   border_color=BORDER)
        files_outer.grid(row=3, column=0, padx=24, pady=(4, 20), sticky="nsew")
        files_outer.grid_rowconfigure(1, weight=1)
        files_outer.grid_columnconfigure(0, weight=1)

        files_hdr = ctk.CTkFrame(files_outer, fg_color="transparent")
        files_hdr.grid(row=0, column=0, padx=18, pady=(14, 6), sticky="ew")
        files_hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(files_hdr, text="📁 Archivos descargados",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TEXT).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(files_hdr, text="🔄", width=34, height=28,
                      fg_color=SURFACE, hover_color=BORDER,
                      text_color=TEXT, border_width=1, border_color=BORDER,
                      command=self._load_files).grid(row=0, column=1)
        ctk.CTkButton(
            files_hdr,
            text="🗑 Eliminar archivos descargados",
            width=140,
            height=28,
            fg_color=SURFACE,
            hover_color=BORDER,
            text_color=TEXT,
            border_width=1,
            border_color=BORDER,
            font=ctk.CTkFont(size=11),
            command=self._clear_files_history,
        ).grid(row=0, column=2, padx=(8, 0))

        self.files_scroll = ctk.CTkScrollableFrame(
            files_outer, fg_color="transparent", corner_radius=0)
        self.files_scroll.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.files_scroll.grid_columnconfigure(0, weight=1)

        self.empty_label = ctk.CTkLabel(
            self.files_scroll, text="Aún no hay archivos descargados",
            text_color=MUTED, font=ctk.CTkFont(size=13))
        self.empty_label.grid(row=0, column=0, pady=24)

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _set_source(self, src: str):
        """Cambia entre fuente YouTube y Spotify."""
        self._source = src
        save_last_source(src)
        if src == 'spotify':
            self.btn_sp.configure(fg_color=SPOTIFY, hover_color=SPOTIFY2,
                                  text_color="white", border_width=0)
            self.btn_yt.configure(fg_color=SURFACE, hover_color=BORDER,
                                  text_color=MUTED, border_width=1,
                                  border_color=BORDER)
            self.url_label.configure(text="URL de Spotify (canción, álbum o playlist)")
            self.url_entry.configure(
                placeholder_text="https://open.spotify.com/playlist/…")
            self.dl_btn.configure(text="⬇  Descargar desde Spotify",
                                  fg_color=SPOTIFY, hover_color=SPOTIFY2)
        else:
            self.btn_yt.configure(fg_color=ACCENT, hover_color=ACCENT2,
                                  text_color="white", border_width=0)
            self.btn_sp.configure(fg_color=SURFACE, hover_color=BORDER,
                                  text_color=MUTED, border_width=1,
                                  border_color=BORDER)
            self.url_label.configure(text="URL de YouTube (video o playlist)")
            self.url_entry.configure(
                placeholder_text="https://www.youtube.com/watch?v=…")
            self.dl_btn.configure(text="⬇  Descargar MP3",
                                  fg_color=ACCENT, hover_color=ACCENT2)

    def _pick_folder(self):
        path = filedialog.askdirectory(title="Selecciona carpeta de salida",
                                       initialdir=self._output_dir)
        if path:
            self.output_history.set(path)
            self._persist_output_dir()
            self._load_files()

    def _persist_output_dir(self):
        output_raw = self.output_history.get().strip()
        if not output_raw:
            return self._output_dir
        self._output_dir = save_output_dir(Path(output_raw))
        self._output_dir.mkdir(parents=True, exist_ok=True)
        short = self._output_dir.name or str(self._output_dir)
        self.folder_btn.configure(text=f"📂 {short[:10]}")
        self._recent_output_dirs = load_recent_output_dirs()
        self._sync_output_history()
        return self._output_dir

    def _persist_playlist_folder(self):
        self._playlist_folder = save_last_playlist_folder(self.playlist_folder_var.get())
        return self._playlist_folder

    def _sync_output_history(self):
        values = [str(v) for v in self._recent_output_dirs]
        self.output_history.configure(values=values)
        current = str(self._output_dir)
        if current and self.output_history.get().strip() != current:
            self.output_history.set(current)

    def _apply_output_history(self, _event=None):
        selected = self.output_history.get().strip()
        if not selected:
            return
        self._persist_output_dir()

    def _persist_settings(self):
        max_path_raw = self.max_path_entry.get().strip()
        max_path_length = int(max_path_raw) if max_path_raw.isdigit() else DEFAULT_MAX_PATH_LENGTH
        self._max_path_length = save_max_path_length(max_path_length)
        return max_path_length

    def _persist_limit(self):
        limit_raw = self.limit_entry.get().strip()
        limit = int(limit_raw) if limit_raw.isdigit() else None
        self._limit = save_last_limit(limit)
        self._recent_limits = load_recent_limits()
        self._sync_limit_history()
        return self._limit

    def _sync_limit_history(self):
        values = [str(v) for v in self._recent_limits]
        self.limit_history.configure(values=values)

    def _apply_limit_history(self, _event=None):
        selected = str(self.limit_history.get()).strip()
        if not selected.isdigit():
            return
        self.limit_entry.delete(0, "end")
        self.limit_entry.insert(0, selected)
        self._persist_limit()

    def _persist_quality(self, selected: str | None = None):
        value = (selected or self.quality_var.get()).split()[0]
        if value not in QUALITY_OPTIONS:
            value = DEFAULT_LAST_QUALITY
        self._quality = save_last_quality(value)
        self.quality_var.set(QUALITY_OPTIONS[self._quality])
        return self._quality

    def _start_download(self):
        if self._downloading:
            return

        url = self.url_entry.get().strip()
        if not url:
            src_label = "Spotify" if self._source == "spotify" else "YouTube"
            messagebox.showwarning("URL vacía", f"Ingresa una URL de {src_label}.")
            return

        quality = self.quality_var.get().split()[0]  # "192"
        quality = self._persist_quality(quality)
        limit_raw = self.limit_entry.get().strip()
        limit = int(limit_raw) if limit_raw.isdigit() else None
        self._limit = save_last_limit(limit)
        self._recent_limits = load_recent_limits()
        self._sync_limit_history()
        self._persist_output_dir()
        self._persist_playlist_folder()
        max_path_length = self._persist_settings()
        playlist_folder = self.playlist_folder_var.get()

        self._downloading = True
        self._stop_event.clear()
        btn_color = SPOTIFY if self._source == 'spotify' else "#555555"
        self.dl_btn.configure(state="disabled", text="⏳ Descargando…",
                              fg_color=btn_color)
        self._clear_log()
        self.prog_bar.set(0)
        self.prog_label.configure(text="Iniciando…")
        self.prog_pct.configure(text="0%")

        if self._source == 'spotify':
            threading.Thread(
                target=run_spotify_download,
                args=(url, quality, limit, playlist_folder,
                      self._output_dir, self._cb_log, self._cb_progress,
                      self._cb_track_done, self._cb_finish,
                      self._stop_event),
                kwargs={"max_path_length": max_path_length},
                daemon=True
            ).start()
        else:
            threading.Thread(
                target=run_download,
                args=(url, quality, limit, playlist_folder,
                      self._output_dir, self._cb_log, self._cb_progress,
                      self._cb_track_done, self._cb_finish),
                kwargs={"max_path_length": max_path_length},
                daemon=True
            ).start()

    def _open_folder(self):
        path = str(self._output_dir)
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        elif sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])

    # ------------------------------------------------------------------
    # Callbacks desde el hilo de descarga (thread-safe con after)
    # ------------------------------------------------------------------

    def _cb_log(self, msg: str):
        self.after(0, self._append_log, msg)

    def _cb_progress(self, pct: float, idx: int, total: int, speed_kb: float):
        self.after(0, self._update_progress, pct, idx, total, speed_kb)

    def _cb_track_done(self, artist: str, title: str, size_mb: float, path: str):
        self.after(0, self._add_file_row, artist, title, size_mb, path)

    def _cb_finish(self, ok: int):
        self.after(0, self._on_finish, ok)

    # ------------------------------------------------------------------
    # UI updates (main thread)
    # ------------------------------------------------------------------

    def _append_log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _update_progress(self, pct: float, idx: int, total: int, speed_kb: float):
        self.prog_bar.set(pct / 100)
        self.prog_pct.configure(text=f"{pct:.0f}%")
        self.prog_label.configure(
            text=f"[{idx}/{total}]  {pct:.1f}%  —  {speed_kb:.0f} KB/s")

    def _on_finish(self, ok: int):
        self._downloading = False
        self.dl_btn.configure(state="normal",
                              text="⬇  Descargar MP3",
                              fg_color=ACCENT)
        self.prog_bar.set(1)
        self.prog_pct.configure(text="100%")
        self.prog_label.configure(text="¡Descarga completa!")
        self._load_files()

    # ------------------------------------------------------------------
    # Lista de archivos
    # ------------------------------------------------------------------

    def _load_files(self):
        # Limpiar scroll
        for w in self.files_scroll.winfo_children():
            w.destroy()

        files = sorted(self._output_dir.rglob("*.mp3"))
        if not files:
            ctk.CTkLabel(self.files_scroll, text="Aún no hay archivos descargados",
                         text_color=MUTED, font=ctk.CTkFont(size=13)
                         ).grid(row=0, column=0, pady=24)
            return

        for i, mp3 in enumerate(files):
            parts = mp3.stem.split(" - ", 1)
            artist = parts[0] if len(parts) > 1 else ""
            title  = parts[1] if len(parts) > 1 else mp3.stem
            size_mb = round(mp3.stat().st_size / 1_048_576, 1)
            self._add_file_row(artist, title, size_mb, str(mp3), row=i)

    def _clear_files_history(self):
        """Elimina MP3 de la carpeta de salida y recarga la lista."""
        if self._downloading:
            messagebox.showinfo(
                "Descarga en curso",
                "Espera a que termine la descarga para eliminar archivos.",
            )
            return

        files = list(self._output_dir.rglob("*.mp3"))
        if not files:
            messagebox.showinfo(
                "Sin archivos",
                "No hay archivos en el historial para eliminar.",
            )
            return

        confirm = messagebox.askyesno(
            "Eliminar archivos descargados",
            (
                f"Se eliminarán {len(files)} archivo(s) MP3 de:\n"
                f"{self._output_dir}\n\n"
                "¿Deseas continuar?"
            ),
        )
        if not confirm:
            return

        removed = 0
        errors = 0
        for mp3 in files:
            try:
                mp3.unlink()
                removed += 1
            except OSError:
                errors += 1

        self._load_files()
        self._append_log(
            f"🗑 Archivos eliminados: {removed} archivo(s)"
        )
        if errors:
            messagebox.showwarning(
                "Limpieza incompleta",
                (
                    f"Se eliminaron {removed} archivo(s), "
                    f"pero {errors} no pudieron eliminarse."
                ),
            )

    def _add_file_row(self, artist: str, title: str, size_mb: float,
                      path: str, row: int = None):
        # Si ya existe la fila (al recargar) no duplicar
        if row is None:
            row = len(self.files_scroll.winfo_children())

        row_frame = ctk.CTkFrame(self.files_scroll, fg_color=SURFACE,
                                 corner_radius=8, border_width=1,
                                 border_color=BORDER)
        row_frame.grid(row=row, column=0, pady=3, sticky="ew")
        row_frame.grid_columnconfigure(1, weight=1)

        # Ícono
        ctk.CTkLabel(row_frame, text="🎵", font=ctk.CTkFont(size=20),
                     width=40).grid(row=0, rowspan=2, column=0,
                                    padx=(10, 0), pady=8)
        # Título
        ctk.CTkLabel(row_frame, text=title,
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=TEXT, anchor="w"
                     ).grid(row=0, column=1, padx=10, pady=(8, 0), sticky="ew")
        # Artista + tamaño
        meta = f"{artist}  ·  {size_mb} MB" if artist else f"{size_mb} MB"
        ctk.CTkLabel(row_frame, text=meta,
                     font=ctk.CTkFont(size=11), text_color=MUTED, anchor="w"
                     ).grid(row=1, column=1, padx=10, pady=(0, 8), sticky="ew")

        # Botones
        btn_frame = ctk.CTkFrame(row_frame, fg_color="transparent")
        btn_frame.grid(row=0, rowspan=2, column=2, padx=8)

        ctk.CTkButton(
            btn_frame, text="📂", width=32, height=28,
            fg_color=SURFACE, hover_color=BORDER, text_color=TEXT,
            border_width=1, border_color=BORDER,
            command=lambda p=path: self._reveal_file(p)
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_frame, text="▶ Reproducir", width=100, height=28,
            fg_color=ACCENT, hover_color=ACCENT2, text_color="white",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda p=path: self._play_file(p)
        ).pack(side="left", padx=2)

    def _reveal_file(self, path: str):
        """Abre el explorador de archivos en la carpeta del MP3."""
        folder = str(Path(path).parent)
        if sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        elif sys.platform == "win32":
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open", folder])

    def _play_file(self, path: str):
        """Abre el MP3 con el reproductor predeterminado del sistema."""
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        elif sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])


# ---------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = App()
    app.mainloop()
