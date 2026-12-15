#!/usr/bin/env python3
"""
app.py — Interfaz web para yt_mp3.py
Funciona en cualquier dispositivo con navegador (Linux, Windows, Mac, Android, iOS).
Iniciar con:  python3 app.py
Luego abrir:  http://localhost:5000
              http://<IP-LOCAL>:5000  (desde otro dispositivo en la misma red)
"""

import os
import re
import subprocess
import sys
import threading
import tempfile
import json
from urllib.parse import quote, unquote
from pathlib import Path

import requests

from flask import Flask, render_template, send_from_directory, jsonify, request, abort
from flask_socketio import SocketIO, emit

# Shared settings store
from settings_store import (
    get_max_path_length,
    get_last_limit,
    get_last_playlist_folder,
    load_recent_limits,
    load_recent_output_dirs,
    get_last_source,
    get_last_quality,
    load_output_dir,
    load_settings,
    save_max_path_length,
    save_last_limit,
    save_last_playlist_folder,
    save_last_source,
    save_last_quality,
    save_output_dir,
)

# Importar helpers de yt_mp3
from yt_mp3 import (
    MAX_SAFE_PATH_LENGTH,
    _cleanup_temp_source_files,
    _canonical_playlist_url,
    _determine_dest_dir,
    _extract_flat,
    _incremental_setup,
    _load_manifest,
    _parse_artist_title,
    _prune_manifest,
    _rename_id_files,
    _safe_track_path,
    _save_manifest,
    _youtube_ydl_tuning,
    resolve_youtube_js_runtime,
    set_max_safe_path_length,
    _write_id3_tags,
    _TITLE_NOISE,
)
import yt_dlp
from audio_library import (
    DEFAULT_MUSIC_DIR,
    SUPPORTED_AUDIO,
    apply_normalization_batch,
    clean_component,
    normalized_destination,
    normalize_youtube_ids,
    read_artist_title,
)
from song_catalog import compare_library, parse_song_list

# Spotify resolver (sin credenciales — usa embed público)
from spotify_resolver import (
    is_spotify_url,
    parse_spotify_url,
    playlist_info_and_tracks,
    track_from_id,
    album_tracks_from_id,
)

try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

DOWNLOADS_DIR = load_output_dir(Path(__file__).parent / "descargas")
DOWNLOADS_DIR.mkdir(exist_ok=True)
DIAGNOSTICS_DIR = Path(tempfile.gettempdir()) / "yt-stream-mp3-diagnostics"
DIAGNOSTICS_SAMPLE_VIDEO = DIAGNOSTICS_DIR / "sample-video.mp4"

app = Flask(__name__)
app.config["SECRET_KEY"] = "yt-mp3-secret"
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")


@app.context_processor
def inject_platform_base_path():
    """Hace que los endpoints del frontend funcionen bajo un prefijo proxy."""
    return {
        "platform_base_path": os.environ.get("YT_STREAM_MP3_BASE_PATH", "").rstrip("/")
    }

# Bloqueo simple para evitar descargas simultáneas
_download_lock = threading.Lock()
_stop_event = threading.Event()

# Estado observable para sincronizar reconexiones
_download_state: dict = {"active": False, "index": 0, "total": 0, "artist": "", "title": ""}


def _update_state(**kwargs):
    _download_state.update(kwargs)


def _probe_runtime_version(path: str) -> str:
    """Devuelve la versión del runtime JS si responde al flag --version."""
    try:
        completed = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return ""
    output = (completed.stdout or completed.stderr or "").strip()
    return output.splitlines()[0].strip() if output else ""


def _runtime_diagnostics() -> dict:
    """Devuelve el runtime JS detectado y su versión."""
    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    runtime_name = None
    runtime_path = None
    runtime_version = None
    if js_runtimes:
        runtime_name, runtime_cfg = next(iter(js_runtimes.items()))
        runtime_path = runtime_cfg.get("path")
        if runtime_path:
            runtime_version = _probe_runtime_version(runtime_path)
    return {
        "runtime_name": runtime_name,
        "runtime_path": runtime_path,
        "runtime_version": runtime_version,
        "warning": runtime_warning,
        "available": bool(js_runtimes),
    }


def _ensure_sample_video() -> Path:
    """Crea un video de prueba local para validación segura end-to-end."""
    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)
    if DIAGNOSTICS_SAMPLE_VIDEO.exists() and DIAGNOSTICS_SAMPLE_VIDEO.stat().st_size > 0:
        return DIAGNOSTICS_SAMPLE_VIDEO

    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=1:size=320x240:rate=25",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=1000:duration=1",
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(DIAGNOSTICS_SAMPLE_VIDEO),
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if completed.returncode != 0 or not DIAGNOSTICS_SAMPLE_VIDEO.exists():
        raise RuntimeError(
            "No se pudo generar el video de prueba local: "
            f"{(completed.stderr or completed.stdout or '').strip()}"
        )
    return DIAGNOSTICS_SAMPLE_VIDEO


def _make_diagnostic_logger(logs: list[dict]) -> object:
    """Logger compatible con yt-dlp que captura verbose/debug/warning/error."""
    class _Logger:
        def debug(self, msg):
            text = str(msg).strip()
            if text:
                logs.append({"level": "debug", "msg": text})

        def warning(self, msg):
            text = str(msg).strip()
            if text:
                logs.append({"level": "warning", "msg": text})

        def error(self, msg):
            text = str(msg).strip()
            if text:
                logs.append({"level": "error", "msg": text})

    return _Logger()


def _run_yt_dlp_diagnostic(
    url: str,
    *,
    download: bool,
    output_dir: Path | None = None,
) -> dict:
    """Ejecuta yt-dlp con verbose capturando logs para diagnóstico."""
    logs: list[dict] = []
    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    if runtime_warning:
        logs.append({"level": "warning", "msg": runtime_warning})

    opts: dict = {
        "verbose": True,
        "logger": _make_diagnostic_logger(logs),
        "quiet": False,
        "no_warnings": False,
        "ignoreerrors": False,
    }
    if url.startswith("file:"):
        opts["enable_file_urls"] = True
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes

    if download and output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        opts.update({
            "format": "bestaudio/best",
            "outtmpl": str(output_dir / "%(id)s.%(ext)s"),
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
                {"key": "FFmpegMetadata", "add_metadata": True},
            ],
            "noplaylist": True,
            "enable_file_urls": True,
        })

    result = {"ok": False, "logs": logs, "url": url}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=download)
        result["ok"] = True
        if isinstance(info, dict):
            result["title"] = info.get("title")
            result["id"] = info.get("id")
    except Exception as exc:
        result["error"] = str(exc)
    return result


# ---------------------------------------------------------------------------
# Rutas Flask
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


def _music_root() -> Path:
    return DEFAULT_MUSIC_DIR.expanduser().resolve()


def _sync_mounts() -> list[Path]:
    """Return actual device mounts, excluding empty directories below /media and /mnt."""
    roots = []
    uid = os.getuid() if hasattr(os, "getuid") else None
    gvfs_base = None
    if uid is not None:
        gvfs_base = Path(f"/run/user/{uid}/gvfs")
    # GVFS exposes each connected device as a child of its FUSE mount.
    if gvfs_base and gvfs_base.is_dir():
        try:
            roots.extend(child.resolve() for child in gvfs_base.iterdir() if child.is_dir())
        except OSError:
            pass
    candidates = [Path("/media") / os.environ.get("USER", ""), Path("/mnt")]
    for base in candidates:
        if not base.is_dir():
            continue
        try:
            # These locations often contain stale, root-owned directories after
            # removable media has been disconnected. Only trust real mounts.
            roots.extend(child.resolve() for child in base.iterdir() if child.is_dir() and child.is_mount())
        except OSError:
            continue
    return sorted(set(roots), key=str)


def _sync_local_destination() -> Path:
    """Default local music destination, configurable for another machine."""
    configured = os.environ.get("YT_STREAM_MP3_SYNC_DESTINATION")
    return Path(configured).expanduser().resolve() if configured else (Path.home() / "iPhoneMusic" / "Music").resolve()


def _sync_allowed_roots() -> list[Path]:
    roots = _sync_mounts()
    local_destination = _sync_local_destination()
    if local_destination.is_dir():
        roots.append(local_destination)
    return sorted(set(roots), key=str)


def _sync_folder_size(folder: Path) -> tuple[int, int]:
    total = count = 0
    for current, _dirs, files in os.walk(folder, followlinks=False):
        for name in files:
            path = Path(current) / name
            try:
                if path.is_file():
                    total += path.stat().st_size
                    if path.suffix.casefold() in SUPPORTED_AUDIO:
                        count += 1
            except OSError:
                continue
    return total, count


def _sync_audio_files(folder: Path) -> list[Path]:
    """Return supported audio tracks under a selected source folder."""
    return [path for path in folder.rglob("*")
            if path.is_file() and not path.is_symlink()
            and path.suffix.casefold() in SUPPORTED_AUDIO]


def _sync_audio_size(folder: Path) -> tuple[int, int]:
    tracks = _sync_audio_files(folder)
    size = 0
    for track in tracks:
        try:
            size += track.stat().st_size
        except OSError:
            continue
    return size, len(tracks)


def _sync_free_bytes(device_root: Path | str) -> int | None:
    """Read free space from mounted storage or query iOS over libimobiledevice."""
    device_path = str(device_root)
    device_id = None
    match = re.search(r"afc:host=([^,]+)", device_path)
    is_kio = device_path == "afc://iphone/"
    if is_kio:
        try:
            result = subprocess.run(["idevice_id", "-l"], capture_output=True, text=True,
                                    check=True, timeout=5)
            device_id = next((line.strip() for line in result.stdout.splitlines() if line.strip()), None)
        except (OSError, subprocess.SubprocessError):
            pass
    elif match:
        device_id = match.group(1)
    if device_id:
        try:
            result = subprocess.run(
                ["ideviceinfo", "-u", device_id, "-q", "com.apple.disk_usage",
                 "-k", "AmountDataAvailable"],
                capture_output=True, text=True, check=True, timeout=5,
            )
            return int(result.stdout.strip())
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    if is_kio:
        return None
    try:
        usage = os.statvfs(device_path)
        return usage.f_bavail * usage.f_frsize
    except OSError:
        return None


_KIO_AFC_DEVICE = "afc://iphone/"
_sync_jobs = {}
_sync_jobs_lock = threading.Lock()


def _sync_job_worker(job_id, selected, device, subfolder):
    """Copy one file at a time so the browser can report real progress."""
    import shutil
    job = _sync_jobs[job_id]
    try:
        root = _music_root()
        sources = [root / name for name in selected]
        files = [p for source in sources for p in _sync_audio_files(source)]
        job.update(total=len(files), done=0, current="Preparando…")
        if device == _KIO_AFC_DEVICE:
            checked_remote_dirs = set()
            remote_names_cache = {}
            for source_root in sources:
                root_rel = source_root.relative_to(root)
                remote_source_root = _kio_url(device, "/".join([subfolder, str(root_rel)]))
                if _kio_exists(remote_source_root) and not _kio_is_directory(remote_source_root):
                    skipped_in_folder = len(_sync_audio_files(source_root))
                    job.update(done=job["done"] + skipped_in_folder,
                               skipped=job.get("skipped", 0) + skipped_in_folder,
                               current=f"{source_root.name}: existe un archivo con ese nombre; carpeta omitida")
                    continue
                for source in _sync_audio_files(source_root):
                    rel = source.relative_to(root)
                    parent_parts = rel.parent.parts
                    remote_dir = _kio_url(device, subfolder)
                    for depth in range(1, len(parent_parts) + 1):
                        remote_dir = _kio_url(device, "/".join([subfolder, *parent_parts[:depth]]))
                        if remote_dir not in checked_remote_dirs:
                            _kio_ensure_directory(remote_dir)
                            checked_remote_dirs.add(remote_dir)
                    if remote_dir not in remote_names_cache:
                        remote_names_cache[remote_dir] = {
                            name.casefold() for name in _kio_list_names(remote_dir.rstrip("/") + "/", timeout=30)
                        }
                    existing_names = remote_names_cache[remote_dir]
                    if source.name.casefold() in existing_names:
                        job.update(done=job["done"] + 1, skipped=job.get("skipped", 0) + 1, current=source.name)
                        continue
                    result = subprocess.run(["kioclient5", "--noninteractive", "--platform", "offscreen", "copy", source.resolve().as_uri(), remote_dir], capture_output=True, text=True, check=False, timeout=3600)
                    if result.returncode:
                        raise OSError((result.stderr or result.stdout or f"Falló {source.name}").strip())
                    existing_names.add(source.name.casefold())
                    job.update(done=job["done"] + 1, copied=job.get("copied", 0) + 1, current=source.name)
        else:
            device_root = Path(device).resolve(strict=True)
            target = device_root / subfolder if subfolder else device_root
            target.mkdir(parents=True, exist_ok=True)
            for source_root in sources:
                for source in _sync_audio_files(source_root):
                    rel = source.relative_to(root)
                    dest = target / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists():
                        job.update(done=job["done"] + 1, skipped=job.get("skipped", 0) + 1, current=source.name)
                        continue
                    shutil.copy2(source, dest)
                    job.update(done=job["done"] + 1, copied=job.get("copied", 0) + 1, current=source.name)
        job.update(status="completed", current="")
    except Exception as exc:
        job.update(status="error", error=str(exc))


@app.route("/sync/progress/<job_id>")
def sync_progress(job_id):
    with _sync_jobs_lock:
        job = _sync_jobs.get(job_id)
        if not job:
            return jsonify({"error": "No se encontró la sincronización"}), 404
        return jsonify(dict(job))


def _kio_url(device: str, relative: str = "") -> str:
    if device != _KIO_AFC_DEVICE:
        raise ValueError("Dispositivo KIO no válido")
    if ".." in Path(relative).parts or Path(relative).is_absolute() or "://" in relative:
        raise ValueError("La ruta debe ser relativa al iPhone")
    components = [quote(part, safe="") for part in Path(relative).parts if part not in {"", "."}]
    return _KIO_AFC_DEVICE + "/".join(components)


def _kio_run(command: str, url: str, *, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["kioclient5", "--noninteractive", "--platform", "offscreen", command, url],
        capture_output=True, text=True, check=False, timeout=timeout,
    )


def _kio_list_names(url: str, *, timeout: int = 30) -> list[str]:
    result = _kio_run("ls", url, timeout=timeout)
    if result.returncode:
        raise OSError((result.stderr or result.stdout or "KIO no pudo leer la carpeta").strip())
    return [line.strip() for line in result.stdout.splitlines()
            if line.strip() and line.strip() != "."]


def _kio_is_directory(url: str) -> bool:
    result = _kio_run("stat", url, timeout=15)
    if result.returncode:
        return False
    mime = next((line.partition(" ")[2].strip() for line in result.stdout.splitlines()
                 if line.startswith("MIME_TYPE")), "")
    return mime == "inode/directory"


def _kio_exists(url: str) -> bool:
    parent, _, encoded_name = url.rstrip("/").rpartition("/")
    try:
        names = _kio_list_names(parent + "/", timeout=15)
    except OSError:
        return False
    return unquote(encoded_name).casefold() in {name.casefold() for name in names}


def _kio_ensure_directory(url: str) -> None:
    """Create an AFC folder by copying an empty local directory into its parent."""
    if _kio_is_directory(url):
        return
    if _kio_exists(url):
        raise FileExistsError(f"Hay un archivo con el mismo nombre que la carpeta de destino: {url}")
    parent, _, encoded_name = url.rstrip("/").rpartition("/")
    folder_name = unquote(encoded_name)
    with tempfile.TemporaryDirectory(prefix="music-sync-dir-") as temp_dir:
        local_dir = Path(temp_dir) / folder_name
        local_dir.mkdir()
        result = subprocess.run(
            ["kioclient5", "--noninteractive", "--platform", "offscreen", "copy",
             local_dir.resolve().as_uri(), parent + "/"],
            capture_output=True, text=True, check=False, timeout=60,
        )
    if result.returncode and not _kio_is_directory(url):
        detail = (result.stderr or result.stdout or "KIO no pudo crear la carpeta").strip()
        raise OSError(detail)
    if not _kio_is_directory(url):
        raise OSError(f"KIO no creó la carpeta de destino: {url}")


@app.route("/sync/devices")
def sync_devices():
    devices = []
    try:
        # Dolphin's KIO AFC backend exposes the same afc://iphone/ tree users
        # see in the file manager, including Music and Books.
        _kio_list_names(_KIO_AFC_DEVICE, timeout=10)
        devices.append({
            "path": _KIO_AFC_DEVICE, "name": "iPhone (Dolphin AFC)",
            "free_bytes": _sync_free_bytes(_KIO_AFC_DEVICE),
            "writable": True, "kind": "kio-afc",
        })
    except (OSError, subprocess.SubprocessError):
        pass
    for root in _sync_mounts():
        free = _sync_free_bytes(root)
        is_afc = "afc:host=" in str(root)
        devices.append({
            "path": str(root),
            "name": "iPhone (Documentos)" if is_afc else root.name,
            "free_bytes": free,
            "writable": os.access(root, os.W_OK),
            "kind": "afc-documents" if is_afc else "filesystem",
        })
    local_destination = _sync_local_destination()
    if local_destination.is_dir():
        devices.append({
            "path": str(local_destination),
            "name": "Carpeta local de música",
            "free_bytes": _sync_free_bytes(local_destination),
            "writable": os.access(local_destination, os.W_OK),
            "kind": "local-folder",
        })
    devices.sort(key=lambda device: (device["kind"] not in {"kio-afc", "afc-documents"}, device["kind"] != "kio-afc", device["name"].casefold()))
    return jsonify({"devices": devices, "source": str(_music_root())})


def _sync_target(device: str, subfolder: str, *, create: bool = False) -> tuple[Path, Path]:
    """Resolve a requested path inside an available mount or configured local folder."""
    if (".." in Path(subfolder).parts or Path(subfolder).is_absolute()
            or "://" in subfolder or subfolder.casefold().startswith("afc:")):
        raise ValueError("Ruta de destino no válida")
    device_root = Path(device).resolve(strict=True)
    if device_root not in _sync_allowed_roots() or not device_root.is_dir():
        raise ValueError("El destino ya no está disponible o no está admitido")
    target = device_root / subfolder if subfolder else device_root
    target.resolve().relative_to(device_root)
    if create:
        target.mkdir(parents=True, exist_ok=True)
    if target.exists() and not target.is_dir():
        raise ValueError("El destino no es una carpeta")
    return device_root, target


@app.route("/sync/browse", methods=["POST"])
def sync_browse():
    data = request.get_json(silent=True) or {}
    device = str(data.get("device") or "")
    relative = str(data.get("path") or "").strip().strip("/")
    try:
        if device == _KIO_AFC_DEVICE:
            url = _kio_url(device, relative)
            names = _kio_list_names(url)
            folders = [{"name": name} for name in names
                       if _kio_is_directory(_kio_url(device, f"{relative}/{name}".strip("/")))]
            return jsonify({"path": relative, "folders": folders})
        _root, folder = _sync_target(device, relative)
        entries = []
        if folder.is_dir():
            for item in sorted(folder.iterdir(), key=lambda path: (not path.is_dir(), path.name.casefold())):
                try:
                    if item.is_dir() and not item.is_symlink():
                        entries.append({"name": item.name})
                except OSError:
                    continue
        return jsonify({"path": relative, "folders": entries})
    except (OSError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/sync/open", methods=["POST"])
def sync_open():
    data = request.get_json(silent=True) or {}
    device = str(data.get("device") or "")
    relative = str(data.get("path") or "").strip().strip("/")
    try:
        if device == _KIO_AFC_DEVICE:
            url = _kio_url(device, relative)
            if not _kio_is_directory(url):
                return jsonify({"error": "No encontré esa carpeta en el iPhone"}), 404
            subprocess.Popen(["kioclient5", "exec", url], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return jsonify({"opened": url})
        _root, folder = _sync_target(device, relative, create=True)
        if sys.platform.startswith("linux"):
            subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            return jsonify({"error": "Abrir la carpeta del dispositivo está disponible en Linux y macOS"}), 400
        return jsonify({"opened": str(folder)})
    except (OSError, ValueError) as exc:
        return jsonify({"error": f"No se pudo abrir la carpeta: {exc}"}), 400


@app.route("/sync/scan")
def sync_scan():
    root = _music_root()
    if not root.is_dir():
        return jsonify({"error": f"No existe la carpeta de música: {root}"}), 404
    folders = []
    try:
        children = sorted((p for p in root.iterdir() if p.is_dir() and not p.is_symlink()), key=lambda p: p.name.casefold())
    except OSError as exc:
        return jsonify({"error": str(exc)}), 500
    for folder in children:
        size, count = _sync_audio_size(folder)
        folders.append({"name": folder.name, "bytes": size, "files": count})
    return jsonify({"source": str(root), "folders": folders})


@app.route("/sync/copy", methods=["POST"])
def sync_copy():
    data = request.get_json(silent=True) or {}
    selected = data.get("folders")
    device = str(data.get("device") or "")
    subfolder = str(data.get("subfolder") or "").strip().strip("/")
    if not isinstance(selected, list) or not selected:
        return jsonify({"error": "Selecciona al menos una carpeta"}), 400
    if not device or ".." in Path(subfolder).parts or Path(subfolder).is_absolute() or "://" in subfolder or subfolder.casefold().startswith("afc:"):
        return jsonify({"error": "Escribe una carpeta relativa, por ejemplo Documents/com.foobar2000.mobile. No pegues aquí una URL afc://; selecciona el iPhone en Dispositivo montado."}), 400
    # Validate and launch the transfer in the background; the browser polls
    # /sync/progress so users see completed and remaining file counts.
    try:
        root = _music_root()
        for name in selected:
            if not isinstance(name, str) or name in {"", ".", ".."} or Path(name).name != name:
                return jsonify({"error": "Selección de carpetas no válida"}), 400
            if not (root / name).is_dir() or (root / name).is_symlink():
                return jsonify({"error": f"La carpeta ya no existe: {name}"}), 400
        if device == _KIO_AFC_DEVICE:
            remote = _kio_url(device, subfolder)
            if not _kio_is_directory(remote):
                return jsonify({"error": "La carpeta de destino no existe en el iPhone"}), 404
            free = _sync_free_bytes(device)
        else:
            device_root = Path(device).resolve(strict=True)
            device_root, target = _sync_target(device, subfolder, create=True)
            free = _sync_free_bytes(device_root)
        required = sum(_sync_audio_size(root / name)[0] for name in selected)
        if free is not None and required > free:
            return jsonify({"error": "No hay espacio suficiente en el destino", "required_bytes": required, "free_bytes": free}), 507
        job_id = os.urandom(12).hex()
        with _sync_jobs_lock:
            _sync_jobs[job_id] = {"status": "running", "done": 0, "total": 0, "copied": 0, "skipped": 0, "current": "Iniciando…", "error": ""}
        threading.Thread(target=_sync_job_worker, args=(job_id, selected, device, subfolder), daemon=True).start()
        return jsonify({"job_id": job_id, "required_bytes": required, "free_bytes": free,
                        "target": remote if device == _KIO_AFC_DEVICE else str(target)})
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return jsonify({"error": f"No se pudo iniciar la copia: {exc}"}), 400


@app.route("/sync/compare", methods=["POST"])
def sync_compare():
    data = request.get_json(silent=True) or {}
    selected = data.get("folders")
    device = str(data.get("device") or "")
    subfolder = str(data.get("subfolder") or "").strip().strip("/")
    if not isinstance(selected, list) or not selected:
        return jsonify({"error": "Selecciona al menos una carpeta"}), 400
    if not device or ".." in Path(subfolder).parts or Path(subfolder).is_absolute() or "://" in subfolder or subfolder.casefold().startswith("afc:"):
        return jsonify({"error": "Escribe una carpeta relativa, por ejemplo Documents/com.foobar2000.mobile. No pegues aquí una URL afc://; selecciona el iPhone en Dispositivo montado."}), 400
    if device == _KIO_AFC_DEVICE:
        try:
            root = _music_root()
            missing = []
            present_tracks = []
            conflicts = []
            present_count = total = 0
            remote_names_cache = {}
            for name in selected:
                if not isinstance(name, str) or name in {"", ".", ".."} or Path(name).name != name:
                    return jsonify({"error": "Selección de carpetas no válida"}), 400
                source = root / name
                if not source.is_dir() or source.is_symlink():
                    return jsonify({"error": f"La carpeta ya no existe: {name}"}), 400
                remote_source = _kio_url(device, "/".join(part for part in [subfolder, name] if part))
                blocked = _kio_exists(remote_source) and not _kio_is_directory(remote_source)
                for source in _sync_audio_files(source):
                    total += 1
                    item = {"path": str(source.relative_to(root)), "bytes": source.stat().st_size}
                    if blocked:
                        conflicts.append(item)
                        continue
                    relative_dir = source.parent.relative_to(root)
                    remote_dir = _kio_url(device, "/".join(part for part in [subfolder, str(relative_dir)] if part))
                    if remote_dir not in remote_names_cache:
                        try:
                            remote_names_cache[remote_dir] = {item.casefold() for item in _kio_list_names(remote_dir.rstrip("/") + "/")}
                        except OSError:
                            remote_names_cache[remote_dir] = set()
                    remote_names = remote_names_cache[remote_dir]
                    if source.name.casefold() in remote_names:
                        present_count += 1
                        present_tracks.append(item)
                    else:
                        missing.append(item)
            missing.sort(key=lambda item: item["path"].casefold())
            present_tracks.sort(key=lambda item: item["path"].casefold())
            conflicts.sort(key=lambda item: item["path"].casefold())
            return jsonify({"total": total, "present": present_count, "present_tracks": present_tracks,
                            "missing": missing, "conflicts": conflicts,
                            "missing_bytes": sum(item["bytes"] for item in missing),
                            "target": _kio_url(device, subfolder)})
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return jsonify({"error": f"No se pudo comparar con el contenido de Dolphin: {exc}"}), 502
    try:
        device_root = Path(device).resolve(strict=True)
        device_root, target = _sync_target(device, subfolder)
        root = _music_root()
        source_files = []
        conflicting_roots = set()
        for name in selected:
            if not isinstance(name, str) or name in {"", ".", ".."} or Path(name).name != name:
                return jsonify({"error": "Selección de carpetas no válida"}), 400
            source = root / name
            if not source.is_dir() or source.is_symlink():
                return jsonify({"error": f"La carpeta ya no existe: {name}"}), 400
            destination_root = target / name
            if destination_root.exists() and not destination_root.is_dir():
                conflicting_roots.add(name.casefold())
            for current, _dirs, files in os.walk(source, followlinks=False):
                for filename in files:
                    path = Path(current) / filename
                    if path.suffix.casefold() in SUPPORTED_AUDIO and path.is_file():
                        source_files.append((path, path.relative_to(root)))
        destination_files = set()
        for current, _dirs, files in os.walk(target, followlinks=False) if target.is_dir() else []:
            for filename in files:
                path = Path(current) / filename
                if path.suffix.casefold() in SUPPORTED_AUDIO and path.is_file():
                    destination_files.add(str(path.relative_to(target)).casefold())
        missing = []
        present_tracks = []
        conflicts = []
        present_count = 0
        for source, relative in source_files:
            relative_text = str(relative)
            item = {"path": relative_text, "bytes": source.stat().st_size}
            if relative.parts[0].casefold() in conflicting_roots:
                conflicts.append(item)
                continue
            if relative_text.casefold() in destination_files:
                present_count += 1
                present_tracks.append(item)
            else:
                missing.append(item)
        missing.sort(key=lambda item: item["path"].casefold())
        present_tracks.sort(key=lambda item: item["path"].casefold())
        conflicts.sort(key=lambda item: item["path"].casefold())
        return jsonify({"total": len(source_files), "present": present_count, "present_tracks": present_tracks,
                        "missing": missing, "conflicts": conflicts,
                        "missing_bytes": sum(item["bytes"] for item in missing), "target": str(target)})
    except (OSError, ValueError) as exc:
        return jsonify({"error": f"No se pudo comparar el destino: {exc}"}), 400


def _mark_catalog_download(catalog_dir: Path, artist: str, title: str, audio_path: Path) -> None:
    """Persist a successful selection in the catalog report."""
    report_path = catalog_dir / "catalogo.json"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        for track in report.get("tracks", []):
            if track.get("artist") == artist and track.get("title") == title:
                track["status"] = "descargada"
                track["local_path"] = str(audio_path.resolve().relative_to(DOWNLOADS_DIR.resolve()))
                break
        temp_path = report_path.with_suffix(".json.tmp")
        temp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(report_path)
    except (OSError, ValueError, TypeError):
        pass


@app.route("/library/scan")
def scan_music_library():
    """Return a page of audio files for preview without changing anything."""
    root = _music_root()
    if not root.is_dir():
        return jsonify({"error": f"No existe la carpeta de música: {root}"}), 404
    try:
        offset = max(0, int(request.args.get("offset", 0)))
        limit = min(200, max(1, int(request.args.get("limit", 100))))
    except ValueError:
        return jsonify({"error": "paginación inválida"}), 400
    files = sorted(
        (path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_AUDIO),
        key=lambda path: str(path).casefold(),
    )
    page = files[offset:offset + limit]
    items = []
    for path in page:
        artist, title = read_artist_title(path)
        items.append({"path": str(path.relative_to(root)), "name": path.name,
                      "artist": artist, "title": title})
    return jsonify({"root": str(root), "total": len(files), "offset": offset,
                    "limit": limit, "items": items})


@app.route("/library/apply", methods=["POST"])
def apply_music_library_changes():
    """Write reviewed artist/title tags and normalize filenames."""
    root = _music_root()
    data = request.get_json(silent=True) or {}
    items = data.get("items")
    if not isinstance(items, list) or not items or len(items) > 200:
        return jsonify({"error": "Selecciona entre 1 y 200 archivos"}), 400
    plans = []
    seen_sources = set()
    for item in items:
        try:
            relative = Path(item.get("path", ""))
            source = (root / relative).resolve(strict=True)
            source.relative_to(root)
        except (AttributeError, OSError, ValueError):
            return jsonify({"error": "Ruta de archivo inválida"}), 400
        if not source.is_file() or source.suffix.lower() not in SUPPORTED_AUDIO:
            return jsonify({"error": "Archivo de audio inválido"}), 400
        artist, title = clean_component(item.get("artist")), clean_component(item.get("title"))
        if not artist or not title:
            return jsonify({"error": f"Artista y canción son obligatorios: {source.name}"}), 400
        source_key = str(source)
        if source_key in seen_sources:
            return jsonify({"error": f"Archivo repetido en la selección: {source.name}"}), 400
        seen_sources.add(source_key)
        destination = normalized_destination(source, artist, title)
        plans.append((source, destination, artist, title))
    result = apply_normalization_batch(plans)
    for item in result["updated"]:
        item["old"] = str(Path(item["old"]).relative_to(root))
        item["new"] = str(Path(item["new"]).relative_to(root))
    for item in result["errors"]:
        try:
            item["file"] = str(Path(item["file"]).relative_to(root))
        except ValueError:
            pass
    return jsonify(result)


@app.route("/library/normalize-youtube-ids", methods=["POST"])
def normalize_music_youtube_ids():
    """Clean unwanted punctuation and YouTube IDs from names and metadata in MUSICA."""
    root = _music_root()
    if not root.is_dir():
        return jsonify({"error": f"No existe la carpeta de música: {root}"}), 404
    result = normalize_youtube_ids(root)
    for item in result["updated"]:
        item["old"] = str(Path(item["old"]).relative_to(root))
        item["new"] = str(Path(item["new"]).relative_to(root))
    for item in result["errors"]:
        item["file"] = str(Path(item["file"]).relative_to(root))
    return jsonify(result)


@app.route("/catalog/analyze", methods=["POST"])
def analyze_song_catalog():
    """Compare an uploaded text/CSV/Python song list with the local library."""
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return jsonify({"error": "Selecciona un archivo .txt, .csv o .py"}), 400
    suffix = Path(upload.filename).suffix.casefold()
    if suffix not in {".txt", ".csv", ".py"}:
        return jsonify({"error": "Formato no admitido. Usa .txt, .csv o .py"}), 400
    payload = upload.stream.read(4 * 1024 * 1024 + 1)
    try:
        tracks, warnings = parse_song_list(upload.filename, payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    library_root = _music_root()
    if not library_root.is_dir():
        return jsonify({"error": f"No existe la biblioteca musical: {library_root}"}), 404
    items = compare_library(tracks, [library_root, DOWNLOADS_DIR])

    from datetime import datetime
    list_root = DOWNLOADS_DIR / "Listas"
    list_root.mkdir(parents=True, exist_ok=True)
    label = clean_component(Path(upload.filename).stem)[:72] or "Lista de canciones"
    folder = label
    number = 2
    while (list_root / folder).exists():
        folder = f"{label} ({number})"
        number += 1
    catalog_dir = list_root / folder
    catalog_dir.mkdir()
    lines = [f"{item['artist']} - {item['title']}" for item in items]
    (catalog_dir / "lista.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = {
        "source_file": Path(upload.filename).name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "library_root": str(library_root),
        "tracks": items,
    }
    (catalog_dir / "catalogo.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return jsonify({
        "catalog_folder": folder,
        "catalog_path": str(catalog_dir),
        "total": len(items),
        "found": sum(item["status"] == "encontrada" for item in items),
        "missing": sum(item["status"] == "faltante" for item in items),
        "warnings": warnings,
        "tracks": items,
    })


@app.route("/catalog/search", methods=["POST"])
def search_catalog_song():
    """Find candidate YouTube videos for one missing catalog entry."""
    data = request.get_json(silent=True) or {}
    artist = re.sub(r"\s+", " ", str(data.get("artist") or "")).strip()[:120]
    title = re.sub(r"\s+", " ", str(data.get("title") or "")).strip()[:160]
    if not artist or not title:
        return jsonify({"error": "Artista y canción son obligatorios"}), 400
    js_runtimes, _warning = resolve_youtube_js_runtime()
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "noplaylist": True}
    opts.update(_youtube_ydl_tuning(js_runtimes))
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            result = ydl.extract_info(f"ytsearch5:{artist} - {title}", download=False) or {}
    except Exception as exc:
        return jsonify({"error": f"Falló la búsqueda en YouTube: {exc}"}), 502
    entries = [entry for entry in (result.get("entries") or []) if entry and entry.get("id")]
    candidates = []
    for entry in entries[:5]:
        video_id = str(entry["id"])
        candidates.append({
            "id": video_id,
            "title": str(entry.get("title") or "Sin título"),
            "channel": str(entry.get("channel") or entry.get("uploader") or "Canal desconocido"),
            "duration": entry.get("duration"),
            "url": f"https://www.youtube.com/watch?v={video_id}",
        })
    return jsonify({"artist": artist, "title": title, "candidates": candidates})


@app.route("/catalog/copy", methods=["POST"])
def copy_catalog_tracks():
    """Copy selected local catalog tracks into a user-named output folder."""
    data = request.get_json(silent=True) or {}
    catalog_folder = str(data.get("catalog_folder") or "").strip()
    folder_name = clean_component(str(data.get("folder_name") or ""))[:100]
    track_ids = data.get("track_ids")
    if not catalog_folder or catalog_folder in {".", ".."} or "/" in catalog_folder or "\\" in catalog_folder:
        return jsonify({"error": "Lista no válida"}), 400
    if not folder_name:
        return jsonify({"error": "Escribe un nombre para la carpeta"}), 400
    if not isinstance(track_ids, list) or not track_ids:
        return jsonify({"error": "Selecciona al menos una canción"}), 400

    list_root = (DOWNLOADS_DIR / "Listas").resolve()
    catalog_dir = (list_root / catalog_folder).resolve()
    try:
        catalog_dir.relative_to(list_root)
    except ValueError:
        return jsonify({"error": "Lista no válida"}), 400
    report_path = catalog_dir / "catalogo.json"
    if not catalog_dir.is_dir() or not report_path.is_file():
        return jsonify({"error": "No encontré el informe de esa lista"}), 404
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return jsonify({"error": "No se pudo leer el informe de la lista"}), 500

    wanted = {str(item) for item in track_ids}
    available_roots = [_music_root(), DOWNLOADS_DIR.resolve()]
    selected = [track for track in report.get("tracks", []) if str(track.get("id")) in wanted]
    if len(selected) != len(wanted):
        return jsonify({"error": "La selección contiene canciones no válidas"}), 400
    target_dir = DOWNLOADS_DIR / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)
    copied, missing, errors = [], [], []
    for track in selected:
        raw_path = Path(str(track.get("local_path") or ""))
        source = raw_path if raw_path.is_absolute() else DOWNLOADS_DIR / raw_path
        try:
            source = source.resolve(strict=True)
            if not source.is_file() or source.suffix.casefold() not in SUPPORTED_AUDIO:
                raise ValueError("No es un archivo de audio válido")
            if not any(source.is_relative_to(root.resolve()) for root in available_roots):
                raise ValueError("El archivo está fuera de las bibliotecas permitidas")
        except (OSError, ValueError):
            missing.append(f"{track.get('artist')} - {track.get('title')}")
            continue

        base = clean_component(f"{track.get('artist', '')} - {track.get('title', '')}") or source.stem
        destination = target_dir / f"{base}{source.suffix.lower()}"
        counter = 2
        while destination.exists():
            if destination.is_file() and destination.stat().st_size == source.stat().st_size:
                break
            destination = target_dir / f"{base} ({counter}){source.suffix.lower()}"
            counter += 1
        if destination.exists():
            continue
        try:
            import shutil
            shutil.copy2(source, destination)
            copied.append(destination.name)
        except OSError as exc:
            errors.append(f"{source.name}: {exc}")

    return jsonify({
        "folder": str(target_dir), "copied": copied, "count": len(copied),
        "missing": missing, "errors": errors,
    })


@app.route("/health")
def health():
    """Endpoint liviano para el gateway y el catálogo del Control Center."""
    return jsonify({"status": "ok"})


@app.route("/settings", methods=["GET", "POST"])
def settings():
    """Lee o actualiza ajustes compartidos entre web y GUI."""
    global DOWNLOADS_DIR
    if request.method == "GET":
        settings = load_settings()
        current_output_dir = str(load_output_dir(DOWNLOADS_DIR))
        recent_output_dirs = [current_output_dir]
        for item in load_recent_output_dirs():
            if item not in recent_output_dirs:
                recent_output_dirs.append(item)
        return jsonify({
            "max_path_length": get_max_path_length(settings),
            "output_dir": current_output_dir,
            "recent_output_dirs": recent_output_dirs,
            "last_source": get_last_source(settings),
            "last_quality": get_last_quality(settings),
            "last_limit": get_last_limit(settings),
            "last_playlist_folder": get_last_playlist_folder(settings),
            "recent_limits": load_recent_limits(),
        })

    data = request.get_json(silent=True) or {}
    response: dict = {}

    if "max_path_length" in data:
        try:
            response["max_path_length"] = save_max_path_length(int(data["max_path_length"]))
        except (TypeError, ValueError):
            return jsonify({"error": "max_path_length inválido"}), 400

    if "output_dir" in data:
        raw_output = (data.get("output_dir") or "").strip()
        if not raw_output:
            return jsonify({"error": "output_dir inválido"}), 400
        normalized = save_output_dir(raw_output)
        DOWNLOADS_DIR = normalized
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        response["output_dir"] = str(DOWNLOADS_DIR)
        response["recent_output_dirs"] = [str(DOWNLOADS_DIR)] + [
            item for item in load_recent_output_dirs()
            if item != str(DOWNLOADS_DIR)
        ]

    if "last_source" in data:
        response["last_source"] = save_last_source(data.get("last_source"))

    if "last_quality" in data:
        response["last_quality"] = save_last_quality(data.get("last_quality"))

    if "last_limit" in data:
        response["last_limit"] = save_last_limit(data.get("last_limit"))

    if "last_playlist_folder" in data:
        response["last_playlist_folder"] = save_last_playlist_folder(data.get("last_playlist_folder"))

    if not response:
        return jsonify({"error": "sin cambios"}), 400

    return jsonify(response)


@app.route("/files")
def list_files():
    """Lista todos los MP3 disponibles (recursivo)."""
    files = []
    for mp3 in sorted(DOWNLOADS_DIR.rglob("*.mp3")):
        rel = mp3.relative_to(DOWNLOADS_DIR)
        files.append({
            "name": mp3.name,
            "path": str(rel),
            "folder": str(rel.parent) if rel.parent != Path(".") else "",
            "size_mb": round(mp3.stat().st_size / 1_048_576, 1),
        })
    return jsonify(files)


@app.route("/files/clear", methods=["POST"])
def clear_files():
    """Elimina todos los MP3 descargados (recursivo)."""
    removed = 0
    errors = 0
    for mp3 in DOWNLOADS_DIR.rglob("*.mp3"):
        try:
            mp3.unlink()
            removed += 1
        except OSError:
            errors += 1

    return jsonify({"removed": removed, "errors": errors})


@app.route("/files/delete", methods=["POST"])
def delete_file():
    """Elimina un MP3 específico por ruta relativa dentro de descargas."""
    data = request.get_json(silent=True) or {}
    rel_path = (data.get("path") or "").strip()
    if not rel_path:
        return jsonify({"error": "path requerido"}), 400

    target = Path(rel_path)
    if (
        ".." in target.parts
        or target.is_absolute()
        or target.suffix.lower() != ".mp3"
    ):
        return jsonify({"error": "path inválido"}), 400

    full_path = DOWNLOADS_DIR / target
    if not full_path.exists():
        return jsonify({"error": "archivo no encontrado"}), 404

    try:
        full_path.unlink()
    except OSError:
        return jsonify({"error": "no se pudo eliminar"}), 500

    return jsonify({"deleted": rel_path})


@app.route("/files/open-folder", methods=["POST"])
def open_folder():
    """Abre la carpeta de descargas en el explorador de archivos del sistema."""
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(DOWNLOADS_DIR)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(DOWNLOADS_DIR)])
        else:
            subprocess.Popen(["xdg-open", str(DOWNLOADS_DIR)])
        return jsonify({"opened": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/download/stop", methods=["POST"])
def stop_download_http():
    """Solicita detener la descarga activa."""
    _stop_event.set()
    return jsonify({"stopping": True})


@app.route("/status")
def download_status():
    """Estado actual de la descarga para sync tras reconexión."""
    return jsonify(_download_state)


@app.route("/diagnostics/runtime")
def runtime_diagnostics():
    """Diagnóstico ligero del runtime JS y yt-dlp."""
    info = _runtime_diagnostics()
    info["yt_dlp_version"] = getattr(yt_dlp.version, "__version__", "")
    return jsonify(info)


@app.route("/diagnostics/verbose", methods=["POST"])
def diagnostics_verbose():
    """Ejecuta yt-dlp en modo verbose sin descargar, usando la URL enviada."""
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "url requerida"}), 400
    result = _run_yt_dlp_diagnostic(url, download=False)
    return jsonify(result)


@app.route("/diagnostics/smoke", methods=["POST"])
def diagnostics_smoke():
    """Prueba segura end-to-end usando un video de prueba local."""
    sample = _ensure_sample_video()
    sample_url = sample.as_uri()
    smoke_dir = Path(tempfile.mkdtemp(prefix="smoke-output-", dir=str(DIAGNOSTICS_DIR)))
    result = _run_yt_dlp_diagnostic(sample_url, download=True, output_dir=smoke_dir)
    result["sample_video"] = str(sample)
    result["output_dir"] = str(smoke_dir)
    if result.get("ok"):
        result["downloaded_files"] = [str(p.relative_to(smoke_dir)) for p in smoke_dir.glob("*") if p.is_file()]
    return jsonify(result)


@app.route("/diagnostics/sample-video.mp4")
def diagnostics_sample_video():
    """Sirve el video local de prueba para validar la ruta de descarga."""
    sample = _ensure_sample_video()
    return send_from_directory(DIAGNOSTICS_DIR, sample.name, mimetype="video/mp4")


@app.route("/download/<path:filepath>")
def download_file(filepath):
    """Sirve el MP3 para descarga."""
    safe = Path(filepath)
    if ".." in safe.parts:
        abort(400)
    return send_from_directory(
        DOWNLOADS_DIR,
        str(safe),
        as_attachment=True,
        mimetype="audio/mpeg",
    )


# ---------------------------------------------------------------------------
# SocketIO — descarga con progreso en tiempo real
# ---------------------------------------------------------------------------

@socketio.on("start_download")
def handle_download(data: dict):
    url = (data.get("url") or "").strip()
    catalog_folder = str(data.get("catalog_folder") or "").strip()
    quality = data.get("quality", "192")
    save_last_quality(quality)
    limit = int(data.get("limit") or 0) or None
    if not catalog_folder:
        save_last_limit(limit)
    playlist_folder = bool(data.get("playlist_folder", True))
    if not catalog_folder:
        save_last_playlist_folder(playlist_folder)
    full_playlist = bool(data.get("full_playlist", True))
    max_path_length = int(data.get("max_path_length") or 0) or get_max_path_length(load_settings())
    last_source = str(data.get("last_source") or "").strip().lower()
    if last_source in {"youtube", "spotify"}:
        save_last_source(last_source)

    if not url:
        emit("error", {"msg": "URL vacía."})
        return

    catalog_output = None
    catalog_track = None
    if catalog_folder:
        safe_folder = catalog_folder
        catalog_root = (DOWNLOADS_DIR / "Listas").resolve()
        catalog_output = (catalog_root / safe_folder).resolve()
        try:
            catalog_output.relative_to(catalog_root)
        except ValueError:
            emit("error", {"msg": "Carpeta de catálogo inválida."})
            return
        if (not safe_folder or safe_folder in {".", ".."}
                or "/" in safe_folder or "\\" in safe_folder
                or len(safe_folder) > 120 or not catalog_output.is_dir()):
            emit("error", {"msg": "La carpeta del catálogo ya no existe. Vuelve a subir la lista."})
            return
        artist = " ".join(str(data.get("catalog_artist") or "").split())[:120]
        title = " ".join(str(data.get("catalog_title") or "").split())[:160]
        if not artist or not title:
            emit("error", {"msg": "Artista y canción del catálogo son obligatorios."})
            return
        catalog_track = {"artist": artist, "title": title}

    if not _download_lock.acquire(blocking=False):
        emit("error", {"msg": "Ya hay una descarga en progreso. Espera a que termine."})
        return

    stopped = False
    _stop_event.clear()
    _update_state(active=True, index=0, total=0, artist="", title="")
    try:
        if is_spotify_url(url):
            stopped = _run_spotify_download(url, quality, limit, playlist_folder, max_path_length)
        else:
            stopped = _run_download(
                url, quality, limit, playlist_folder, full_playlist, max_path_length,
                output_dir=catalog_output, metadata_override=catalog_track,
            )
    except Exception as exc:  # pragma: no cover - error inesperado en runtime
        emit("error", {"msg": f"Error inesperado: {exc}"})
    finally:
        _update_state(active=False)
        _download_lock.release()
        emit("done", {"stopped": bool(stopped)})


@socketio.on("stop_download")
def handle_stop_download():
    """Marca la descarga actual para detenerse."""
    _stop_event.set()


@socketio.on("connect")
def handle_connect():
    """Al reconectar, envía el estado actual al cliente."""
    if _download_state.get("active"):
        emit("resuming", _download_state)


def _emit(event: str, data: dict):
    socketio.emit(event, data)


def _format_download_error(exc: Exception) -> str:
    """Normaliza errores de yt-dlp para mostrar pistas accionables."""
    message = str(exc)
    if "HTTP Error 403" in message:
        return (
            f"{message}\n"
            "Sugerencia: actualiza yt-dlp, verifica el runtime JS y, si el video sigue bloqueado, "
            "usa cookies exportadas del navegador o prueba otra URL/client."
        )
    return message


def _apply_js_runtime_opts(
    opts: dict,
    js_runtimes: dict[str, dict[str, str]] | None = None,
) -> bool:
    """Agrega el runtime JS detectado a las opciones de yt-dlp."""
    if js_runtimes is None:
        js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    else:
        runtime_warning = None
    if runtime_warning:
        _emit("log", {"msg": runtime_warning})
    if not js_runtimes:
        _emit(
            "error",
            {"msg": "Falta runtime JS compatible; no se puede descargar desde YouTube."},
        )
        return False
    opts["js_runtimes"] = js_runtimes
    return True


def _run_download(
    url: str,
    quality: str,
    limit: int | None,
    playlist_folder: bool,
    full_playlist: bool,
    max_path_length: int = MAX_SAFE_PATH_LENGTH,
    output_dir: Path | None = None,
    metadata_override: dict | None = None,
):
    download_root = output_dir or DOWNLOADS_DIR
    download_root.mkdir(parents=True, exist_ok=True)
    if full_playlist:
        url = _canonical_playlist_url(url)

    if _stop_event.is_set():
        _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
        return True

    set_max_safe_path_length(max_path_length)
    _emit("log", {"msg": f"🔍 Analizando URL…"})

    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    if runtime_warning:
        _emit("log", {"msg": runtime_warning})
    if not js_runtimes:
        _emit(
            "error",
            {"msg": "Falta runtime JS compatible; no se puede descargar desde YouTube."},
        )
        return False

    if full_playlist:
        try:
            flat_info, flat_entries = _extract_flat(
                url,
                limit,
                js_runtimes=js_runtimes,
            )
        except Exception:
            flat_info, flat_entries = {}, []

        # Check cancellation during flat extraction
        if _stop_event.is_set():
            _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
            return True

        total = len(flat_entries)
        is_playlist = total > 1
        effective = min(total, limit) if (limit and total) else (total or 1)
    else:
        flat_info, flat_entries = {}, []
        total = 1
        is_playlist = False
        effective = 1

    if is_playlist:
        suffix = " (limitado)" if limit and limit < total else ""
        _emit("log", {"msg": f"📋 Playlist: {effective} canciones{suffix}"})
    else:
        _emit("log", {"msg": "🎵 Video individual detectado"})
        if not full_playlist:
            _emit("log", {"msg": "🔢 Modo índice: solo se descargará el video del enlace"})

    # Determinar carpeta destino y preparar descarga incremental
    dest_dir = _determine_dest_dir(download_root, is_playlist, playlist_folder, flat_info)

    archive_path = None
    manifest: dict[str, str] = {}
    already_have: set[str] = set()

    if flat_entries:
        manifest, already_have, archive_path = _incremental_setup(
            dest_dir,
            flat_entries,
            output_dir=download_root,
            log_fn=lambda m: _emit("log", {"msg": m}),
        )
        to_download = effective - len(already_have)

        if to_download <= 0:
            _emit("log", {"msg": "✔ Todas las canciones ya están descargadas"})
            if archive_path:
                archive_path.unlink(missing_ok=True)
            return False
    else:
        to_download = effective

    _emit("progress_init", {"total": to_download})

    current: dict = {"index": 0, "last_file": None}

    def progress_hook(d: dict):
        if _stop_event.is_set():
            raise yt_dlp.utils.DownloadCancelled("Detenida por el usuario")

        if d["status"] == "downloading":
            # Use video ID to detect a new track — yt-dlp downloads multiple
            # fragments per video (audio + video streams), each with a different
            # filename, so tracking by filename causes the counter to spike.
            info_dict = d.get("info_dict") or {}
            track_key = info_dict.get("id") or d.get("filename")
            if track_key and track_key != current["last_file"]:
                current["last_file"] = track_key
                current["index"] += 1
                _emit("track_start", {"index": current["index"], "total": to_download})

            downloaded = d.get("downloaded_bytes", 0)
            total_b = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
            speed = d.get("speed") or 0
            if total_b:
                pct = round(downloaded / total_b * 100, 1)
                speed_kb = round(speed / 1024, 1)
                _emit("progress", {"pct": pct, "speed_kb": speed_kb,
                                   "index": current["index"], "total": to_download})

        elif d["status"] == "finished":
            _emit("log", {"msg": "  ✅ Convirtiendo a MP3…"})

    outtmpl = str(download_root / "%(id)s.%(ext)s")
    opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": quality},
            {"key": "FFmpegMetadata", "add_metadata": True},
        ],
        "progress_hooks": [progress_hook],
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }
    opts.update(_youtube_ydl_tuning(js_runtimes))

    if not _apply_js_runtime_opts(opts, js_runtimes=js_runtimes):
        return False

    def _match_filter(_info, *, incomplete=False):
        if _stop_event.is_set():
            raise yt_dlp.utils.DownloadCancelled("Detenida por el usuario")
        return None

    opts["match_filter"] = _match_filter

    if limit:
        opts["playlistend"] = limit
    if not full_playlist:
        opts["noplaylist"] = True
    if archive_path:
        opts["download_archive"] = str(archive_path)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True) or {}
    except yt_dlp.utils.DownloadCancelled:
        _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
        if archive_path:
            archive_path.unlink(missing_ok=True)
        return True
    except yt_dlp.utils.DownloadError as exc:
        _emit("error", {"msg": _format_download_error(exc)})
        if archive_path:
            archive_path.unlink(missing_ok=True)
        return False

    # list() fuerza materialización de LazyList/generadores de yt-dlp
    entries = list(info.get("entries") or []) if is_playlist else [info]
    entries = [e for e in entries if e]

    ok = 0
    for idx, entry in enumerate(entries, start=1):
        if _stop_event.is_set():
            _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
            if archive_path:
                archive_path.unlink(missing_ok=True)
            return True

        video_id = entry.get("id", "")
        tmp_mp3 = download_root / f"{video_id}.mp3"
        if not tmp_mp3.exists():
            continue

        artist, title = _parse_artist_title(entry)
        if metadata_override and not is_playlist:
            artist = metadata_override["artist"]
            title = metadata_override["title"]
        try:
            new_path = _safe_track_path(dest_dir, artist, title)
        except ValueError as exc:
            _emit("error", {"msg": str(exc)})
            continue

        counter = 1
        while new_path.exists() and new_path != tmp_mp3:
            try:
                new_path = _safe_track_path(dest_dir, artist, title, counter=counter)
            except ValueError as exc:
                _emit("error", {"msg": str(exc)})
                break
            counter += 1
        else:
            tmp_mp3.rename(new_path)
            tag_info = entry
            if metadata_override and not is_playlist:
                tag_info = {**entry, "artist": artist, "track": title}
            _write_id3_tags(new_path, tag_info, idx if is_playlist else None)
            if metadata_override and not is_playlist:
                from mutagen.id3 import ID3, ID3NoHeaderError, TIT2, TPE1
                try:
                    catalog_tags = ID3(str(new_path))
                except ID3NoHeaderError:
                    catalog_tags = ID3()
                catalog_tags["TPE1"] = TPE1(encoding=3, text=artist)
                catalog_tags["TIT2"] = TIT2(encoding=3, text=title)
                catalog_tags.save(str(new_path))
                _mark_catalog_download(download_root, artist, title, new_path)
            _cleanup_temp_source_files(download_root, video_id)

            # Registrar en manifiesto
            manifest[video_id] = str(new_path.relative_to(dest_dir))
            _save_manifest(dest_dir, manifest)

            rel_path = str(new_path.resolve().relative_to(DOWNLOADS_DIR.resolve()))
            _emit("track_done", {
                "index": idx,
                "total": to_download,
                "artist": artist,
                "title": title,
                "path": rel_path,
                "size_mb": round(new_path.stat().st_size / 1_048_576, 1),
            })
            ok += 1

    # Safety net: renombrar archivos huérfanos con nombre de video ID
    orphans, manifest = _rename_id_files(
        download_root, dest_dir, manifest, is_playlist,
        log_fn=lambda m: _emit("log", {"msg": m}),
        flat_entries=flat_entries,
    )
    ok += orphans

    if archive_path:
        archive_path.unlink(missing_ok=True)

    skipped = len(already_have)
    if is_playlist and skipped:
        msg = f"🎉 Playlist: {ok} nuevas, {skipped} existentes omitidas — {ok + skipped}/{effective} total"
    elif is_playlist:
        msg = f"🎉 Playlist completa: {ok}/{effective} canciones"
    else:
        msg = f"🎧 Descarga completada: {ok} archivo(s)"
    _emit("log", {"msg": msg})
    return False


# ---------------------------------------------------------------------------
# Spotify — tags y descarga
# ---------------------------------------------------------------------------

def _write_spotify_tags(
    path: Path,
    track: dict,
    track_number: int | None = None,
) -> None:
    """Escribe tags ID3 con metadatos de Spotify, incluyendo portada de álbum."""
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
            track.get('release_date', '')[:4]
            if track.get('release_date') else ''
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

        # Embed album cover art (APIC) from Spotify CDN
        cover_url = track.get('cover_url')
        if cover_url:
            try:
                resp = requests.get(cover_url, timeout=10)
                if resp.ok:
                    mime = resp.headers.get(
                        'content-type', 'image/jpeg'
                    ).split(';')[0].strip()
                    tags['APIC:'] = APIC(
                        encoding=3,
                        mime=mime,
                        type=3,    # Front cover
                        desc='Cover',
                        data=resp.content,
                    )
            except Exception:
                pass  # cover art is nice-to-have

        tags.save(str(path))
    except Exception:
        pass  # tags are nice-to-have, never block the download


def _run_spotify_download(
    url: str,
    quality: str,
    limit: int | None,
    playlist_folder: bool,
    max_path_length: int = MAX_SAFE_PATH_LENGTH,
) -> bool:
    """Resuelve una URL de Spotify, luego descarga cada pista desde YouTube."""

    set_max_safe_path_length(max_path_length)
    if _stop_event.is_set():
        _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
        return True

    _emit("log", {"msg": "🟢 Resolviendo lista de Spotify…"})
    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    if runtime_warning:
        _emit("log", {"msg": runtime_warning})
    if not js_runtimes:
        _emit(
            "error",
            {"msg": "Falta runtime JS compatible; no se puede descargar desde YouTube."},
        )
        return False

    parsed = parse_spotify_url(url)
    if not parsed:
        _emit("error", {"msg": "URL de Spotify inválida."})
        return False

    kind, sid = parsed
    playlist_name: str | None = None

    try:
        if kind == 'playlist':
            playlist_name, tracks = playlist_info_and_tracks(sid)
            _emit("log", {"msg": f"🎵 Playlist: {playlist_name} — {len(tracks)} canciones"})
        elif kind == 'track':
            track = track_from_id(sid)
            tracks = [track]
            _emit("log", {"msg": f"🎵 Canción: {track.get('artist')} - {track.get('name')}"})
        elif kind == 'album':
            tracks = album_tracks_from_id(sid)
            playlist_name = tracks[0].get('album_name') if tracks else None
            _emit("log", {"msg": f"💿 Álbum: {playlist_name} — {len(tracks)} canciones"})
        else:
            _emit("error", {"msg": f"Tipo de Spotify no soportado: {kind}"})
            return False
    except Exception as exc:
        _emit("error", {"msg": f"Error al resolver Spotify: {exc}"})
        return False

    if limit:
        tracks = tracks[:limit]

    total = len(tracks)
    if not total:
        _emit("log", {"msg": "⚠ No se encontraron canciones en esta lista."})
        return False

    is_playlist = total > 1
    flat_info = {"title": playlist_name} if playlist_name else {}
    dest_dir = _determine_dest_dir(
        DOWNLOADS_DIR, is_playlist, playlist_folder, flat_info
    )

    _emit("progress_init", {"total": total})

    ok = 0
    for idx, track in enumerate(tracks, start=1):
        if _stop_event.is_set():
            _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
            return True

        artist = track.get('artist', '')
        name = track.get('name', '')
        query = f"ytsearch1:{artist} - {name}"

        _emit("track_start", {"index": idx, "total": total})
        _emit("log", {"msg": f"🔍 [{idx}/{total}] {artist} - {name}"})
        _update_state(active=True, index=idx, total=total, artist=artist, title=name)

        current: dict = {"last_file": None}

        def progress_hook(d: dict, _idx=idx, _total=total):
            if _stop_event.is_set():
                raise yt_dlp.utils.DownloadCancelled("Detenida por el usuario")
            if d["status"] == "downloading":
                info_dict = d.get("info_dict") or {}
                track_key = info_dict.get("id") or d.get("filename")
                if track_key and track_key != current["last_file"]:
                    current["last_file"] = track_key
                downloaded = d.get("downloaded_bytes", 0)
                total_b = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                speed = d.get("speed") or 0
                if total_b:
                    track_pct = downloaded / total_b * 100
                    # overall progress: completed tracks + current track fraction
                    overall = round((_idx - 1 + track_pct / 100) / _total * 100, 1)
                    speed_kb = round(speed / 1024, 1)
                    _emit("progress", {
                        "pct": overall, "speed_kb": speed_kb,
                        "index": _idx, "total": _total,
                    })
            elif d["status"] == "finished":
                _emit("log", {"msg": "  ✅ Convirtiendo a MP3…"})

        # Saltar si el archivo ya existe (resume tras interrupción)
        try:
            expected_path = _safe_track_path(dest_dir, artist, name)
        except ValueError:
            expected_path = dest_dir / f"{artist} - {name}.mp3"
        if expected_path.exists():
            _emit("log", {"msg": f"  ⏭ Ya existe: {artist} - {name}"})
            _emit("track_done", {
                "index": idx, "total": total,
                "artist": artist, "title": name,
                "path": str(expected_path.relative_to(DOWNLOADS_DIR)),
                "size_mb": round(expected_path.stat().st_size / 1_048_576, 1),
            })
            ok += 1
            continue

        opts: dict = {
            "format": "bestaudio/best",
            "outtmpl": str(DOWNLOADS_DIR / "%(id)s.%(ext)s"),
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": quality,
                },
                {"key": "FFmpegMetadata", "add_metadata": True},
            ],
            "progress_hooks": [progress_hook],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "ignoreerrors": True,
        }
        opts.update(_youtube_ydl_tuning(js_runtimes))

        if not _apply_js_runtime_opts(opts, js_runtimes=js_runtimes):
            return False

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(query, download=True) or {}
        except yt_dlp.utils.DownloadCancelled:
            _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
            return True
        except Exception as exc:
            _emit("log", {"msg": f"  ⚠ Error descargando: {artist} - {name}: {exc}"})
            continue

        # ytsearch devuelve los resultados en info['entries']
        entries = list(info.get("entries") or [])
        entry = next((e for e in entries if e), None) or (
            info if info.get("id") else None
        )

        # Fallback: búsqueda más amplia si el primer resultado no encontró nada
        if not entry and not _stop_event.is_set():
            _emit("log", {"msg": f"  🔄 Reintentando búsqueda ampliada…"})
            fallback_query = f"ytsearch3:{artist} {name}"
            try:
                with yt_dlp.YoutubeDL({**opts, "ignoreerrors": True}) as ydl:
                    fb_info = ydl.extract_info(fallback_query, download=False) or {}
                fb_entries = list(fb_info.get("entries") or [])
                entry = next((e for e in fb_entries if e), None)
                if entry:
                    # Descargar el resultado del fallback
                    fallback_dl_query = f"https://www.youtube.com/watch?v={entry['id']}"
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(fallback_dl_query, download=True) or {}
                    entries = list(info.get("entries") or [])
                    entry = next((e for e in entries if e), None) or (
                        info if info.get("id") else None
                    )
            except yt_dlp.utils.DownloadCancelled:
                _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
                return True
            except Exception:
                entry = None

        if not entry:
            _emit("log", {"msg": f"  ⚠ No encontrado en YouTube: {artist} - {name}"})
            continue

        video_id = entry.get("id", "")
        tmp_mp3 = DOWNLOADS_DIR / f"{video_id}.mp3"

        # Reintento anti-DRM: si el archivo no se creó (video protegido DRM),
        # buscar con queries alternativas que eviten YouTube Music.
        if not tmp_mp3.exists() and not _stop_event.is_set():
            drm_retries = [
                f"ytsearch1:{artist} - {name} audio",
                f"ytsearch1:{artist} {name} lyrics",
                f"ytsearch1:{artist} {name} oficial",
            ]
            for retry_q in drm_retries:
                _emit("log", {"msg": f"  🔄 DRM detectado, reintentando: {retry_q}"})
                try:
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        r_info = ydl.extract_info(retry_q, download=True) or {}
                except yt_dlp.utils.DownloadCancelled:
                    _emit("log", {"msg": "⏹ Descarga detenida por el usuario"})
                    return True
                except Exception:
                    continue
                r_entries = list(r_info.get("entries") or [])
                r_entry = next((e for e in r_entries if e), None) or (
                    r_info if r_info.get("id") else None
                )
                if r_entry:
                    video_id = r_entry.get("id", "")
                    tmp_mp3 = DOWNLOADS_DIR / f"{video_id}.mp3"
                    if tmp_mp3.exists():
                        entry = r_entry
                        break

        if not tmp_mp3.exists():
            _emit("log", {"msg": f"  ⚠ Archivo no generado (DRM o sin resultado): {artist} - {name}"})
            continue

        try:
            new_path = _safe_track_path(dest_dir, artist, name)
        except ValueError as exc:
            _emit("log", {"msg": f"  ⚠ {exc}"})
            continue
        counter = 1
        while new_path.exists() and new_path != tmp_mp3:
            try:
                new_path = _safe_track_path(dest_dir, artist, name, counter=counter)
            except ValueError as exc:
                _emit("log", {"msg": f"  ⚠ {exc}"})
                break
            counter += 1
        else:
            tmp_mp3.rename(new_path)
            _write_spotify_tags(new_path, track, idx if is_playlist else None)
            _cleanup_temp_source_files(DOWNLOADS_DIR, video_id)

            rel_path = str(new_path.relative_to(DOWNLOADS_DIR))
            _emit("track_done", {
                "index": idx,
                "total": total,
                "artist": artist,
                "title": name,
                "path": rel_path,
                "size_mb": round(new_path.stat().st_size / 1_048_576, 1),
            })
            ok += 1

    label = "Playlist" if kind == "playlist" else ("Álbum" if kind == "album" else "Canción")
    _emit("log", {"msg": f"🎉 {label} de Spotify: {ok}/{total} descargadas"})
    return False


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import socket

    hostname = socket.gethostname()
    try:
        local_ip = socket.gethostbyname(hostname)
    except Exception:
        local_ip = "127.0.0.1"

    print("=" * 55)
    print("  🎵  yt-stream-mp3  |  Interfaz Web")
    print("=" * 55)
    host = os.environ.get("YT_STREAM_MP3_HOST", "0.0.0.0")
    port = int(os.environ.get("YT_STREAM_MP3_PORT", "5000"))
    print(f"  Local  :  http://localhost:{port}")
    print(f"  Red    :  http://{local_ip}:{port}")
    print("  (abre cualquiera de estas URLs en tu navegador)")
    js_runtimes, runtime_warning = resolve_youtube_js_runtime()
    if js_runtimes:
        runtime_name, runtime_cfg = next(iter(js_runtimes.items()))
        print(f"  JS     :  {runtime_name} -> {runtime_cfg.get('path', 'auto')}")
    if runtime_warning:
        print(f"  Aviso  :  {runtime_warning}")
    print("=" * 55)

    socketio.run(app, host=host, port=port, debug=False, allow_unsafe_werkzeug=True)
