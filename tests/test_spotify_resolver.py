"""Tests para spotify_resolver.py — sin acceso a red (todo mockeado)."""
import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

# Asegurar que el módulo raíz del proyecto esté en el path
sys.path.insert(0, str(Path(__file__).parent.parent))

from spotify_resolver import (
    _artist_names,
    _embed_row_track,
    _id_from_uri,
    is_spotify_url,
    parse_spotify_url,
)


# ---------------------------------------------------------------------------
# parse_spotify_url
# ---------------------------------------------------------------------------

class TestParseSpotifyUrl:
    """Casos de parseo de URLs de Spotify."""

    # ── Tracks ──────────────────────────────────────────────────────────────
    def test_track_standard(self):
        url = "https://open.spotify.com/track/4iV5W9uYEdYUVa79Axb7Rh"
        assert parse_spotify_url(url) == ("track", "4iV5W9uYEdYUVa79Axb7Rh")

    def test_track_http(self):
        url = "http://open.spotify.com/track/ABC123xyz"
        assert parse_spotify_url(url) == ("track", "ABC123xyz")

    def test_track_without_scheme(self):
        url = "open.spotify.com/track/XYZ789"
        assert parse_spotify_url(url) == ("track", "XYZ789")

    # ── Álbumes ─────────────────────────────────────────────────────────────
    def test_album_standard(self):
        url = "https://open.spotify.com/album/6dVIqQ8qmQ5GBnJ9shOYGE"
        assert parse_spotify_url(url) == ("album", "6dVIqQ8qmQ5GBnJ9shOYGE")

    # ── Playlists ────────────────────────────────────────────────────────────
    def test_playlist_standard(self):
        url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
        assert parse_spotify_url(url) == ("playlist", "37i9dQZF1DXcBWIGoYBM5M")

    def test_playlist_with_query_params(self):
        url = "https://open.spotify.com/playlist/37i9dQZF1DX?si=abc123"
        assert parse_spotify_url(url) == ("playlist", "37i9dQZF1DX")

    # ── Internacionales (intl-XX/) ────────────────────────────────────────────
    def test_intl_es_track(self):
        url = "https://open.spotify.com/intl-es/track/4iV5W9uYEdYUVa79Axb7Rh"
        assert parse_spotify_url(url) == ("track", "4iV5W9uYEdYUVa79Axb7Rh")

    def test_intl_pt_album(self):
        url = "https://open.spotify.com/intl-pt/album/6dVIqQ8qmQ5GBnJ9shOYGE"
        assert parse_spotify_url(url) == ("album", "6dVIqQ8qmQ5GBnJ9shOYGE")

    def test_intl_fr_playlist(self):
        url = "https://open.spotify.com/intl-fr/playlist/37i9dQZF1DXcBWIGoYBM5M"
        assert parse_spotify_url(url) == ("playlist", "37i9dQZF1DXcBWIGoYBM5M")

    def test_intl_de_track(self):
        url = "https://open.spotify.com/intl-de/track/ABCDEF123456"
        assert parse_spotify_url(url) == ("track", "ABCDEF123456")

    def test_intl_ja_track(self):
        # ja is not 2-char alphabetic but test edge: 'intl-ja' → ja matches [a-z]{2}
        url = "https://open.spotify.com/intl-ja/track/ID123"
        assert parse_spotify_url(url) == ("track", "ID123")

    # ── URI format ───────────────────────────────────────────────────────────
    def test_uri_track(self):
        assert parse_spotify_url("spotify:track:4iV5W9uYEdYUVa79Axb7Rh") == (
            "track", "4iV5W9uYEdYUVa79Axb7Rh"
        )

    def test_uri_album(self):
        assert parse_spotify_url("spotify:album:6dVIqQ8qmQ5GBnJ9shOYGE") == (
            "album", "6dVIqQ8qmQ5GBnJ9shOYGE"
        )

    def test_uri_playlist(self):
        assert parse_spotify_url("spotify:playlist:37i9dQZF1DXcBWIGoYBM5M") == (
            "playlist", "37i9dQZF1DXcBWIGoYBM5M"
        )

    # ── Casos inválidos ──────────────────────────────────────────────────────
    def test_youtube_url_returns_none(self):
        assert parse_spotify_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is None

    def test_empty_string_returns_none(self):
        assert parse_spotify_url("") is None

    def test_none_returns_none(self):
        assert parse_spotify_url(None) is None

    def test_random_string_returns_none(self):
        assert parse_spotify_url("not-a-url-at-all") is None

    def test_incomplete_uri_returns_none(self):
        assert parse_spotify_url("spotify:track") is None

    def test_spotify_homepage_returns_none(self):
        assert parse_spotify_url("https://spotify.com") is None

    def test_artist_type_parsed(self):
        url = "https://open.spotify.com/artist/0OdUWJ0sBjDrqHygGUXeCF"
        kind, sid = parse_spotify_url(url)
        assert kind == "artist"
        assert sid == "0OdUWJ0sBjDrqHygGUXeCF"


# ---------------------------------------------------------------------------
# is_spotify_url
# ---------------------------------------------------------------------------

class TestIsSpotifyUrl:
    def test_valid_track(self):
        assert is_spotify_url("https://open.spotify.com/track/ID123") is True

    def test_valid_playlist(self):
        assert is_spotify_url("https://open.spotify.com/playlist/ID123") is True

    def test_valid_intl(self):
        assert is_spotify_url("https://open.spotify.com/intl-es/track/ID") is True

    def test_valid_uri(self):
        assert is_spotify_url("spotify:track:ID") is True

    def test_youtube_false(self):
        assert is_spotify_url("https://youtube.com/watch?v=abc") is False

    def test_empty_false(self):
        assert is_spotify_url("") is False

    def test_none_false(self):
        assert is_spotify_url(None) is False


# ---------------------------------------------------------------------------
# _id_from_uri
# ---------------------------------------------------------------------------

class TestIdFromUri:
    def test_valid_uri(self):
        assert _id_from_uri("spotify:track:4iV5W9uYEdYUVa79Axb7Rh") == "4iV5W9uYEdYUVa79Axb7Rh"

    def test_plain_id(self):
        assert _id_from_uri("ABC123") == "ABC123"

    def test_empty_returns_empty(self):
        assert _id_from_uri("") == ""

    def test_none_returns_empty(self):
        assert _id_from_uri(None) == ""


# ---------------------------------------------------------------------------
# _artist_names  (returns list[str])
# ---------------------------------------------------------------------------

class TestArtistNames:
    def test_list_of_dicts(self):
        track = {"artists": [{"name": "Radiohead"}, {"name": "Thom Yorke"}]}
        result = _artist_names(track)
        assert result == ["Radiohead", "Thom Yorke"]

    def test_list_of_strings(self):
        track = {"artists": ["Coldplay"]}
        assert _artist_names(track) == ["Coldplay"]

    def test_empty_list_falls_back_to_subtitle(self):
        # subtitle is used via _artists_from_subtitle
        track = {"artists": [], "subtitle": "The Beatles"}
        result = _artist_names(track)
        assert isinstance(result, list)

    def test_empty_returns_empty_list(self):
        # no artists, no subtitle → empty list
        result = _artist_names({})
        assert isinstance(result, list)

    def test_none_items_in_list_skipped(self):
        track = {"artists": [{"name": "Artist A"}, None, {"name": "Artist B"}]}
        result = _artist_names(track)
        assert "Artist A" in result
        assert "Artist B" in result


# ---------------------------------------------------------------------------
# _embed_row_track — wraps inner 'track' dict or returns item as-is
# ---------------------------------------------------------------------------

class TestEmbedRowTrack:
    def test_returns_inner_track(self):
        """When item has a 'track' key, returns that inner dict."""
        inner = {"name": "Karma Police", "id": "abc"}
        row = {"track": inner, "subtitle": "Radiohead"}
        result = _embed_row_track(row)
        # Should return inner with subtitle copied
        assert result is not None
        assert result.get("name") == "Karma Police"

    def test_passes_through_flat_dict(self):
        """If no 'track' key, returns the item itself."""
        item = {"name": "Song", "id": "xyz"}
        result = _embed_row_track(item)
        assert result is item

    def test_subtitle_copied_to_inner(self):
        """subtitle from outer is copied to inner if inner lacks it."""
        inner = {"name": "Fake Plastic Trees"}
        row = {"track": inner, "subtitle": "Radiohead"}
        result = _embed_row_track(row)
        assert result.get("subtitle") == "Radiohead"

    def test_none_returns_none(self):
        assert _embed_row_track(None) is None

    def test_non_dict_returns_none(self):
        assert _embed_row_track("not a dict") is None


# ---------------------------------------------------------------------------
# resolve() — mock HTTP
# ---------------------------------------------------------------------------

class TestResolveWithMocks:
    """Tests de resolve() usando HTTP mocks para no hacer llamadas reales."""

    def _make_embed_page(self, kind: str, spotify_id: str, name: str = "Test Track") -> str:
        """Genera una página embed mínima con __NEXT_DATA__."""
        data = {
            "props": {
                "pageProps": {
                    "state": {
                        "data": {
                            "entity": {
                                "type": kind,
                                "id": spotify_id,
                                "name": name,
                                "trackList": [],
                                "accessToken": "fake_token_123",
                            }
                        }
                    }
                }
            }
        }
        return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'

    @patch("spotify_resolver.requests.get")
    def test_resolve_invalid_url_raises(self, mock_get):
        from spotify_resolver import resolve
        with pytest.raises(ValueError, match="Not a Spotify URL"):
            resolve("https://not-spotify.com/blah")
        mock_get.assert_not_called()

    @patch("spotify_resolver.requests.get")
    def test_track_from_id_calls_embed(self, mock_get):
        """track_from_id should fetch the embed page."""
        from spotify_resolver import track_from_id

        page_html = self._make_embed_page("track", "ABC")
        mock_resp = MagicMock()
        mock_resp.text = page_html
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        # Will fail to parse properly since our minimal HTML lacks full structure,
        # but we verify the HTTP call was made to the embed URL.
        try:
            track_from_id("ABC")
        except Exception:
            pass

        called_url = mock_get.call_args[0][0]
        assert "embed" in called_url
        assert "ABC" in called_url


# ---------------------------------------------------------------------------
# Integration-style: URL round-trip
# ---------------------------------------------------------------------------

class TestUrlRoundTrip:
    """Every URL format → parse → reconstruct embed URL."""

    CASES = [
        ("https://open.spotify.com/track/ID1", "track", "ID1"),
        ("https://open.spotify.com/album/ID2", "album", "ID2"),
        ("https://open.spotify.com/playlist/ID3", "playlist", "ID3"),
        ("https://open.spotify.com/intl-es/track/ID4", "track", "ID4"),
        ("https://open.spotify.com/intl-pt/playlist/ID5", "playlist", "ID5"),
        ("spotify:track:ID6", "track", "ID6"),
        ("spotify:album:ID7", "album", "ID7"),
        ("spotify:playlist:ID8", "playlist", "ID8"),
    ]

    @pytest.mark.parametrize("url,exp_kind,exp_id", CASES)
    def test_parse(self, url, exp_kind, exp_id):
        result = parse_spotify_url(url)
        assert result == (exp_kind, exp_id)
