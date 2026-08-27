from pathlib import Path

import app as app_module
import pytest
import settings_store


@pytest.fixture()
def client_and_downloads(tmp_path, monkeypatch):
    downloads = tmp_path / "descargas"
    downloads.mkdir()
    settings_path = tmp_path / "settings.json"

    monkeypatch.setattr(app_module, "DOWNLOADS_DIR", downloads)
    monkeypatch.setattr(settings_store, "SETTINGS_PATH", settings_path)
    app_module.app.config["TESTING"] = True

    with app_module.app.test_client() as client:
        yield client, downloads


def _create_mp3(path: Path, data: bytes = b"mp3-data"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_list_files_is_recursive(client_and_downloads):
    client, downloads = client_and_downloads
    _create_mp3(downloads / "root.mp3")
    _create_mp3(downloads / "playlist" / "nested.mp3")

    response = client.get("/files")

    assert response.status_code == 200
    payload = response.get_json()
    assert isinstance(payload, list)
    assert {item["path"] for item in payload} == {
        "root.mp3",
        "playlist/nested.mp3",
    }


def test_clear_files_deletes_only_mp3(client_and_downloads):
    client, downloads = client_and_downloads
    _create_mp3(downloads / "one.mp3")
    _create_mp3(downloads / "folder" / "two.mp3")
    (downloads / "keep.txt").write_text("do not delete", encoding="utf-8")

    response = client.post("/files/clear")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["removed"] == 2
    assert payload["errors"] == 0

    assert not (downloads / "one.mp3").exists()
    assert not (downloads / "folder" / "two.mp3").exists()
    assert (downloads / "keep.txt").exists()


def test_clear_files_reports_empty(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/files/clear")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {"removed": 0, "errors": 0}


def test_delete_file_removes_target_mp3(client_and_downloads):
    client, downloads = client_and_downloads
    _create_mp3(downloads / "keep.mp3")
    _create_mp3(downloads / "playlist" / "delete-me.mp3")

    response = client.post(
        "/files/delete",
        json={"path": "playlist/delete-me.mp3"},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {"deleted": "playlist/delete-me.mp3"}
    assert not (downloads / "playlist" / "delete-me.mp3").exists()
    assert (downloads / "keep.mp3").exists()


def test_delete_file_rejects_invalid_path(client_and_downloads):
    client, downloads = client_and_downloads
    _create_mp3(downloads / "safe.mp3")

    response = client.post(
        "/files/delete",
        json={"path": "../safe.mp3"},
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["error"] == "path inválido"
    assert (downloads / "safe.mp3").exists()


def test_settings_get_returns_default(client_and_downloads):
    client, _ = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["max_path_length"] == 240


def test_settings_post_persists_shared_value(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/settings", json={"max_path_length": 96})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {"max_path_length": 96}

    response = client.get("/settings")
    assert response.get_json()["max_path_length"] == 96


def test_settings_get_returns_current_output_dir(client_and_downloads):
    client, downloads = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["output_dir"] == str(downloads)
    assert payload["recent_output_dirs"][0] == str(downloads)
    assert payload["last_playlist_folder"] is True


def test_settings_post_persists_output_dir(client_and_downloads):
    client, downloads = client_and_downloads
    new_output_dir = downloads.parent / "shared-output"

    response = client.post("/settings", json={"output_dir": str(new_output_dir)})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["output_dir"] == str(new_output_dir)
    assert app_module.DOWNLOADS_DIR == new_output_dir
    assert payload["recent_output_dirs"][0] == str(new_output_dir)

    response = client.get("/settings")
    assert response.get_json()["output_dir"] == str(new_output_dir)


def test_settings_get_returns_default_source(client_and_downloads):
    client, _ = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_source"] == "youtube"


def test_settings_post_persists_last_source(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/settings", json={"last_source": "spotify"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_source"] == "spotify"

    response = client.get("/settings")
    assert response.get_json()["last_source"] == "spotify"


def test_settings_get_returns_default_quality(client_and_downloads):
    client, _ = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_quality"] == "192"


def test_settings_post_persists_last_quality(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/settings", json={"last_quality": "320"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_quality"] == "320"

    response = client.get("/settings")
    assert response.get_json()["last_quality"] == "320"


def test_settings_get_returns_default_limit(client_and_downloads):
    client, _ = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_limit"] is None
    assert payload["recent_limits"] == []


def test_settings_post_persists_last_limit(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/settings", json={"last_limit": 25})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_limit"] == 25

    response = client.get("/settings")
    assert response.get_json()["last_limit"] == 25


def test_settings_tracks_recent_limits(client_and_downloads):
    client, _ = client_and_downloads

    client.post("/settings", json={"last_limit": 10})
    client.post("/settings", json={"last_limit": 25})
    client.post("/settings", json={"last_limit": 10})

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_limit"] == 10
    assert payload["recent_limits"] == [10, 25]


def test_settings_tracks_recent_output_dirs(client_and_downloads):
    client, downloads = client_and_downloads
    first = downloads.parent / "shared-output-a"
    second = downloads.parent / "shared-output-b"

    client.post("/settings", json={"output_dir": str(first)})
    client.post("/settings", json={"output_dir": str(second)})
    client.post("/settings", json={"output_dir": str(first)})

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["output_dir"] == str(first)
    assert payload["recent_output_dirs"][0] == str(first)
    assert payload["recent_output_dirs"][1] == str(second)


def test_settings_get_returns_default_playlist_folder(client_and_downloads):
    client, _ = client_and_downloads

    response = client.get("/settings")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_playlist_folder"] is True


def test_settings_post_persists_playlist_folder(client_and_downloads):
    client, _ = client_and_downloads

    response = client.post("/settings", json={"last_playlist_folder": False})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["last_playlist_folder"] is False

    response = client.get("/settings")
    assert response.get_json()["last_playlist_folder"] is False


def test_run_download_applies_youtube_tuning(client_and_downloads, monkeypatch):
    _, downloads = client_and_downloads
    captured = {}

    monkeypatch.setattr(
        app_module,
        "resolve_youtube_js_runtime",
        lambda: ({"deno": {"path": "/usr/bin/deno"}}, None),
    )
    monkeypatch.setattr(app_module._stop_event, "is_set", lambda: False)
    monkeypatch.setattr(app_module, "_emit", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_module, "_write_id3_tags", lambda *args, **kwargs: None)

    class DummyYDL:
        def __init__(self, opts):
            captured.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=True):
            (downloads / "abc123.mp3").write_bytes(
                b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64
            )
            return {
                "id": "abc123",
                "title": "Test Song",
                "uploader": "Test Artist",
                "fulltitle": "Test Artist - Test Song",
            }

    monkeypatch.setattr(app_module.yt_dlp, "YoutubeDL", DummyYDL)

    result = app_module._run_download(
        "https://www.youtube.com/watch?v=abc123",
        "192",
        None,
        False,
        False,
    )

    assert result is False
    assert captured["js_runtimes"] == {"deno": {"path": "/usr/bin/deno"}}
    assert captured["socket_timeout"] == 30
    assert captured["retries"] == 3
    assert captured["fragment_retries"] == 3
    assert captured["extractor_args"]["youtube"]["player_client"] == ["ios", "android"]


def test_runtime_diagnostics_reports_detected_runtime(client_and_downloads, monkeypatch):
    client, _ = client_and_downloads

    monkeypatch.setattr(
        app_module,
        "resolve_youtube_js_runtime",
        lambda: ({"deno": {"path": "/home/user/.deno/bin/deno"}}, None),
    )
    monkeypatch.setattr(app_module, "_probe_runtime_version", lambda path: "deno 2.9.6")

    response = client.get("/diagnostics/runtime")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["available"] is True
    assert payload["runtime_name"] == "deno"
    assert payload["runtime_path"] == "/home/user/.deno/bin/deno"
    assert payload["runtime_version"] == "deno 2.9.6"
    assert payload["warning"] is None
    assert "yt_dlp_version" in payload


def test_verbose_diagnostics_endpoint_passes_url(client_and_downloads, monkeypatch):
    client, _ = client_and_downloads
    captured = {}

    def fake_run(url, *, download, output_dir=None):
        captured["url"] = url
        captured["download"] = download
        captured["output_dir"] = output_dir
        return {"ok": True, "logs": [{"level": "debug", "msg": "line"}], "url": url}

    monkeypatch.setattr(app_module, "_run_yt_dlp_diagnostic", fake_run)

    response = client.post("/diagnostics/verbose", json={"url": "https://example.com/video"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True
    assert captured == {
        "url": "https://example.com/video",
        "download": False,
        "output_dir": None,
    }


def test_smoke_diagnostics_uses_local_sample_video(client_and_downloads, monkeypatch, tmp_path):
    client, _ = client_and_downloads
    sample = tmp_path / "sample.mp4"
    sample.write_bytes(b"video")
    captured = {}

    def fake_ensure_sample_video():
        return sample

    def fake_run(url, *, download, output_dir=None):
        captured["url"] = url
        captured["download"] = download
        captured["output_dir"] = output_dir
        return {
            "ok": True,
            "logs": [],
            "downloaded_files": ["sample.mp3"],
            "url": url,
        }

    monkeypatch.setattr(app_module, "_ensure_sample_video", fake_ensure_sample_video)
    monkeypatch.setattr(app_module, "_run_yt_dlp_diagnostic", fake_run)

    response = client.post("/diagnostics/smoke")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True
    assert captured["download"] is True
    assert captured["output_dir"].name.startswith("smoke-output-")
    assert captured["url"].startswith("file://")
    assert payload["sample_video"] == str(sample)
