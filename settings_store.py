"""Persistencia compartida de ajustes ligeros de la app."""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_MAX_PATH_LENGTH = 240
DEFAULT_LAST_SOURCE = "youtube"
DEFAULT_LAST_QUALITY = "192"
DEFAULT_LAST_LIMIT = None
DEFAULT_LAST_PLAYLIST_FOLDER = True
DEFAULT_RECENT_LIMITS: list[int] = []
DEFAULT_RECENT_OUTPUT_DIRS: list[str] = []
SETTINGS_PATH = Path.home() / ".yt-stream-mp3-settings.json"
ALLOWED_QUALITIES = {"64", "128", "192", "256", "320"}
RECENT_LIMITS_MAX = 5
RECENT_OUTPUT_DIRS_MAX = 5


def load_settings(path: Path | None = None) -> dict:
    target = path or SETTINGS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(settings: dict, path: Path | None = None) -> None:
    target = path or SETTINGS_PATH
    try:
        target.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def get_max_path_length(settings: dict | None = None) -> int:
    data = settings or {}
    raw = data.get("max_path_length", DEFAULT_MAX_PATH_LENGTH)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_MAX_PATH_LENGTH
    return max(64, value)


def load_max_path_length(path: Path | None = None) -> int:
    return get_max_path_length(load_settings(path))


def save_max_path_length(value: int, path: Path | None = None) -> int:
    normalized = max(64, int(value))
    settings = load_settings(path)
    settings["max_path_length"] = normalized
    save_settings(settings, path)
    return normalized


def get_output_dir(settings: dict | None = None, default: Path | None = None) -> Path:
    data = settings or {}
    raw = data.get("output_dir")
    if raw:
        return Path(str(raw)).expanduser()
    return (default or Path.cwd() / "descargas").expanduser()


def load_output_dir(default: Path | None = None, path: Path | None = None) -> Path:
    return get_output_dir(load_settings(path), default=default)


def save_output_dir(value: str | Path, path: Path | None = None) -> Path:
    normalized = Path(value).expanduser()
    settings = load_settings(path)
    settings["output_dir"] = str(normalized)
    recent_dirs = get_recent_output_dirs(settings)
    recent_dirs = [str(normalized)] + [item for item in recent_dirs if item != str(normalized)]
    settings["recent_output_dirs"] = recent_dirs[:RECENT_OUTPUT_DIRS_MAX]
    save_settings(settings, path)
    return normalized


def get_last_source(settings: dict | None = None) -> str:
    data = settings or {}
    value = str(data.get("last_source") or DEFAULT_LAST_SOURCE).strip().lower()
    return value if value in {"youtube", "spotify"} else DEFAULT_LAST_SOURCE


def load_last_source(path: Path | None = None) -> str:
    return get_last_source(load_settings(path))


def save_last_source(value: str, path: Path | None = None) -> str:
    normalized = str(value).strip().lower()
    if normalized not in {"youtube", "spotify"}:
        normalized = DEFAULT_LAST_SOURCE
    settings = load_settings(path)
    settings["last_source"] = normalized
    save_settings(settings, path)
    return normalized


def get_last_quality(settings: dict | None = None) -> str:
    data = settings or {}
    value = str(data.get("last_quality") or DEFAULT_LAST_QUALITY).strip()
    return value if value in ALLOWED_QUALITIES else DEFAULT_LAST_QUALITY


def load_last_quality(path: Path | None = None) -> str:
    return get_last_quality(load_settings(path))


def save_last_quality(value: str, path: Path | None = None) -> str:
    normalized = str(value).strip()
    if normalized not in ALLOWED_QUALITIES:
        normalized = DEFAULT_LAST_QUALITY
    settings = load_settings(path)
    settings["last_quality"] = normalized
    save_settings(settings, path)
    return normalized


def get_last_limit(settings: dict | None = None) -> int | None:
    data = settings or {}
    raw = data.get("last_limit", DEFAULT_LAST_LIMIT)
    if raw in (None, "", 0, "0"):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_LAST_LIMIT
    return value if value > 0 else DEFAULT_LAST_LIMIT


def load_last_limit(path: Path | None = None) -> int | None:
    return get_last_limit(load_settings(path))


def save_last_limit(value: int | str | None, path: Path | None = None) -> int | None:
    if value in (None, "", 0, "0"):
        normalized = DEFAULT_LAST_LIMIT
    else:
        try:
            normalized = int(value)
        except (TypeError, ValueError):
            normalized = DEFAULT_LAST_LIMIT
        else:
            if normalized <= 0:
                normalized = DEFAULT_LAST_LIMIT

    settings = load_settings(path)
    if normalized is None:
        settings.pop("last_limit", None)
    else:
        settings["last_limit"] = normalized
        recent_limits = get_recent_limits(settings)
        recent_limits = [normalized] + [item for item in recent_limits if item != normalized]
        settings["recent_limits"] = recent_limits[:RECENT_LIMITS_MAX]
    save_settings(settings, path)
    return normalized


def get_last_playlist_folder(settings: dict | None = None) -> bool:
    data = settings or {}
    raw = data.get("last_playlist_folder", DEFAULT_LAST_PLAYLIST_FOLDER)
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        value = raw.strip().lower()
        if value in {"1", "true", "yes", "on"}:
            return True
        if value in {"0", "false", "no", "off"}:
            return False
    return bool(raw) if raw is not None else DEFAULT_LAST_PLAYLIST_FOLDER


def load_last_playlist_folder(path: Path | None = None) -> bool:
    return get_last_playlist_folder(load_settings(path))


def save_last_playlist_folder(value: bool | str | int, path: Path | None = None) -> bool:
    normalized = get_last_playlist_folder({"last_playlist_folder": value})
    settings = load_settings(path)
    settings["last_playlist_folder"] = normalized
    save_settings(settings, path)
    return normalized


def get_recent_limits(settings: dict | None = None) -> list[int]:
    data = settings or {}
    raw = data.get("recent_limits", DEFAULT_RECENT_LIMITS)
    if not isinstance(raw, list):
        return []

    result: list[int] = []
    for item in raw:
        try:
            value = int(item)
        except (TypeError, ValueError):
            continue
        if value > 0 and value not in result:
            result.append(value)
        if len(result) >= RECENT_LIMITS_MAX:
            break
    return result


def load_recent_limits(path: Path | None = None) -> list[int]:
    return get_recent_limits(load_settings(path))


def get_recent_output_dirs(settings: dict | None = None) -> list[str]:
    data = settings or {}
    raw = data.get("recent_output_dirs", DEFAULT_RECENT_OUTPUT_DIRS)
    if not isinstance(raw, list):
        return []

    result: list[str] = []
    for item in raw:
        text = str(item).strip()
        if not text:
            continue
        normalized = str(Path(text).expanduser())
        if normalized not in result:
            result.append(normalized)
        if len(result) >= RECENT_OUTPUT_DIRS_MAX:
            break
    return result


def load_recent_output_dirs(path: Path | None = None) -> list[str]:
    return get_recent_output_dirs(load_settings(path))
