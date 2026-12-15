import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class SyncCopyProgressTests(unittest.TestCase):
    def test_compare_reports_present_missing_and_folder_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Album").mkdir()
            (root / "Album" / "present.mp3").write_bytes(b"p")
            (root / "Album" / "missing.mp3").write_bytes(b"m")
            (root / "Blocked").mkdir()
            (root / "Blocked" / "blocked.mp3").write_bytes(b"b")

            def exists(url):
                return url.endswith("/Blocked")

            def is_dir(url):
                return not url.endswith("/Blocked")

            with patch.object(app, "_music_root", return_value=root), \
                 patch.object(app, "_kio_exists", side_effect=exists), \
                 patch.object(app, "_kio_is_directory", side_effect=is_dir), \
                 patch.object(app, "_kio_list_names", return_value=["present.mp3"]):
                response = app.app.test_client().post("/sync/compare", json={
                    "folders": ["Album", "Blocked"],
                    "device": app._KIO_AFC_DEVICE,
                    "subfolder": "Music",
                })

            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            self.assertEqual(data["total"], 3)
            self.assertEqual([item["path"] for item in data["present_tracks"]], ["Album/present.mp3"])
            self.assertEqual([item["path"] for item in data["missing"]], ["Album/missing.mp3"])
            self.assertEqual([item["path"] for item in data["conflicts"]], ["Blocked/blocked.mp3"])

    def test_kio_exists_checks_parent_listing_case_insensitively(self):
        with patch.object(app, "_kio_list_names", return_value=["BEATS", "Other"]):
            self.assertTrue(app._kio_exists("afc://iphone/Music/beats"))
            self.assertFalse(app._kio_exists("afc://iphone/Music/Unknown"))

    def test_directory_conflict_is_skipped_and_next_folder_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "BEATS").mkdir()
            (root / "BEATS" / "song-a.mp3").write_bytes(b"a")
            (root / "ROCK").mkdir()
            (root / "ROCK" / "song-b.mp3").write_bytes(b"b")
            (root / "ROCK" / "song-c.mp3").write_bytes(b"c")
            (root / "ROCK" / "cover.jpg").write_bytes(b"not audio")
            job = {"status": "running", "done": 0, "total": 0,
                   "copied": 0, "skipped": 0, "current": "", "error": ""}

            def exists(url):
                return url.endswith("/BEATS") or url.endswith("/song-a.mp3")

            def is_dir(url):
                return url.endswith("/Music") or url.endswith("/ROCK")

            def run(command, url, **_kwargs):
                return subprocess.CompletedProcess([command, url], 0, "", "")

            with patch.object(app, "_music_root", return_value=root), \
                 patch.dict(app._sync_jobs, {"test-job": job}), \
                 patch.object(app, "_kio_url", side_effect=lambda _device, rel="": "afc://iphone/" + rel), \
                 patch.object(app, "_kio_exists", side_effect=exists), \
                 patch.object(app, "_kio_is_directory", side_effect=is_dir), \
                 patch.object(app, "_kio_ensure_directory"), \
                 patch.object(app, "_kio_list_names", side_effect=lambda url, **_kwargs: ["song-b.mp3"] if url.endswith("/ROCK/") else []), \
                 patch.object(app, "_kio_run", side_effect=run), \
                 patch.object(app.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as copy:
                app._sync_job_worker("test-job", ["BEATS", "ROCK"], app._KIO_AFC_DEVICE, "Music")

            self.assertEqual(job["status"], "completed")
            self.assertEqual(job["total"], 3)
            self.assertEqual(job["done"], 3)
            self.assertEqual(job["skipped"], 2)
            self.assertEqual(job["copied"], 1)
            copy.assert_called_once()
            self.assertIn("/ROCK/song-c.mp3", copy.call_args.args[0][-2])
            self.assertEqual(copy.call_args.args[0][-1], "afc://iphone/Music/ROCK")
            self.assertEqual(app._sync_audio_size(root / "ROCK"), (2, 2))

    def test_local_copy_preserves_audio_tree_skips_non_audio_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source"
            album = source / "Album" / "Disc 1"
            album.mkdir(parents=True)
            track = album / "track.mp3"
            track.write_bytes(b"original")
            (album / "cover.jpg").write_bytes(b"image")
            destination = base / "device"
            destination.mkdir()

            def run_job(job_id):
                job = {"status": "running", "done": 0, "total": 0,
                       "copied": 0, "skipped": 0, "current": "", "error": ""}
                with patch.dict(app._sync_jobs, {job_id: job}), \
                     patch.object(app, "_music_root", return_value=source):
                    app._sync_job_worker(job_id, ["Album"], str(destination), "Music")
                return job

            copied = run_job("local-copy")
            target_track = destination / "Music" / "Album" / "Disc 1" / "track.mp3"
            self.assertEqual(copied["status"], "completed")
            self.assertEqual(copied["copied"], 1)
            self.assertEqual(target_track.read_bytes(), b"original")
            self.assertFalse((target_track.parent / "cover.jpg").exists())

            track.write_bytes(b"updated source")
            repeated = run_job("local-repeat")
            self.assertEqual(repeated["status"], "completed")
            self.assertEqual(repeated["skipped"], 1)
            self.assertEqual(target_track.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
