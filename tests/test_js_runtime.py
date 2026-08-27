"""Tests para la detección de runtime JS usado por yt-dlp."""

from subprocess import CompletedProcess

import yt_mp3


def setup_function(_function):
    yt_mp3.resolve_youtube_js_runtime.cache_clear()


def test_resolve_prefers_deno(monkeypatch):
    def fake_which(name):
        return "/usr/bin/deno" if name == "deno" else None

    monkeypatch.setattr(yt_mp3.shutil, "which", fake_which)
    monkeypatch.setattr(yt_mp3, "_runtime_version", lambda path: "deno 2.5.0")

    runtimes, warning = yt_mp3.resolve_youtube_js_runtime()

    assert runtimes == {"deno": {"path": "/usr/bin/deno"}}
    assert warning is None


def test_resolve_finds_deno_in_home_install(monkeypatch):
    home_deno = "/home/user/.deno/bin/deno"

    monkeypatch.setattr(yt_mp3.shutil, "which", lambda name: None)
    monkeypatch.setattr(
        yt_mp3.Path,
        "home",
        classmethod(lambda cls: __import__("pathlib").Path("/home/user")),
    )
    monkeypatch.setattr(yt_mp3.Path, "exists", lambda self: str(self) == home_deno)
    monkeypatch.setattr(yt_mp3, "_runtime_version", lambda path: "deno 2.9.6")

    runtimes, warning = yt_mp3.resolve_youtube_js_runtime()

    assert runtimes == {"deno": {"path": home_deno}}
    assert warning is None


def test_resolve_uses_node_and_warns_when_old(monkeypatch):
    def fake_which(name):
        return "/bin/node" if name == "node" else None

    monkeypatch.setattr(yt_mp3, "_runtime_candidates", lambda name: [fake_which(name)] if fake_which(name) else [])
    monkeypatch.setattr(yt_mp3, "_runtime_version", lambda path: "v18.19.1")

    runtimes, warning = yt_mp3.resolve_youtube_js_runtime()

    assert runtimes == {"node": {"path": "/bin/node"}}
    assert warning is not None
    assert "Node.js 20+" in warning


def test_resolve_reports_missing_runtime(monkeypatch):
    monkeypatch.setattr(yt_mp3, "_runtime_candidates", lambda name: [])

    runtimes, warning = yt_mp3.resolve_youtube_js_runtime()

    assert runtimes == {}
    assert warning is not None
    assert "No se encontró" in warning


def test_extract_flat_passes_js_runtimes(monkeypatch):
    captured = {}

    class DummyYDL:
        def __init__(self, opts):
            captured.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            return {"entries": [{"id": "abc123"}]}

    monkeypatch.setattr(yt_mp3.yt_dlp, "YoutubeDL", DummyYDL)

    info, entries = yt_mp3._extract_flat(
        "https://www.youtube.com/watch?v=abc123",
        js_runtimes={"node": {"path": "/bin/node"}},
    )

    assert info["entries"][0]["id"] == "abc123"
    assert entries[0]["id"] == "abc123"
    assert captured["js_runtimes"] == {"node": {"path": "/bin/node"}}


def test_youtube_ydl_tuning_includes_resilience_options():
    opts = yt_mp3._youtube_ydl_tuning(
        js_runtimes={"deno": {"path": "/usr/bin/deno"}},
    )

    assert opts["js_runtimes"] == {"deno": {"path": "/usr/bin/deno"}}
    assert opts["socket_timeout"] == 30
    assert opts["retries"] == 3
    assert opts["fragment_retries"] == 3
    assert opts["extractor_args"]["youtube"]["player_client"] == ["ios", "android"]
