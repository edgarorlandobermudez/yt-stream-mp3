"""Helpers for reviewing and normalizing a local audio collection."""

import hashlib
import re
import unicodedata
from pathlib import Path

from mutagen import File as MutagenFile
from mutagen.asf import ASFUnicodeAttribute
from mutagen.id3 import ID3, ID3NoHeaderError, TIT2, TPE1

SUPPORTED_AUDIO = {".mp3", ".m4a", ".wma", ".flac", ".ogg", ".opus", ".wav", ".aiff"}
DEFAULT_MUSIC_DIR = Path("/home/ebermudez/MUSICA")
_YOUTUBE_ID_SUFFIX = re.compile(r"[\s_-]([A-Za-z0-9_-]{11})$")


def strip_youtube_id(value: str) -> str:
    """Remove a trailing YouTube video ID without treating ordinary words as IDs."""
    value = unicodedata.normalize("NFC", str(value or "")).strip()
    match = _YOUTUBE_ID_SUFFIX.search(value)
    if not match:
        return value
    token = match.group(1)
    if not (any(char.isdigit() for char in token)
            and any(char.islower() for char in token)
            and any(char.isupper() for char in token)):
        return value
    return value[:match.start()].rstrip(" -_").strip()


def _first_tag(value):
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    value = getattr(value, "value", value)
    return str(value).strip() if value else ""


def _tag_value(tags, names):
    if not tags:
        return ""
    normalized = {str(key).casefold(): key for key in tags.keys()}
    for name in names:
        key = normalized.get(name.casefold())
        if key is not None:
            value = _first_tag(tags.get(key))
            if value:
                return value
    return ""


def guess_artist_title(path: Path):
    """Use common `artist - title` naming; retain the whole stem if ambiguous."""
    stem = path.stem.strip()
    parts = re.split(r"\s+-\s+", stem, maxsplit=1)
    if len(parts) == 2 and all(part.strip() for part in parts):
        return parts[0].strip(), parts[1].strip()
    return "", stem


def read_artist_title(path: Path):
    artist = title = ""
    try:
        audio = MutagenFile(path, easy=True)
        if audio and audio.tags:
            artist = _tag_value(audio.tags, (
                "artist", "author", "albumartist", "WM/AlbumArtist", "performer", "TPE1",
            ))
            title = _tag_value(audio.tags, ("title", "TIT2"))
    except Exception:
        pass
    if path.suffix.lower() == ".mp3":
        try:
            raw_tags = ID3(str(path))
            artist = artist or _first_tag(
                raw_tags.get("TPE1") or raw_tags.get("TPE2") or raw_tags.get("TOPE")
            )
            title = title or _first_tag(raw_tags.get("TIT2"))
            if not artist or not title:
                for frame in raw_tags.getall("TXXX"):
                    description = str(getattr(frame, "desc", "")).casefold()
                    value = _first_tag(getattr(frame, "text", []))
                    if not value:
                        continue
                    if not artist and description in {"artist", "performer", "album artist"}:
                        artist = value
                    elif not title and description in {"title", "song", "track title"}:
                        title = value
        except Exception:
            pass
    guessed_artist, guessed_title = guess_artist_title(path)
    return artist or guessed_artist, title or guessed_title


def clean_component(value: str) -> str:
    value = unicodedata.normalize("NFC", str(value or ""))
    value = strip_youtube_id(value)
    value = "".join(
        char if unicodedata.category(char)[0] in {"L", "N", "M"}
        or char.isspace() or char == "-" else " "
        for char in value
    )
    return re.sub(r"\s+", " ", value).strip(" .-")


def normalized_destination(path: Path, artist: str, title: str) -> Path:
    """Build a readable name that stays within common path length limits."""
    extension = path.suffix
    stem = f"{artist} - {title}"
    full = path.with_name(stem + extension)
    max_name_bytes = min(255, 240 - len(str(path.parent).encode("utf-8")) - 1)
    if len(full.name.encode("utf-8")) <= max_name_bytes:
        return full
    digest = hashlib.sha1(stem.encode("utf-8")).hexdigest()[:8]
    suffix = f"-{digest}{extension}"
    budget = max(1, max_name_bytes - len(suffix.encode("utf-8")))
    clipped = stem.encode("utf-8")[:budget].decode("utf-8", "ignore").rstrip(" ._-")
    return path.with_name(clipped + suffix)


def file_fingerprint(path: Path):
    """Use size as a quick check, then a digest to confirm identical content."""
    digest = hashlib.sha256()
    with path.open("rb") as audio:
        for chunk in iter(lambda: audio.read(1024 * 1024), b""):
            digest.update(chunk)
    return path.stat().st_size, digest.hexdigest()


def apply_normalization_batch(plans):
    """Normalize a reviewed batch, deduplicating exact copies and naming variants."""
    grouped = {}
    sources = set()
    for source, destination, artist, title in plans:
        source_key = str(source)
        if source_key in sources:
            raise ValueError(f"Archivo repetido en la selección: {source.name}")
        sources.add(source_key)
        grouped.setdefault(str(destination).casefold(), []).append(
            (source, destination, artist, title)
        )

    updated, renamed, removed, errors = [], 0, 0, []
    base_keys = set(grouped)
    reserved = set()
    for group_key, group in grouped.items():
        base = group[0][1]
        artist, title = group[0][2], group[0][3]
        if len(group) == 1 and (not base.exists() or base == group[0][0]):
            source = group[0][0]
            try:
                write_artist_title(source, artist, title)
                if source != base:
                    source.rename(base)
                    renamed += 1
                reserved.add(group_key)
                updated.append({"old": str(source), "new": str(base)})
            except Exception as exc:
                errors.append({"file": str(source), "error": str(exc)})
            continue
        members = []
        for source, _, _, _ in group:
            members.append(source)
        if base.exists() and all(base != source for source in members):
            members.insert(0, base)

        fingerprints = {}
        try:
            for member in members:
                fingerprint = file_fingerprint(member)
                fingerprints.setdefault(fingerprint, []).append(member)
        except OSError as exc:
            errors.append({"file": str(base), "error": str(exc)})
            continue

        content_groups = list(fingerprints.values())
        content_groups.sort(key=lambda cluster: (base not in cluster, str(cluster[0]).casefold()))
        for index, cluster in enumerate(content_groups):
            survivor = base if base in cluster else cluster[0]
            if index == 0:
                destination = base
            else:
                suffix_index = 2
                while True:
                    candidate = base.with_name(f"{base.stem} - {suffix_index}{base.suffix}")
                    candidate_key = str(candidate).casefold()
                    if (not candidate.exists() and candidate_key not in reserved
                            and candidate_key not in base_keys):
                        destination = candidate
                        break
                    suffix_index += 1
            destination_key = str(destination).casefold()
            if destination_key in reserved:
                suffix_index = 2
                while True:
                    candidate = base.with_name(f"{base.stem} - {suffix_index}{base.suffix}")
                    candidate_key = str(candidate).casefold()
                    if (not candidate.exists() and candidate_key not in reserved
                            and candidate_key not in base_keys):
                        destination, destination_key = candidate, candidate_key
                        break
                    suffix_index += 1
            reserved.add(destination_key)
            try:
                write_artist_title(survivor, artist, title)
                if survivor != destination:
                    survivor.rename(destination)
                    renamed += 1
                removed_sources = [member for member in cluster if member != survivor]
                for duplicate in removed_sources:
                    duplicate.unlink()
                    removed += 1
                updated.append({"old": str(survivor), "new": str(destination)})
            except Exception as exc:
                errors.append({"file": str(survivor), "error": str(exc)})
    return {"updated": updated, "renamed": renamed, "duplicates_removed": removed, "errors": errors}


def normalize_youtube_ids(root: Path):
    """Clean YouTube IDs and unwanted punctuation from audio names and title tags."""
    root = root.resolve()
    updated, renamed, removed, errors = [], 0, 0, []
    for path in sorted(root.rglob("*"), key=lambda item: str(item).casefold()):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_AUDIO:
            continue
        clean_stem = clean_component(path.stem)
        artist, title = read_artist_title(path)
        clean_artist, clean_title = clean_component(artist), clean_component(title)
        changed_title = clean_title != title
        changed_artist = clean_artist != artist
        if clean_stem == path.stem and not (changed_title or changed_artist):
            continue

        stem = (f"{clean_artist} - {clean_title}"
                if clean_artist and clean_title else clean_stem)
        destination = normalized_destination(path, clean_artist, clean_title) \
            if clean_artist and clean_title else path.with_name(stem + path.suffix)
        try:
            # Update only values that exist so an unknown artist stays unknown.
            if changed_title or changed_artist:
                if path.suffix.lower() == ".mp3":
                    try:
                        tags = ID3(str(path))
                    except ID3NoHeaderError:
                        tags = ID3()
                    if changed_artist and clean_artist:
                        tags.delall("TPE1")
                        tags.add(TPE1(encoding=3, text=[clean_artist]))
                    if changed_title and clean_title:
                        tags.delall("TIT2")
                        tags.add(TIT2(encoding=3, text=[clean_title]))
                    tags.save(str(path))
                else:
                    audio = MutagenFile(path, easy=True)
                    if audio is not None:
                        if audio.tags is None:
                            audio.add_tags()
                        if changed_artist and clean_artist:
                            audio.tags["artist"] = [clean_artist]
                        if changed_title and clean_title:
                            audio.tags["title"] = [clean_title]
                        audio.save()

            if destination != path and destination.exists():
                if file_fingerprint(path) == file_fingerprint(destination):
                    path.unlink()
                    removed += 1
                    updated.append({"old": str(path), "new": str(destination)})
                    continue
                index = 2
                while True:
                    candidate = destination.with_name(
                        f"{destination.stem} - {index}{destination.suffix}"
                    )
                    if not candidate.exists():
                        destination = candidate
                        break
                    index += 1
            if destination != path:
                path.rename(destination)
                renamed += 1
            updated.append({"old": str(path), "new": str(destination)})
        except Exception as exc:
            errors.append({"file": str(path), "error": str(exc)})
    return {"updated": updated, "renamed": renamed,
            "duplicates_removed": removed, "errors": errors}


def write_artist_title(path: Path, artist: str, title: str):
    if path.suffix.lower() == ".mp3":
        try:
            tags = ID3(str(path))
        except ID3NoHeaderError:
            tags = ID3()
        tags.delall("TPE1")
        tags.delall("TIT2")
        tags.add(TPE1(encoding=3, text=[artist]))
        tags.add(TIT2(encoding=3, text=[title]))
        tags.save(str(path))
        return
    if path.suffix.lower() == ".wma":
        audio = MutagenFile(path, easy=False)
        if audio is None:
            raise ValueError("formato WMA no reconocido")
        if audio.tags is None:
            audio.add_tags()
        audio.tags["Author"] = [ASFUnicodeAttribute(artist)]
        audio.tags["Title"] = [ASFUnicodeAttribute(title)]
        audio.tags["WM/AlbumArtist"] = [ASFUnicodeAttribute(artist)]
        audio.save()
        return
    audio = MutagenFile(path, easy=True)
    if audio is None:
        raise ValueError("formato de audio no reconocido")
    if audio.tags is None:
        audio.add_tags()
    audio.tags["artist"] = [artist]
    audio.tags["title"] = [title]
    audio.save()
