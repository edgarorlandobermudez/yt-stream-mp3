"""Tests para la descarga incremental de playlists (manifiesto)."""
import json
from pathlib import Path

import pytest

from yt_mp3 import (
    MANIFEST_FILE,
    _VIDEO_ID_RE,
    _load_manifest,
    _save_manifest,
    _prune_manifest,
    _rename_id_files,
    _write_temp_archive,
    _incremental_setup,
    _determine_dest_dir,
    _safe_filename,
    _safe_track_path,
    set_max_safe_path_length,
)


@pytest.fixture()
def dest(tmp_path):
    d = tmp_path / "descargas"
    d.mkdir()
    return d


# ── _load_manifest / _save_manifest ─────────────────────────────────

def test_load_manifest_empty_dir(dest):
    assert _load_manifest(dest) == {}


def test_save_and_load_roundtrip(dest):
    data = {"abc123": "Artist - Song.mp3", "def456": "Artist - Song 2.mp3"}
    _save_manifest(dest, data)

    assert (dest / MANIFEST_FILE).exists()
    assert _load_manifest(dest) == data


def test_load_manifest_ignores_corrupt_json(dest):
    (dest / MANIFEST_FILE).write_text("not json{{{", encoding="utf-8")
    assert _load_manifest(dest) == {}


# ── _prune_manifest ─────────────────────────────────────────────────

def test_prune_keeps_existing_files(dest):
    (dest / "a.mp3").write_bytes(b"mp3")
    manifest = {"id1": "a.mp3", "id2": "deleted.mp3"}
    pruned = _prune_manifest(dest, manifest)
    assert pruned == {"id1": "a.mp3"}


def test_prune_all_missing(dest):
    manifest = {"id1": "gone.mp3"}
    assert _prune_manifest(dest, manifest) == {}


# ── _write_temp_archive ─────────────────────────────────────────────

def test_temp_archive_content(dest):
    ids = {"abc123": "a.mp3", "def456": "b.mp3"}
    path = _write_temp_archive(ids)
    try:
        lines = path.read_text().strip().splitlines()
        assert set(lines) == {"Youtube abc123", "Youtube def456"}
    finally:
        path.unlink(missing_ok=True)


# ── _incremental_setup ──────────────────────────────────────────────

def test_incremental_skips_existing(dest):
    (dest / "song1.mp3").write_bytes(b"mp3")
    _save_manifest(dest, {"vid1": "song1.mp3", "vid2": "gone.mp3"})

    flat_entries = [{"id": "vid1"}, {"id": "vid2"}, {"id": "vid3"}]
    logs = []
    manifest, already, archive = _incremental_setup(dest, flat_entries, log_fn=logs.append)

    try:
        assert "vid1" in already
        assert "vid2" not in already  # file deleted → re-download
        assert "vid3" not in already
        assert len(already) == 1
        assert archive is not None
        assert any("1" in m for m in logs)
    finally:
        if archive:
            archive.unlink(missing_ok=True)


def test_incremental_nothing_to_skip(dest):
    flat_entries = [{"id": "vid1"}, {"id": "vid2"}]
    manifest, already, archive = _incremental_setup(dest, flat_entries)
    assert already == set()
    assert archive is None


def test_incremental_finds_files_in_parent_dir(dest):
    """Cuando dest_dir es subcarpeta pero los archivos están en output_dir (base)."""
    sub = dest / "MyPlaylist"
    sub.mkdir()
    # Archivo y manifiesto en dest (output_dir), no en sub (dest_dir)
    (dest / "song1.mp3").write_bytes(b"mp3")
    _save_manifest(dest, {"vid1": "song1.mp3"})

    flat_entries = [{"id": "vid1"}, {"id": "vid2"}]
    manifest, already, archive = _incremental_setup(sub, flat_entries, output_dir=dest)

    try:
        assert "vid1" in already
        assert "vid2" not in already
        assert len(already) == 1
    finally:
        if archive:
            archive.unlink(missing_ok=True)


def test_incremental_finds_id_named_files_on_disk(dest):
    """Detecta archivos <video_id>.mp3 huérfanos sin manifiesto."""
    (dest / "AXvW4nIke2I.mp3").write_bytes(b"mp3")  # 11-char video ID file

    flat_entries = [{"id": "AXvW4nIke2I"}, {"id": "newvid00001"}]
    manifest, already, archive = _incremental_setup(dest, flat_entries)

    try:
        assert "AXvW4nIke2I" in already
        assert "newvid00001" not in already
    finally:
        if archive:
            archive.unlink(missing_ok=True)


# ── _determine_dest_dir ─────────────────────────────────────────────

def test_determine_dest_dir_playlist(dest):
    info = {"title": "My Playlist"}
    result = _determine_dest_dir(dest, is_playlist=True, playlist_folder=True, flat_info=info)
    assert result == dest / "My Playlist"
    assert result.is_dir()


def test_determine_dest_dir_single(dest):
    result = _determine_dest_dir(dest, is_playlist=False, playlist_folder=True, flat_info={})
    assert result == dest


def test_determine_dest_dir_no_folder(dest):
    info = {"title": "My Playlist"}
    result = _determine_dest_dir(dest, is_playlist=True, playlist_folder=False, flat_info=info)
    assert result == dest


def test_determine_dest_dir_truncates_long_playlist_folder(dest):
    info = {"title": "M" * 300}
    result = _determine_dest_dir(dest, is_playlist=True, playlist_folder=True, flat_info=info)

    assert result.parent == dest
    assert len(result.name) <= 120
    assert result.exists()


def test_safe_filename_truncates_long_names():
    long_name = "Artist - " + ("Cancion muy larga " * 30) + ".mp3"
    safe = _safe_filename(long_name)

    assert safe.endswith(".mp3")
    assert len(safe) <= 180
    assert "~" in safe


def test_safe_track_path_preserves_artist_and_title(dest):
    artist = "Yeison Jimenez, Jhon Alex Castaño, Pipe Bueno, Jessi Uribe, Ciro Quiñonez, Luis Alfonso"
    title = "El Aventurero En El Cielo feat Jhon Alex Castaño Pipe Bueno Jessi Uribe Ciro Quiñonez Luis Alfonso Francy Jhonny Rivera Alzate Paola Jara Arelys Henao El Charrito Negro Alexis Escobar Alan Ramirez"

    path = _safe_track_path(dest, artist, title)

    assert path.parent == dest
    assert path.suffix == ".mp3"
    assert len(str(path)) <= 240
    left, right = path.stem.split(" - ", 1)
    assert left.startswith("Yeison Jimenez")
    assert right.startswith("El Aventurero En El Cielo")


def test_set_max_safe_path_length_updates_budget(dest):
    original = _safe_track_path(dest, "Artist Largo", "Cancion larga").name
    set_max_safe_path_length(90)
    try:
        short = _safe_track_path(dest, "Artist Largo", "Cancion larga").name
        assert len(short) <= len(original)
        assert short == original or len(short) < len(original)
    finally:
        set_max_safe_path_length(240)


# ── _rename_id_files ────────────────────────────────────────────────

def _make_fake_id3_mp3(path: Path, title: str, artist: str):
    """Crea un MP3 mínimo con tags ID3 simulados."""
    from mutagen.id3 import ID3, TIT2, TPE1

    path.parent.mkdir(parents=True, exist_ok=True)
    # Minimal valid MP3 frame (silence)
    path.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 417)
    tags = ID3()
    tags["TIT2"] = TIT2(encoding=3, text=title)
    tags["TPE1"] = TPE1(encoding=3, text=artist)
    tags.save(str(path))


def test_rename_id_files_renames_matching(dest):
    _make_fake_id3_mp3(dest / "AXvW4nIke2I.mp3", "Artist - Song Title", "SomeUploader")
    renamed, manifest = _rename_id_files(dest, dest)
    assert renamed == 1
    assert "AXvW4nIke2I" in manifest
    assert not (dest / "AXvW4nIke2I.mp3").exists()
    assert (dest / "Artist - Song Title.mp3").exists()


def test_rename_id_files_ignores_non_id_names(dest):
    (dest / "Queen - We Will Rock You.mp3").write_bytes(b"mp3data")
    renamed, manifest = _rename_id_files(dest, dest)
    assert renamed == 0
    assert (dest / "Queen - We Will Rock You.mp3").exists()


def test_rename_id_files_skips_no_tags(dest):
    (dest / "AXvW4nIke2I.mp3").write_bytes(b"not a real mp3")
    renamed, manifest = _rename_id_files(dest, dest)
    assert renamed == 0


def test_video_id_regex():
    assert _VIDEO_ID_RE.match("AXvW4nIke2I")
    assert _VIDEO_ID_RE.match("dQw4w9WgXcQ")
    assert _VIDEO_ID_RE.match("zjx0D1Ivy-Q")
    assert _VIDEO_ID_RE.match("bKJSJngH__c")
    assert not _VIDEO_ID_RE.match("Queen - Song")
    assert not _VIDEO_ID_RE.match("short")
    assert not _VIDEO_ID_RE.match("toolongstringhere")
