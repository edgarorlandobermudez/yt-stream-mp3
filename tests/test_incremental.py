"""Tests para la descarga incremental de playlists (manifiesto)."""
import json
from pathlib import Path

import pytest

from yt_mp3 import (
    MANIFEST_FILE,
    _load_manifest,
    _save_manifest,
    _prune_manifest,
    _write_temp_archive,
    _incremental_setup,
    _determine_dest_dir,
    _safe_filename,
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
        assert set(lines) == {"youtube abc123", "youtube def456"}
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
