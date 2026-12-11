#!/usr/bin/env python3
"""
yt_mp3.py — Descargador de audio MP3 desde YouTube
Filenames: Artista - Canción.mp3
ID3 tags:  title, artist, album, track, year
Instalar dependencias:
    pip install -r requirements.txt
"""

import json
import hashlib
import os
import re
import sys
import tempfile
import argparse
import functools
import shutil
import subprocess
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from pathlib import Path

import yt_dlp
from mutagen.id3 import ID3, TIT2, TPE1, TALB, TRCK, TDRC, APIC
from mutagen.id3 import ID3NoHeaderError

try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
except ImportError:
    pass

# Sufijos comunes en títulos de YouTube que no forman parte del nombre real
_TITLE_NOISE = re.compile(
    r"\s*[\(\[\|]?\s*"
    r"(official\s*(music\s*)?video|official\s*audio|official\s*lyric\s*video"
    r"|lyrics?\s*video|lyric\s*video|lyrics|live\s*(in|at|@)[^)\]]*"
    r"|hd|hq|4k|remaster(ed)?|explicit|radio\s*edit|feat\.?[^)\]]*"
    r"|video\s*oficial|audio\s*oficial|videoclip\s*oficial)"
    r"\s*[\)\]]?\s*$",
    re.IGNORECASE,
)

_current_track: dict = {"index": 0, "total": 0}

MANIFEST_FILE = ".yt_manifest.json"
MAX_SAFE_PATH_LENGTH = int(os.getenv("YT_STREAM_MP3_MAX_PATH_LENGTH", "240"))


def set_max_safe_path_length(value: int) -> None:
    """Ajusta el límite total de longitud de ruta usado por el motor."""
    global MAX_SAFE_PATH_LENGTH
    MAX_SAFE_PATH_LENGTH = max(64, int(value))


def _runtime_version(path: str) -> str | None:
    """Devuelve la primera línea de versión del binario, si responde."""
    try:
        completed = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None

    output = (completed.stdout or completed.stderr or "").strip()
    return output.splitlines()[0].strip() if output else None


def _parse_major_version(version: str | None) -> int | None:
    if not version:
        return None
    match = re.search(r"(\d+)", version)
    return int(match.group(1)) if match else None


def _runtime_candidates(binary_name: str) -> list[str]:
    """Devuelve candidatos de ruta absolutos para un runtime dado."""
    candidates: list[str] = []

    if path := shutil.which(binary_name):
        candidates.append(path)

    if binary_name == "deno":
        home_deno = Path.home() / ".deno" / "bin" / "deno"
        if home_deno.exists():
            candidates.append(str(home_deno))

    return candidates


def _youtube_ydl_tuning(js_runtimes: dict[str, dict[str, str]] | None = None) -> dict:
    """Opciones comunes para descargas de YouTube en yt-dlp.

    El extractor de YouTube cambia con frecuencia. Estas opciones mantienen
    un conjunto de clientes y reintentos razonable para reducir 403 y fallos
    transitorios, y se comparten entre la CLI y la interfaz web.
    """
    opts: dict = {
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
    }
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes
    return opts


def _canonical_playlist_url(url: str) -> str:
    """Prefer the playlist endpoint when a watch URL also carries a list ID."""
    parts = urlsplit(url)
    playlist_id = (parse_qs(parts.query).get("list") or [""])[0]
    if not playlist_id:
        return url
    return urlunsplit(("https", "www.youtube.com", "/playlist", urlencode({"list": playlist_id}), ""))


def _format_download_error(exc: Exception) -> str:
    """Convierte errores frecuentes de yt-dlp en mensajes más accionables."""
    message = str(exc)
    if "HTTP Error 403" in message:
        return (
            f"{message}\n"
            "Sugerencia: actualiza yt-dlp, verifica el runtime JS y prueba con cookies "
            "exportadas del navegador si el video sigue bloqueado."
        )
    return message


@functools.lru_cache(maxsize=1)
def resolve_youtube_js_runtime() -> tuple[dict[str, dict[str, str]], str | None]:
    """Detecta un runtime JS usable por yt-dlp y devuelve advertencias si aplica."""
    candidates = (
        ("deno", ("deno",), 2, "Deno 2+"),
        ("node", ("node",), 20, "Node.js 20+"),
        ("quickjs", ("qjs", "quickjs"), None, "QuickJS"),
        ("bun", ("bun",), None, "Bun"),
    )

    for runtime_name, binary_names, minimum_major, display_name in candidates:
        for binary_name in binary_names:
            for path in _runtime_candidates(binary_name):
                version = _runtime_version(path)
                major = _parse_major_version(version)
                warning = None
                if minimum_major is not None and major is not None and major < minimum_major:
                    warning = (
                        f"⚠ Se detectó {display_name} en {path} ({version or 'versión desconocida'}). "
                        f"yt-dlp recomienda {display_name}; se usará como respaldo."
                    )

                return {runtime_name: {"path": path}}, warning

    installed = []
    for binary_name in ("deno", "node", "qjs", "quickjs", "bun"):
        for path in _runtime_candidates(binary_name):
            version = _runtime_version(path) or "versión desconocida"
            installed.append(f"{binary_name} ({version})")
            break

    if installed:
        return {}, (
            "⚠ Se encontraron runtimes JS instalados, pero ninguno cumple el mínimo soportado. "
            "Instala Deno 2+ o Node.js 20+ y vuelve a intentar. "
            f"Detectados: {', '.join(installed)}."
        )

    return {}, (
        "⚠ No se encontró un runtime JavaScript compatible para YouTube. "
        "Instala Deno 2+ o Node.js 20+ y vuelve a intentar."
    )

# YouTube video IDs: 11 chars, base64url alphabet
_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


# ---------------------------------------------------------------------------
# Manifest helpers — descarga incremental de playlists
# ---------------------------------------------------------------------------

def _load_manifest(dest_dir: Path) -> dict[str, str]:
    """Carga el manifiesto {video_id: filename} de un directorio."""
    manifest_path = dest_dir / MANIFEST_FILE
    if manifest_path.exists():
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_manifest(dest_dir: Path, manifest: dict[str, str]) -> None:
    """Guarda el manifiesto en el directorio."""
    manifest_path = dest_dir / MANIFEST_FILE
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _prune_manifest(dest_dir: Path, manifest: dict[str, str]) -> dict[str, str]:
    """Devuelve solo las entradas del manifiesto cuyo archivo aún existe en disco."""
    return {
        vid: fname
        for vid, fname in manifest.items()
        if (dest_dir / fname).exists()
    }


def _write_temp_archive(existing_ids: dict[str, str]) -> Path:
    """Crea un archivo temporal de archive de yt-dlp con los IDs ya descargados.

    El formato debe coincidir con el que yt-dlp usa internamente:
    ``{ie_key} {video_id}`` — para YouTube el ie_key es ``Youtube`` (Y mayúscula).
    """
    fd, path = tempfile.mkstemp(suffix=".txt", prefix="yt_archive_")
    import os as _os
    with _os.fdopen(fd, "w") as f:
        for video_id in existing_ids:
            f.write(f"Youtube {video_id}\n")
    return Path(path)


def _extract_flat(
    url: str,
    limit: int | None = None,
    js_runtimes: dict[str, dict[str, str]] | None = None,
) -> tuple[dict, list[dict]]:
    """Extrae info plana de la URL (sin descargar). Retorna (info_dict, flat_entries)."""
    opts: dict = {
        "quiet": True,
        "extract_flat": True,
        "ignoreerrors": True,
    }
    opts.update(_youtube_ydl_tuning(js_runtimes))
    if limit:
        opts["playlistend"] = limit
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False) or {}
    entries = info.get("entries") or []
    return info, [e for e in entries if e]


def _determine_dest_dir(
    output_dir: Path,
    is_playlist: bool,
    playlist_folder: bool,
    flat_info: dict,
) -> Path:
    """Calcula el directorio destino a partir de la info plana."""
    if is_playlist and playlist_folder:
        playlist_title = flat_info.get("title") or flat_info.get("playlist_title") or "Playlist"
        base_budget = MAX_SAFE_PATH_LENGTH - len(str(output_dir)) - 1
        folder_name = _safe_filename(
            playlist_title,
            max_length=max(16, min(120, base_budget - 48)),
        )
        if not folder_name:
            folder_name = _safe_filename(playlist_title, max_length=24) or "Playlist"
        dest = output_dir / folder_name
        if len(str(dest)) > MAX_SAFE_PATH_LENGTH:
            short_name = _safe_filename(playlist_title, max_length=12) or "PL"
            dest = output_dir / short_name
        dest.mkdir(exist_ok=True)
        return dest
    return output_dir


def _incremental_setup(
    dest_dir: Path,
    flat_entries: list[dict],
    output_dir: Path | None = None,
    log_fn=None,
) -> tuple[dict[str, str], set[str], Path | None]:
    """
    Prepara la descarga incremental.
    Busca archivos existentes en dest_dir Y en output_dir (base).
    Retorna (manifest_pruned, ids_to_skip, archive_path).
    archive_path es None si no hay nada que omitir.
    """
    manifest = _load_manifest(dest_dir)
    manifest = _prune_manifest(dest_dir, manifest)

    # Si dest_dir es subcarpeta, también buscar en output_dir (base)
    if output_dir and output_dir != dest_dir:
        parent_manifest = _load_manifest(output_dir)
        parent_manifest = _prune_manifest(output_dir, parent_manifest)
        for vid, fname in parent_manifest.items():
            if vid not in manifest:
                manifest[vid] = fname

    playlist_ids = {e.get("id") for e in flat_entries if e.get("id")}

    # Además del manifiesto, buscar archivos <video_id>.mp3 directamente en disco
    # (cubre descargas previas donde el rename o el manifiesto fallaron)
    scan_dirs = [dest_dir]
    if output_dir and output_dir != dest_dir:
        scan_dirs.append(output_dir)
    for scan_dir in scan_dirs:
        for vid in playlist_ids:
            if vid in manifest:
                continue
            id_file = scan_dir / f"{vid}.mp3"
            if id_file.exists():
                manifest[vid] = id_file.name

    # Fallback: buscar por nombre de archivo esperado (Artist - Title.mp3)
    # Cubre el caso donde el manifest fue borrado pero los MP3 ya están renombrados
    flat_map = {e["id"]: e for e in flat_entries if e.get("id")}
    for vid, entry in flat_map.items():
        if vid in manifest:
            continue
        artist, title = _parse_artist_title(entry)
        try:
            expected_name = _safe_track_path(dest_dir, artist, title).name
        except ValueError:
            continue
        # Buscar en dest_dir y variantes con sufijo (counter)
        if (dest_dir / expected_name).exists():
            manifest[vid] = expected_name
        else:
            # Buscar cualquier archivo en dest_dir que empiece igual (ignora sufijos de counter)
            stem = expected_name.removesuffix(".mp3")
            for existing in dest_dir.glob(f"{stem}*.mp3"):
                manifest[vid] = existing.name
                break

    # Si reconstruimos entradas nuevas en el manifest, guardarlo
    if manifest:
        _save_manifest(dest_dir, manifest)

    already_have = playlist_ids & set(manifest.keys())
    skipped = len(already_have)

    archive_path = None
    if already_have:
        archive_path = _write_temp_archive(
            {vid: manifest[vid] for vid in already_have}
        )
        if log_fn:
            log_fn(f"⏭  {skipped} canción(es) ya descargadas, omitiendo")

    return manifest, already_have, archive_path


def _rename_id_files(
    scan_dir: Path,
    dest_dir: Path,
    manifest: dict[str, str] | None = None,
    is_playlist: bool = False,
    log_fn=None,
    flat_entries: list[dict] | None = None,
) -> tuple[int, dict[str, str]]:
    """
    Busca MP3 con nombre de video ID (ej. AXvW4nIke2I.mp3) en scan_dir,
    los renombra usando metadatos ID3 embebidos, y actualiza el manifiesto.

    Fuentes de metadatos (en orden de prioridad):
      1. Tags ID3 embebidos por FFmpegMetadata
      2. flat_entries de la extracción de playlist (si se proporcionan)
      3. Nombre ya registrado en el manifiesto (si el archivo es un duplicado)

    Retorna (cantidad_renombrados, manifest_actualizado).
    """
    if manifest is None:
        manifest = _load_manifest(dest_dir)

    # Índice de flat_entries por video ID para lookup rápido
    flat_map: dict[str, dict] = {}
    if flat_entries:
        for entry in flat_entries:
            eid = entry.get("id")
            if eid:
                flat_map[eid] = entry

    renamed = 0
    for mp3 in sorted(scan_dir.glob("*.mp3")):
        stem = mp3.stem
        if not _VIDEO_ID_RE.match(stem):
            continue

        # Si el manifiesto ya conoce este ID y el archivo destino existe,
        # el archivo actual es un duplicado — eliminarlo
        if stem in manifest:
            existing = dest_dir / manifest[stem]
            if existing.exists() and existing != mp3:
                mp3.unlink()
                if log_fn:
                    log_fn(f"  🗑  {stem}.mp3 duplicado, eliminado")
                continue

        # Fuente 1: Leer metadatos ID3 embebidos por FFmpegMetadata
        info_like: dict = {}
        try:
            tags = ID3(str(mp3))
            raw_title = str(tags.get("TIT2", "")) or ""
            raw_artist = str(tags.get("TPE1", "")) or ""
            if raw_title:
                info_like = {"title": raw_title, "fulltitle": raw_title}
                if raw_artist:
                    info_like["uploader"] = raw_artist
        except Exception:
            pass

        # Fuente 2: flat_entries (título del playlist)
        if not info_like and stem in flat_map:
            fe = flat_map[stem]
            t = fe.get("title") or ""
            if t:
                info_like = {"title": t, "fulltitle": t}
                uploader = fe.get("uploader") or fe.get("channel") or ""
                if uploader:
                    info_like["uploader"] = uploader

        if not info_like:
            if log_fn:
                log_fn(f"  ⚠  {stem}.mp3 sin metadatos, no se puede renombrar")
            continue

        artist, title = _parse_artist_title(info_like)

        try:
            new_path = _safe_track_path(dest_dir, artist, title)
        except ValueError as exc:
            if log_fn:
                log_fn(f"  ⚠  {exc}")
            continue

        # Si ya existe con el mismo nombre, es un duplicado
        if new_path.exists() and new_path != mp3:
            mp3.unlink()
            manifest[stem] = str(new_path.relative_to(dest_dir))
            if log_fn:
                log_fn(f"  🗑  {stem}.mp3 duplicado de {new_path.name}, eliminado")
            renamed += 1
            continue

        mp3.rename(new_path)

        # Reescribir tags limpios
        _write_id3_tags(new_path, info_like, None)

        manifest[stem] = str(new_path.relative_to(dest_dir))
        renamed += 1

        if log_fn:
            log_fn(f"  🔄  {stem}.mp3 → {new_path.name}")

    if renamed:
        _save_manifest(dest_dir, manifest)

    return renamed, manifest


# ---------------------------------------------------------------------------
# Helpers de metadata
# ---------------------------------------------------------------------------

def _clean_title(raw: str) -> str:
    """Elimina sufijos de marketing del título."""
    return _TITLE_NOISE.sub("", raw).strip(" -–—|")


def _parse_artist_title(info: dict) -> tuple[str, str]:
    """
    Extrae (artista, título) del info dict de yt-dlp.
    Prioridad:
      1. Campos 'artist' y 'track' (YouTube Music)
      2. Si el título tiene formato 'Artista - Canción', lo parte
      3. Fallback: uploader como artista, título limpio
    """
    raw_title = info.get("fulltitle") or info.get("title") or "Desconocido"

    # YouTube Music / videos con metadatos explícitos
    if info.get("artist") and info.get("track"):
        return info["artist"], _clean_title(info["track"])

    # Patrón "Artista - Canción" en el título (muy común en YouTube)
    match = re.match(r"^(.+?)\s+[-–—]\s+(.+)$", raw_title)
    if match:
        artist = match.group(1).strip()
        title = _clean_title(match.group(2).strip())
        return artist, title

    # Fallback
    artist = info.get("uploader") or info.get("channel") or "Desconocido"
    return artist, _clean_title(raw_title)


def _clean_display_text(value: str) -> str:
    value = unicodedata.normalize("NFC", str(value or ""))
    value = "".join(
        char if unicodedata.category(char)[0] in {"L", "N", "M"}
        or char.isspace() or char == "-" else " "
        for char in value
    )
    return re.sub(r"\s+", " ", value).strip(" .-")


def _safe_filename(name: str, max_length: int | None = 180) -> str:
    """Elimina caracteres no válidos y acorta el nombre si hace falta.

    El sufijo hash mantiene estabilidad entre ejecuciones y reduce colisiones
    cuando varios títulos largos se recortan al mismo prefijo.
    """
    cleaned = _clean_display_text(name)

    if not cleaned or max_length is None or len(cleaned) <= max_length:
        return cleaned

    stem, ext = os.path.splitext(cleaned)
    digest = hashlib.sha1(cleaned.encode("utf-8")).hexdigest()[:8]

    if ext:
        # Reservar espacio para guion, hash y extensión.
        budget = max_length - len(ext) - 9
        if budget < 1:
            return f"{digest}{ext}"[:max_length]
        trimmed = stem[:budget].rstrip(" ._-")
        return f"{trimmed}-{digest}{ext}"

    budget = max_length - 9
    if budget < 1:
        return digest[:max_length]

    trimmed = cleaned[:budget].rstrip(" ._-")
    return f"{trimmed}-{digest}"


def _safe_track_path(
    dest_dir: Path,
    artist: str,
    title: str,
    max_total_length: int = MAX_SAFE_PATH_LENGTH,
    counter: int | None = None,
) -> Path:
    """Construye una ruta `Artista - Título.mp3` preservando ambos campos."""
    if counter is not None:
        title = f"{title} - {counter}"

    ext = ".mp3"
    sep = " - "
    path_budget = max_total_length - len(str(dest_dir)) - 1
    if path_budget < len(ext) + len(sep) + 4:
        # Si la carpeta ya consume casi todo el presupuesto, caer a nombres mínimos.
        return dest_dir / f"{_safe_filename(artist, max_length=4)}{sep}{_safe_filename(title, max_length=4)}{ext}"

    core_budget = path_budget - len(ext) - len(sep)
    artist_budget = max(4, min(60, core_budget // 3))
    title_budget = max(4, core_budget - artist_budget)

    # Ajuste automático: recortar primero el título y luego el artista hasta encajar.
    while True:
        safe_artist = _safe_filename(artist, max_length=artist_budget)
        safe_title = _safe_filename(title, max_length=title_budget)
        candidate = dest_dir / f"{safe_artist}{sep}{safe_title}{ext}"
        if len(str(candidate)) <= max_total_length:
            return candidate

        if title_budget > 4:
            title_budget -= 1
            continue
        if artist_budget > 4:
            artist_budget -= 1
            continue

        # Último recurso: nombres mínimos con hashes parciales.
        artist_hash = hashlib.sha1(artist.encode("utf-8")).hexdigest()[:6]
        title_hash = hashlib.sha1(title.encode("utf-8")).hexdigest()[:6]
        return dest_dir / f"{artist_hash}{sep}{title_hash}{ext}"


def _write_id3_tags(mp3_path: Path, info: dict, playlist_index: int | None = None) -> None:
    """Escribe tags ID3 correctos en el MP3 usando mutagen."""
    artist, title = _parse_artist_title(info)
    artist, title = _clean_display_text(artist), _clean_display_text(title)
    album = (
        info.get("album")
        or info.get("playlist_title")
        or info.get("uploader")
        or artist
    )
    album = _clean_display_text(album)
    year = (info.get("upload_date") or "")[:4]

    try:
        tags = ID3(str(mp3_path))
    except ID3NoHeaderError:
        tags = ID3()

    tags["TIT2"] = TIT2(encoding=3, text=title)
    tags["TPE1"] = TPE1(encoding=3, text=artist)
    tags["TALB"] = TALB(encoding=3, text=album)
    if year:
        tags["TDRC"] = TDRC(encoding=3, text=year)
    if playlist_index is not None:
        total = _current_track["total"]
        tags["TRCK"] = TRCK(encoding=3, text=f"{playlist_index}/{total}" if total else str(playlist_index))
    else:
        # Elimina TRCK espurio que puede insertar FFmpegMetadata
        tags.delall("TRCK")

    tags.save(str(mp3_path))


# ---------------------------------------------------------------------------
# yt-dlp hooks y opciones
# ---------------------------------------------------------------------------

def _progress_hook(d: dict) -> None:
    if d["status"] == "downloading":
        downloaded = d.get("downloaded_bytes", 0)
        total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
        speed = d.get("speed") or 0
        idx = _current_track["index"]
        tot = _current_track["total"]
        track_info = f"[{idx}/{tot}] " if tot else ""
        if total:
            pct = downloaded / total * 100
            speed_kb = speed / 1024
            print(
                f"\r  ⬇  {track_info}{pct:5.1f}%  —  {speed_kb:6.1f} KB/s",
                end="",
                flush=True,
            )
    elif d["status"] == "finished":
        print("\n  ✅  Descarga completa → convirtiendo a MP3…")


def build_ydl_opts(
    output_dir: Path,
    audio_quality: str,
    limit: int | None,
    js_runtimes: dict[str, dict[str, str]] | None = None,
) -> dict:
    # Usamos %(id)s como nombre temporal para renombrar después con el nombre correcto
    template = str(output_dir / "%(id)s.%(ext)s")
    opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": audio_quality,
            },
            {"key": "FFmpegMetadata", "add_metadata": True},
        ],
        "progress_hooks": [_progress_hook],
        "quiet": False,
        "no_warnings": False,
        "ignoreerrors": True,
        "extract_flat": False,
    }
    opts.update(_youtube_ydl_tuning(js_runtimes))
    if limit:
        opts["playlistend"] = limit
    return opts


# ---------------------------------------------------------------------------
# Descarga y post-procesado
# ---------------------------------------------------------------------------

def _count_playlist(url: str) -> int:
    opts = {"quiet": True, "extract_flat": True, "ignoreerrors": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False) or {}
        return len(info.get("entries") or [])


def _rename_and_tag(
    mp3_path: Path,
    dest_dir: Path,
    info: dict,
    playlist_index: int | None,
) -> Path:
    """Renombra el MP3 a 'Artista - Canción.mp3' y escribe los ID3 tags."""
    artist, title = _parse_artist_title(info)
    new_path = _safe_track_path(dest_dir, artist, title)

    # Si existe, añade sufijo numérico para no sobrescribir
    counter = 1
    while new_path.exists() and new_path != mp3_path:
        new_path = _safe_track_path(dest_dir, artist, title, counter=counter)
        counter += 1

    mp3_path.rename(new_path)
    _write_id3_tags(new_path, info, playlist_index)
    return new_path


def _cleanup_temp_source_files(output_dir: Path, video_id: str) -> None:
    """Elimina archivos temporales del id descargado (ej. .webm, .m4a)."""
    if not video_id:
        return

    removable_suffixes = {
        ".webm",
        ".m4a",
        ".mp4",
        ".opus",
        ".part",
        ".temp",
    }

    for temp_file in output_dir.glob(f"{video_id}.*"):
        if temp_file.suffix.lower() in removable_suffixes:
            try:
                temp_file.unlink()
            except OSError:
                # No interrumpir el flujo si no se puede borrar un temporal.
                pass


def download(
    urls: list[str],
    output_dir: Path,
    audio_quality: str,
    playlist_folder: bool,
    limit: int | None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    if runtime_warning:
        print(runtime_warning, file=sys.stderr)
    if not js_runtimes:
        print(
            "  ❌  Falta runtime JS compatible; no se puede descargar desde YouTube.",
            file=sys.stderr,
        )
        return

    for url in urls:
        print(f"\n🔍  Analizando: {url}")

        flat_info, flat_entries = _extract_flat(url, limit, js_runtimes=js_runtimes)
        total = len(flat_entries)
        is_playlist = total > 1
        effective = min(total, limit) if (limit and total) else total or 1

        if is_playlist:
            print(f"📋  Playlist detectada: {effective} canciones"
                  + (" (limitado)" if limit and limit < total else ""))

        # Determinar carpeta destino antes de descargar
        dest_dir = _determine_dest_dir(output_dir, is_playlist, playlist_folder, flat_info)

        # Descarga incremental: omitir canciones que ya existen
        manifest, already_have, archive_path = _incremental_setup(
            dest_dir, flat_entries, output_dir=output_dir,
            log_fn=lambda m: print(f"  {m}"),
        )
        to_download = effective - len(already_have)

        if to_download <= 0:
            print("  ✔  Todas las canciones ya están descargadas")
            if archive_path:
                archive_path.unlink(missing_ok=True)
            continue

        _current_track["total"] = to_download
        _current_track["index"] = 0

        opts = build_ydl_opts(
            output_dir,
            audio_quality,
            limit,
            js_runtimes=js_runtimes,
        )
        if archive_path:
            opts["download_archive"] = str(archive_path)

        # Hook para contar pistas
        orig_hook = opts["progress_hooks"][0]
        _last_file: dict = {"name": None}

        def _counting_hook(d: dict, _h=orig_hook, _lf=_last_file) -> None:
            if d["status"] == "downloading":
                fname = d.get("filename")
                if fname and fname != _lf["name"]:
                    _lf["name"] = fname
                    _current_track["index"] += 1
            _h(d)

        opts["progress_hooks"] = [_counting_hook]

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True) or {}
        except yt_dlp.utils.DownloadError as exc:
            print(f"  ❌  Error: {_format_download_error(exc)}", file=sys.stderr)
            if archive_path:
                archive_path.unlink(missing_ok=True)
            continue

        # Determinar lista de entradas descargadas
        # list() fuerza la materialización de LazyList/generadores de yt-dlp
        entries = list(info.get("entries") or []) if is_playlist else [info]
        entries = [e for e in entries if e]

        ok = 0
        for idx, entry in enumerate(entries, start=1):
            video_id = entry.get("id", "")
            tmp_mp3 = output_dir / f"{video_id}.mp3"

            if not tmp_mp3.exists():
                continue

            new_path = _rename_and_tag(
                tmp_mp3,
                dest_dir,
                entry,
                idx if is_playlist else None,
            )
            _cleanup_temp_source_files(output_dir, video_id)

            # Registrar en manifiesto
            manifest[video_id] = str(new_path.relative_to(dest_dir))
            _save_manifest(dest_dir, manifest)

            artist, title = _parse_artist_title(entry)
            print(f"  🎧  [{idx}/{effective}] {artist} - {title}.mp3")
            ok += 1

        # Safety net: renombrar archivos huérfanos con nombre de video ID
        orphans, manifest = _rename_id_files(
            output_dir, dest_dir, manifest, is_playlist,
            log_fn=lambda m: print(m),
            flat_entries=flat_entries,
        )
        ok += orphans

        if archive_path:
            archive_path.unlink(missing_ok=True)

        skipped = len(already_have)
        if is_playlist:
            parts = [f"{ok} nuevas"]
            if skipped:
                parts.append(f"{skipped} existentes omitidas")
            print(f"\n✔  Playlist: {', '.join(parts)} — {ok + skipped}/{effective} total")
        else:
            if ok == 0:
                print("  ❌  No se encontró el archivo MP3 generado", file=sys.stderr)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Descarga audio de YouTube en MP3 con nombre y tags correctos.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python yt_mp3.py https://www.youtube.com/watch?v=WcIcVapfqXw
  python yt_mp3.py "https://www.youtube.com/watch?v=LzInU71ljJQ&list=RDLzInU71ljJQ"
  python yt_mp3.py --limit 10 -q 320 -o ~/Musica "https://www.youtube.com/playlist?list=PLxxx"
        """,
    )
    parser.add_argument("urls", nargs="+", metavar="URL",
                        help="Una o más URLs de YouTube (videos o playlists).")
    parser.add_argument("-o", "--output", default="descargas", metavar="DIR",
                        help="Directorio base de salida (default: ./descargas).")
    parser.add_argument("-q", "--quality", default="192",
                        choices=["64", "128", "192", "256", "320"], metavar="KBPS",
                        help="Calidad en kbps (default: 192).")
    parser.add_argument("--limit", type=int, default=None, metavar="N",
                        help="Descargar solo las primeras N canciones de una playlist.")
    parser.add_argument("--no-playlist-folder", action="store_true",
                        help="No crear subcarpeta por playlist.")
    parser.add_argument("--max-path-length", type=int, default=MAX_SAFE_PATH_LENGTH,
                        metavar="N",
                        help="Límite total de longitud de ruta (default: 240).")

    args = parser.parse_args()
    set_max_safe_path_length(args.max_path_length)
    output_dir = Path(args.output).expanduser().resolve()

    print(f"📂  Destino  : {output_dir}")
    print(f"🎚   Calidad  : {args.quality} kbps")
    if args.limit:
        print(f"🔢  Límite   : {args.limit} canciones")
    print(f"🧱  Ruta máx. : {MAX_SAFE_PATH_LENGTH} chars")
    print(f"🔗  URLs     : {len(args.urls)}")

    download(
        args.urls,
        output_dir,
        args.quality,
        playlist_folder=not args.no_playlist_folder,
        limit=args.limit,
    )
    print("\n✔  ¡Listo!")


if __name__ == "__main__":
    main()
