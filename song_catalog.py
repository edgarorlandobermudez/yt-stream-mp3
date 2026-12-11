"""Parse uploaded song lists and compare them with a local audio library."""

from __future__ import annotations

import ast
import csv
import io
import re
import unicodedata
from pathlib import Path

from audio_library import SUPPORTED_AUDIO, read_artist_title

MAX_LIST_BYTES = 4 * 1024 * 1024
MAX_TRACKS = 500


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.casefold().replace("&", " and ")
    value = re.sub(
        r"\b(?:official\s+(?:music\s+)?video|official\s+audio|lyrics?\s+video|lyrics?|audio|hd|hq|4k)\b",
        " ", value,
    )
    value = re.sub(r"\[[^]]*\]|\([^)]*\)", " ", value)
    return " ".join(re.findall(r"[a-z0-9]+", value))


def _parse_python_list(source: str) -> list[str] | None:
    """Read a literal TRACKS assignment without executing an uploaded script."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(target, ast.Name) and target.id == "TRACKS" for target in targets):
            continue
        value = node.value
        try:
            literal = ast.literal_eval(value)
        except (ValueError, TypeError):
            # The supplied example ends with a literal string's .splitlines().
            if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                    and value.func.attr == "splitlines" and not value.args):
                try:
                    literal = ast.literal_eval(value.func.value).splitlines()
                except (ValueError, TypeError):
                    return None
            else:
                return None
        if isinstance(literal, str):
            return literal.splitlines()
        if isinstance(literal, (list, tuple)) and all(isinstance(item, str) for item in literal):
            return list(literal)
        return None
    return None


def parse_song_list(filename: str, payload: bytes) -> tuple[list[dict], list[str]]:
    """Accept plain text, CSV, or a Python script containing literal TRACKS."""
    if len(payload) > MAX_LIST_BYTES:
        raise ValueError("El archivo supera el límite de 4 MB")
    source = payload.decode("utf-8-sig", errors="replace")
    suffix = Path(filename).suffix.casefold()
    raw_rows: list[str]
    if suffix == ".py":
        raw_rows = _parse_python_list(source) or []
        if not raw_rows:
            raise ValueError("No encontré una lista literal TRACKS en el script Python")
    elif suffix == ".csv":
        rows = list(csv.reader(io.StringIO(source)))
        raw_rows = []
        for row in rows:
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                raw_rows.append(f"{row[0].strip()} - {row[1].strip()}")
            elif row and row[0].strip():
                raw_rows.append(row[0].strip())
    else:
        raw_rows = source.splitlines()

    tracks: list[dict] = []
    warnings: list[str] = []
    seen: set[tuple[str, str]] = set()
    for line_no, raw in enumerate(raw_rows, 1):
        line = re.sub(r"^\s*(?:[-*•]\s*|\d{1,4}[.)]\s*)", "", str(raw)).strip().strip("\"'")
        if not line or line.casefold() in {"artist - title", "artista - canción", "artista - cancion"}:
            continue
        parts = re.split(r"\s+[-–—]\s+", line, maxsplit=1)
        if len(parts) != 2 or not all(part.strip() for part in parts):
            warnings.append(f"Fila {line_no}: no pude separar artista y canción: {line[:120]}")
            continue
        artist, title = (part.strip() for part in parts)
        key = (_normalize(artist), _normalize(title))
        if not all(key):
            warnings.append(f"Fila {line_no}: artista o título vacío")
            continue
        if key in seen:
            continue
        seen.add(key)
        tracks.append({"artist": artist, "title": title})
        if len(tracks) > MAX_TRACKS:
            raise ValueError(f"La lista supera el máximo de {MAX_TRACKS} canciones")
    if not tracks:
        raise ValueError("No encontré canciones en formato Artista - Canción")
    return tracks, warnings


def compare_library(tracks: list[dict], roots: list[Path]) -> list[dict]:
    """Match requested artist/title pairs against tags and conventional filenames."""
    index: dict[tuple[str, str], str] = {}
    seen_files: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.casefold() not in SUPPORTED_AUDIO:
                continue
            resolved = str(path.resolve())
            if resolved in seen_files:
                continue
            seen_files.add(resolved)
            artist, title = read_artist_title(path)
            key = (_normalize(artist), _normalize(title))
            if all(key):
                index.setdefault(key, str(path))

    result = []
    for number, track in enumerate(tracks, 1):
        key = (_normalize(track["artist"]), _normalize(track["title"]))
        local_path = index.get(key)
        result.append({
            "id": number,
            "artist": track["artist"],
            "title": track["title"],
            "status": "encontrada" if local_path else "faltante",
            "local_path": local_path,
        })
    return result
