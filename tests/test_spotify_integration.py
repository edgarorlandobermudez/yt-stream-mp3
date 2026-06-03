"""Tests para la integración Spotify en app.py — sin red, sin yt-dlp real."""
import io
import sys
import threading
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

# Asegurar que el módulo raíz del proyecto esté en el path
sys.path.insert(0, str(Path(__file__).parent.parent))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fake_mp3(path: Path) -> None:
    """Crea un archivo con header ID3v2 vacío + payload mínimo.
    
    Para leer tags de texto usamos mutagen.id3.ID3 directamente (evita
    la validación de frame MPEG de mutagen.mp3.MP3).
    """
    id3_header = b"ID3\x03\x00\x00\x00\x00\x00\x00"
    path.write_bytes(id3_header + b"\x00" * 100)


def _track(name="Test Song", artist="Test Artist", album="Test Album",
           year="2023", cover_url=None, song_id="spotify123"):
    return {
        "name": name,
        "artist": artist,
        "album_name": album,
        "year": year,
        "cover_url": cover_url,
        "song_id": song_id,
        "release_date": f"{year}-01-01",
    }


# ---------------------------------------------------------------------------
# _write_spotify_tags
# ---------------------------------------------------------------------------

class TestWriteSpotifyTags:
    """Tests de escritura de tags ID3 desde metadatos Spotify."""

    def _write(self, track, track_number=None):
        """Importa y ejecuta _write_spotify_tags en un MP3 temporal."""
        from app import _write_spotify_tags
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            _write_spotify_tags(mp3_path, track, track_number)
            return mp3_path  # returned but temp dir is gone — read tags inside

    def test_does_not_raise_on_valid_track(self):
        """La función nunca debe propagar excepciones."""
        from app import _write_spotify_tags
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            _write_spotify_tags(mp3_path, _track())  # should not raise

    def test_writes_text_tags(self):
        """TIT2/TPE1/TALB/TDRC deben quedar escritos."""
        from app import _write_spotify_tags
        from mutagen.id3 import ID3
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            t = _track(name="Paranoid Android", artist="Radiohead",
                       album="OK Computer", year="1997")
            _write_spotify_tags(mp3_path, t)
            tags = ID3(str(mp3_path))
            assert str(tags["TIT2"]) == "Paranoid Android"
            assert str(tags["TPE1"]) == "Radiohead"
            assert str(tags["TALB"]) == "OK Computer"
            assert str(tags["TDRC"]) == "1997"

    def test_writes_track_number(self):
        from app import _write_spotify_tags
        from mutagen.id3 import ID3
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            _write_spotify_tags(mp3_path, _track(), track_number=5)
            tags = ID3(str(mp3_path))
            assert str(tags["TRCK"]) == "5"

    def test_no_track_number_when_none(self):
        from app import _write_spotify_tags
        from mutagen.id3 import ID3
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            _write_spotify_tags(mp3_path, _track(), track_number=None)
            tags = ID3(str(mp3_path))
            assert "TRCK" not in tags

    @patch("app.requests")
    def test_embeds_cover_art_apic(self, mock_requests):
        """Cuando cover_url está presente y la petición es exitosa, debe haber APIC."""
        from app import _write_spotify_tags
        from mutagen.id3 import ID3

        # Imagen JPEG mínima (3 bytes mínimos para un JPEG válido en tests)
        fake_image = b"\xff\xd8\xff\xe0" + b"\x00" * 12
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.content = fake_image
        mock_resp.headers = {"content-type": "image/jpeg"}
        mock_requests.get.return_value = mock_resp

        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            t = _track(cover_url="https://i.scdn.co/img/fake_cover")
            _write_spotify_tags(mp3_path, t)
            tags = ID3(str(mp3_path))
            assert "APIC:Cover" in tags
            apic = tags["APIC:Cover"]
            assert apic.type == 3   # Front cover
            assert apic.data == fake_image

    @patch("app.requests")
    def test_cover_art_failure_does_not_block_tags(self, mock_requests):
        """Si falla la descarga de cover art, los demás tags deben escribirse igual."""
        from app import _write_spotify_tags
        from mutagen.id3 import ID3

        mock_requests.get.side_effect = Exception("Network error")

        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            t = _track(name="Still Here", cover_url="https://broken.url/img")
            _write_spotify_tags(mp3_path, t)
            tags = ID3(str(mp3_path))
            assert str(tags["TIT2"]) == "Still Here"
            assert "APIC:Cover" not in tags

    def test_year_fallback_from_release_date(self):
        """Si 'year' está vacío, debe derivarse de 'release_date'."""
        from app import _write_spotify_tags
        from mutagen.id3 import ID3

        t = _track(year="", )
        t["release_date"] = "2021-06-25"

        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test.mp3"
            _make_fake_mp3(mp3_path)
            _write_spotify_tags(mp3_path, t)
            tags = ID3(str(mp3_path))
            assert str(tags["TDRC"]) == "2021"

    def test_no_exception_on_nonexistent_file(self):
        """Si el archivo no existe, la función no debe propagar excepción."""
        from app import _write_spotify_tags
        _write_spotify_tags(Path("/tmp/nonexistent_file.mp3"), _track())


# ---------------------------------------------------------------------------
# _run_spotify_download — mock de red + yt-dlp
# ---------------------------------------------------------------------------

class TestRunSpotifyDownload:
    """Tests de _run_spotify_download con mocks completos."""

    def _setup_app_mocks(self):
        """Retorna un contexto de patches necesarios para _run_spotify_download."""
        return {
            "parse_spotify_url": "app.parse_spotify_url",
            "track_from_id": "app.track_from_id",
            "playlist_info_and_tracks": "app.playlist_info_and_tracks",
            "album_tracks_from_id": "app.album_tracks_from_id",
        }

    def test_invalid_spotify_url_emits_error(self):
        """Una URL inválida debe emitir un evento error y retornar False."""
        events = []

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop:
            mock_stop.is_set.return_value = False
            with patch("app.parse_spotify_url", return_value=None):
                from app import _run_spotify_download
                result = _run_spotify_download("not-a-spotify-url", "192", None, True)

        assert result is False
        assert any(ev == "error" for ev, _ in events)

    def test_unsupported_kind_emits_error(self):
        events = []

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop, \
             patch("app.parse_spotify_url", return_value=("artist", "ID123")):
            mock_stop.is_set.return_value = False
            from app import _run_spotify_download
            result = _run_spotify_download(
                "https://open.spotify.com/artist/ID123", "192", None, True
            )

        assert result is False
        assert any(ev == "error" for ev, _ in events)

    def test_stop_event_respected_at_start(self):
        """Si _stop_event está activo al inicio, debe retornar True inmediatamente."""
        events = []

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop:
            mock_stop.is_set.return_value = True
            from app import _run_spotify_download
            result = _run_spotify_download(
                "https://open.spotify.com/track/ID", "192", None, False
            )

        assert result is True

    def test_resolve_exception_emits_error(self):
        """Si track_from_id lanza excepción, debe emitir error."""
        events = []

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop, \
             patch("app.parse_spotify_url", return_value=("track", "ID123")), \
             patch("app.track_from_id", side_effect=Exception("Network down")):
            mock_stop.is_set.return_value = False
            from app import _run_spotify_download
            result = _run_spotify_download(
                "https://open.spotify.com/track/ID123", "192", None, False
            )

        assert result is False
        assert any(ev == "error" for ev, _ in events)

    def test_limit_applied_to_tracks(self):
        """El límite debe recortar la lista de tracks antes de descargar."""
        events = []
        tracks = [_track(name=f"Track {i}", song_id=f"id{i}") for i in range(10)]
        downloaded_queries = []

        fake_info = {"id": "vid123", "entries": None}

        def fake_ydl_extract(query, download=True):
            downloaded_queries.append(query)
            # Return a dict with no entries to trigger "not found" path
            return {}

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop, \
             patch("app.parse_spotify_url", return_value=("playlist", "PLID")), \
             patch("app.playlist_info_and_tracks", return_value=("My PL", tracks)), \
             patch("app._determine_dest_dir", return_value=Path("/tmp")), \
             patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
            mock_stop.is_set.return_value = False
            mock_ydl = MagicMock()
            mock_ydl.__enter__ = MagicMock(return_value=mock_ydl)
            mock_ydl.__exit__ = MagicMock(return_value=False)
            mock_ydl.extract_info.return_value = {}
            mock_ydl_cls.return_value = mock_ydl

            from app import _run_spotify_download
            _run_spotify_download(
                "https://open.spotify.com/playlist/PLID", "192", limit=3, playlist_folder=True
            )

        # Only 3 tracks attempted (limit=3, not 10).
        # Each track triggers: 1 primary search + 1 fallback search = 2 calls/track max.
        assert mock_ydl.extract_info.call_count <= 6   # 2 × 3 limit
        assert mock_ydl.extract_info.call_count >= 3   # at least 1 call per limited track

    def test_empty_playlist_logs_warning(self):
        events = []

        with patch("app._emit", side_effect=lambda ev, d: events.append((ev, d))), \
             patch("app._stop_event") as mock_stop, \
             patch("app.parse_spotify_url", return_value=("playlist", "PLID")), \
             patch("app.playlist_info_and_tracks", return_value=("Empty PL", [])):
            mock_stop.is_set.return_value = False
            from app import _run_spotify_download
            result = _run_spotify_download(
                "https://open.spotify.com/playlist/PLID", "192", None, True
            )

        assert result is False
        log_msgs = [d.get("msg", "") for ev, d in events if ev == "log"]
        assert any("No se encontraron" in m for m in log_msgs)


# ---------------------------------------------------------------------------
# gui.py — run_spotify_download_gui
# ---------------------------------------------------------------------------

class TestGuiSpotifyDownload:
    """Tests del flujo Spotify en gui.py."""

    def test_unavailable_spotify_calls_on_finish(self):
        """Si _SPOTIFY_AVAILABLE es False, debe llamar on_finish(0)."""
        import gui
        original = gui._SPOTIFY_AVAILABLE

        logs = []
        finish_args = []

        try:
            gui._SPOTIFY_AVAILABLE = False
            gui.run_spotify_download(
                url="https://open.spotify.com/track/ID",
                quality="192",
                limit=None,
                playlist_folder=True,
                output_dir=Path("/tmp"),
                on_log=lambda m: logs.append(m),
                on_progress=lambda *a: None,
                on_track_done=lambda *a: None,
                on_finish=lambda ok: finish_args.append(ok),
            )
        finally:
            gui._SPOTIFY_AVAILABLE = original

        assert finish_args == [0]
        assert any("spotify_resolver" in m.lower() or "requests" in m.lower()
                   for m in logs)

    def test_stop_event_prevents_download(self):
        """Si stop_event está activo al inicio, on_finish(0) es llamado."""
        import gui

        finish_args = []
        stop = threading.Event()
        stop.set()

        gui.run_spotify_download(
            url="https://open.spotify.com/track/ID",
            quality="192",
            limit=None,
            playlist_folder=True,
            output_dir=Path("/tmp"),
            on_log=lambda m: None,
            on_progress=lambda *a: None,
            on_track_done=lambda *a: None,
            on_finish=lambda ok: finish_args.append(ok),
            stop_event=stop,
        )

        assert finish_args == [0]

    def test_invalid_url_calls_on_finish_zero(self):
        """URL inválida debe llamar on_finish(0)."""
        import gui

        finish_args = []
        logs = []

        if not gui._SPOTIFY_AVAILABLE:
            pytest.skip("spotify_resolver no disponible")

        with patch.object(gui, "parse_spotify_url", return_value=None):
            gui.run_spotify_download(
                url="not-a-url",
                quality="192",
                limit=None,
                playlist_folder=False,
                output_dir=Path("/tmp"),
                on_log=lambda m: logs.append(m),
                on_progress=lambda *a: None,
                on_track_done=lambda *a: None,
                on_finish=lambda ok: finish_args.append(ok),
            )

        assert finish_args == [0]
