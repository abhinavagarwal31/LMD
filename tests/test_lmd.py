"""End-to-end tests against a local web server with generated media.

Run from the project folder:
    venv/bin/python -m unittest discover tests        (macOS, Linux)
    venv\\Scripts\\python -m unittest discover tests   (Windows)
"""
import functools
import http.server
import json
import os
import io
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)

from PySide6.QtWidgets import QApplication

import launch
from lmd import updates
from lmd.downloader import MediaDownloader, clean_error, is_block, parse_urls, site_name
from lmd.progress import Progress, Step, time_left
from lmd.tools import find_tool
from lmd.ui import COOL_DOWNS, AppUI


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".mpd": "application/dash+xml", ".rss": "application/rss+xml"}

    def log_message(self, *args):
        pass

    blocking = True
    refused = 0  # requests turned away

    def do_GET(self):
        if self.path.startswith("/limited"):
            if Handler.blocking:
                Handler.refused += 1
                return self.send_error(429)
            self.path = "/clip.mp4"
        if self.path != "/slow.mp4":
            return super().do_GET()
        # Trickles ~20 s of data so that a cancel always lands mid-download.
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(200 * 16384))
        self.end_headers()
        try:
            for _ in range(200):
                self.wfile.write(b"\0" * 16384)
                time.sleep(0.1)
        except OSError:
            pass


def ffmpeg(*args, cwd=None):
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-y", *args], check=True, cwd=cwd)


def probe(path):
    out = subprocess.check_output([find_tool("ffprobe"), "-v", "error", "-show_streams",
                                   "-show_format", "-of", "json", path])
    return json.loads(out)


def setUpModule():
    global site, base, server, app
    site = tempfile.TemporaryDirectory()
    root = site.name
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:rate=10", "-f", "lavfi", "-i", "sine",
           "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "clip.mp4", cwd=root)
    ffmpeg("-i", "clip.mp4", "-map", "0", "-c", "copy", "-seg_duration", "1", "-f", "dash",
           "-adaptation_sets", "id=0,streams=v id=1,streams=a", "split.mpd", cwd=root)
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=160x120:rate=5", "-t", "2", "-pix_fmt", "yuv420p", "silent.mp4", cwd=root)
    ffmpeg("-f", "lavfi", "-i", "color=red:size=64x64", "-frames:v", "1", "cover.png", cwd=root)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=root))
    server.daemon_threads = True
    base = f"http://127.0.0.1:{server.server_port}"
    for name, (title, video) in {"one": ("Same title", "clip.mp4"), "two": ("Same title", "clip.mp4?2")}.items():
        with open(os.path.join(root, name + ".html"), "w") as f:
            f.write(f'<html><head><title>{title}</title><meta property="og:image" content="{base}/cover.png">'
                    f'</head><body><video src="{base}/{video}"></video></body></html>')
    items = "".join(f"<item><title>{t}</title><link>{base}/{u}</link></item>"
                    for t, u in (("A", "one.html"), ("B", "gone.html"), ("C", "two.html")))
    with open(os.path.join(root, "list.rss"), "w") as f:
        f.write(f'<?xml version="1.0"?><rss version="2.0"><channel><title>My list</title>{items}</channel></rss>')
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app = QApplication.instance() or QApplication([])


def tearDownModule():
    server.shutdown()
    server.server_close()
    site.cleanup()


class DownloadCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = os.path.join(tmp.name, "100% mine")  # '%' is special to yt-dlp
        self.settings = os.path.join(tmp.name, "settings.ini")

    def files(self):
        return sorted(os.listdir(self.out)) if os.path.isdir(self.out) else []


class DownloaderTests(DownloadCase):
    def run_batch(self, *pages, mode="audio", quality="mp3"):
        events = []
        MediaDownloader().download([f"{base}/{p}" for p in pages], self.out, mode, quality, events.append)
        return events

    def test_split_streams_are_one_job_with_steady_progress(self):
        events = self.run_batch("split.mpd", mode="video", quality="best")
        self.assertEqual({e["id"] for e in events}, {0})
        self.assertEqual(events[-1]["status"], "finished")
        progress = [e["percentage"] for e in events if "percentage" in e]
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(progress[-1], 100)
        self.assertEqual(len(self.files()), 1)
        kinds = {s["codec_type"] for s in probe(os.path.join(self.out, self.files()[0]))["streams"]}
        self.assertEqual(kinds, {"video", "audio"})

    def test_mp3_is_converted_tagged_and_has_cover(self):
        events = self.run_batch("one.html")
        statuses = [e["status"] for e in events]
        self.assertEqual(statuses[-1], "finished")
        self.assertIn("processing", statuses)
        self.assertLess(statuses.index("downloading"), statuses.index("processing"))
        self.assertEqual(len(self.files()), 1)
        info = probe(os.path.join(self.out, self.files()[0]))
        self.assertEqual({s["codec_name"] for s in info["streams"]}, {"mp3", "mjpeg"})
        self.assertIn("Same title", info["format"]["tags"]["title"])

    def test_same_title_does_not_collide(self):
        self.run_batch("one.html", "two.html")
        self.assertEqual(len(self.files()), 2)

    def test_second_download_is_reported_as_existing(self):
        self.run_batch("one.html")
        self.assertEqual(self.run_batch("one.html")[-1]["existing"], 1)
        self.assertEqual(len(self.files()), 1)

    def test_original_and_mp3_can_coexist(self):
        self.run_batch("one.html", quality="original")
        self.run_batch("one.html")
        self.assertEqual({os.path.splitext(f)[1] for f in self.files()}, {".m4a", ".mp3"})

    def test_every_video_quality_works(self):
        for quality in ("best", "compatible", "1080", "720", "480"):
            with self.subTest(quality):
                self.assertEqual(self.run_batch("split.mpd", mode="video", quality=quality)[-1]["status"], "finished")

    def test_failure_has_reason_and_batch_continues(self):
        events = self.run_batch("missing.mp4", "one.html")
        last = {e["id"]: e for e in events}
        self.assertEqual(last[0]["status"], "error")
        self.assertIn("404", last[0]["error"])
        self.assertEqual(last[1]["status"], "finished")

    def test_dead_playlist_item_does_not_stop_the_rest(self):
        events = self.run_batch("list.rss")
        self.assertEqual(events[-1]["status"], "error")
        self.assertIn("Saved 2, failed 1", events[-1]["error"])
        self.assertEqual(len(self.files()), 2)

    def test_video_without_sound_is_explained(self):
        items = "".join(f"<item><title>{n}</title><link>{base}/{n}.mp4</link></item>" for n in ("silent", "clip"))
        with open(os.path.join(site.name, "mixed.rss"), "w") as f:
            f.write(f'<?xml version="1.0"?><rss version="2.0"><channel><title>L</title>{items}</channel></rss>')
        events = self.run_batch("silent.mp4", "mixed.rss")
        errors = {e["id"]: e["error"] for e in events if e["status"] == "error"}
        self.assertEqual(errors[0], "This video has no sound, so it was saved as a video instead.")
        self.assertTrue(errors[1].startswith("Saved 1, failed 1."), errors[1])
        self.assertEqual({os.path.splitext(name)[1] for name in self.files()}, {".mp3", ".mp4"})

    def test_block_spares_the_site_but_not_other_links(self):
        Handler.blocking, Handler.refused = True, 0
        items = "".join(f"<item><title>{n}</title><link>{base}/limited{n}.mp4</link></item>" for n in range(3))
        with open(os.path.join(site.name, "blocked.rss"), "w") as f:
            f.write(f'<?xml version="1.0"?><rss version="2.0"><channel><title>L</title>{items}</channel></rss>')
        events = []
        urls = [f"{base}/blocked.rss", f"{base}/limited.mp4", base.replace("127.0.0.1", "localhost") + "/split.mpd"]
        MediaDownloader().download(urls, self.out, "audio", "mp3", events.append)
        final = {e["id"]: e["status"] for e in events}
        self.assertEqual(final, {0: "blocked", 1: "blocked", 2: "finished"})
        self.assertEqual(Handler.refused, 1)

    def test_cancel_stops_current_and_pending(self):
        events, downloader = [], MediaDownloader()

        def callback(event):
            events.append(event)
            if event["status"] == "downloading":
                downloader.cancel()
        started = time.monotonic()
        downloader.download([f"{base}/slow.mp4", f"{base}/one.html"], self.out, "video", "best", callback)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual({e["id"]: e["status"] for e in events}, {0: "cancelled", 1: "cancelled"})


class ProgressTests(unittest.TestCase):
    def test_estimate_follows_the_real_speed(self):
        now = [0.0]
        step = Step(size=100e6, measured=True)
        progress = Progress("Test", clock=lambda: now[0], check=Step(seconds=4), download=step,
                            install=Step(seconds=10))
        progress.begin("check")
        self.assertAlmostEqual(progress.estimate()[1], 4 + 20 + 10)  # at the typical 5 MB/s
        now[0] = 4
        progress.begin("download")
        fractions = []
        for second in range(1, 51):  # 100 MB at 2 MB/s
            now[0] += 1
            progress.received("download", second * 2e6, 2e6, 1)
            fraction, left = progress.estimate()
            fractions.append(fraction)
        self.assertEqual(fractions, sorted(fractions))
        self.assertAlmostEqual(left, 10)
        progress.begin("install")
        now[0] += 60  # much slower than expected
        fraction, left = progress.estimate()
        self.assertLess(fraction, 1)
        self.assertGreater(left, 0)

    def test_says_when_a_step_is_late(self):
        now = [0.0]
        progress = Progress("Test", clock=lambda: now[0], install=Step(seconds=20))
        progress.begin("install")
        now[0] = 25
        self.assertFalse(progress.late())
        now[0] = 60
        self.assertTrue(progress.late())

    def test_slow_program_is_stopped(self):
        # Its child keeps running and holds the output open, which must not matter.
        child = "import time; time.sleep(8)"
        script = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', '{child}']); time.sleep(30)"
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            launch.run_quietly(sys.executable, "-c", script, limit=2)
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual(launch.run_quietly(sys.executable, "-c", "print('hi')", limit=20)[1].strip(), "hi")

    @unittest.skipUnless(sys.platform == "linux" and subprocess.run(
        ["sudo", "-n", "true"], capture_output=True).returncode == 0, "needs Linux and sudo without a password")
    def test_slow_program_is_stopped_as_root(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            launch.run_quietly("sudo", "sleep", "30", limit=2)
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual(launch.run_quietly("sudo", "echo", "hi", limit=20), (True, "hi\n"))

    def test_time_left_is_readable(self):
        self.assertEqual([time_left(s) for s in (3, 22, 58, 100)],
                         ["a few seconds left", "about 20 seconds left", "about 1 minute left", "about 2 minutes left"])


class StartupTests(unittest.TestCase):
    def test_app_starts_and_keeps_running(self):
        process = subprocess.Popen([sys.executable, "-m", "lmd"], cwd=PROJECT, stderr=subprocess.PIPE)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass  # still running, as it should be
        else:
            self.fail(process.stderr.read().decode(errors="replace"))
        finally:
            process.kill()
            process.communicate()


    def test_starting_twice_shows_the_open_window(self):
        def start():
            return subprocess.Popen([sys.executable, "-m", "lmd"], cwd=PROJECT, stderr=subprocess.PIPE)
        first = start()
        self.addCleanup(first.communicate)
        self.addCleanup(first.kill)
        time.sleep(4)
        second = start()
        self.addCleanup(second.communicate)
        self.addCleanup(second.kill)
        self.assertEqual(second.wait(timeout=20), 0)
        self.assertIsNone(first.poll())
        first.kill()  # like a crash, which must not keep LMD from starting again
        first.wait()
        third = start()
        self.addCleanup(third.communicate)
        self.addCleanup(third.kill)
        with self.assertRaises(subprocess.TimeoutExpired):
            third.wait(timeout=5)


class UpdateTests(unittest.TestCase):
    GOOD = {"launch.py": "new = 1", "requirements.txt": "same", "lmd/__init__.py": "", "lmd/__main__.py": "",
            "LMD.command": "#!/bin/bash"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "it's LMD"
        (self.root / "lmd").mkdir(parents=True)
        for name, text in (("launch.py", "old = 1"), ("requirements.txt", "same"), ("settings.ini", "mine"),
                           ("lmd/dropped.py", "")):
            (self.root / name).write_text(text)

    def install(self, files):
        path = os.path.join(site.name, "update.tar.gz")
        with tarfile.open(path, "w:gz") as archive:
            for name, text in files.items():
                member = tarfile.TarInfo(f"LMD-main/{name}")
                member.size, member.mode = len(text), 0o755 if name.endswith(".command") else 0o644
                archive.addfile(member, io.BytesIO(text.encode()))
        with mock.patch.object(updates, "ARCHIVE_URL", f"{base}/update.tar.gz"):
            updates.install(self.root)

    def contents(self):
        return {str(p.relative_to(self.root).as_posix()): p.read_text() for p in self.root.rglob("*") if p.is_file()}

    def test_update_replaces_the_program_but_keeps_settings(self):
        untouched = (self.root / "requirements.txt").stat().st_mtime_ns
        self.install(self.GOOD)
        self.assertEqual(self.contents(), {**self.GOOD, "settings.ini": "mine"})
        self.assertEqual((self.root / "requirements.txt").stat().st_mtime_ns, untouched)
        if os.name != "nt":
            self.assertTrue(os.access(self.root / "LMD.command", os.X_OK))

    def test_failed_update_changes_nothing(self):
        before = self.contents()
        for files in ({**self.GOOD, "launch.py": "not python ("}, {"launch.py": ""}, {**self.GOOD, "../evil.py": ""}):
            with self.assertRaises((SyntaxError, ValueError)):
                self.install(files)
            self.assertEqual(self.contents(), before)
        real, calls = os.replace, []

        def fail_late(source, target):  # as if the disk filled up halfway
            calls.append(source)
            if len(calls) == 4:
                raise OSError("No space left")
            real(source, target)

        with mock.patch.object(updates.os, "replace", fail_late), self.assertRaises(OSError):
            self.install(self.GOOD)
        self.assertEqual(self.contents(), before)

    def test_only_newer_versions_are_offered(self):
        for latest, offered in (("1.10", "1.10"), ("1.9", None), ("1.8.5", None)):
            with open(os.path.join(site.name, "version.py"), "w") as f:
                f.write(f'"""LMD."""\n__version__ = "{latest}"\n')
            with mock.patch.multiple(updates, VERSION_URL=f"{base}/version.py", __version__="1.9"):
                self.assertEqual(updates.new_version(), offered)


class ParsingTests(unittest.TestCase):
    def test_parse_urls(self):
        urls, invalid = parse_urls(" https://a.com/x \n\nyoutu.be/abc\nhttps://a.com/x\nhello world\n")
        self.assertEqual(urls, ["https://a.com/x", "https://youtu.be/abc"])
        self.assertEqual(invalid, ["hello world"])

    def test_blocks_are_recognized(self):
        self.assertTrue(is_block("[youtube] abc: Sign in to confirm you’re not a bot. This helps protect our community."))
        self.assertTrue(is_block("Unable to download webpage: HTTP Error 429: Too Many Requests"))
        self.assertFalse(is_block("[youtube] abc: Sign in to confirm your age"))
        self.assertFalse(is_block("HTTP Error 404: Not Found"))
        self.assertEqual([site_name(u) for u in ("https://youtu.be/a", "https://music.youtube.com/watch?v=a",
                                                 "https://www.notyoutube.com/a")],
                         ["YouTube", "YouTube", "notyoutube.com"])

    def test_clean_error(self):
        raw = "\x1b[0;31mERROR:\x1b[0m [youtube] abc: Video unavailable (caused by <HTTPError 404>)"
        self.assertEqual(clean_error(raw), "abc: Video unavailable")


class UiTests(DownloadCase):
    def make_window(self):
        window = AppUI(self.settings)
        window.folder_input.setText(self.out)
        window.show()
        self.addCleanup(window.deleteLater)
        return window

    def wait(self, window):
        deadline = time.monotonic() + 30
        while window.is_running():
            self.assertLess(time.monotonic(), deadline, "batch did not finish")
            app.processEvents()
            time.sleep(0.01)

    def test_one_row_per_link_and_failed_links_stay_for_retry(self):
        window = self.make_window()
        window.url_input.setPlainText(f"{base}/split.mpd\n{base}/missing.mp4")
        window.start_download()
        self.assertFalse(window.btn_download.isEnabled())
        self.wait(window)
        self.assertEqual(len(window.rows), 2)
        self.assertEqual(window.rows[0].detail.text(), "Done")
        self.assertIn("404", window.rows[1].detail.text())
        self.assertEqual(window.url_input.toPlainText(), f"{base}/missing.mp4")
        self.assertTrue(window.btn_download.isEnabled())
        self.assertEqual(window.core._state, "error")
        self.assertEqual(window.batch_progress(), 100)

    def test_block_starts_a_cool_down_that_retries(self):
        Handler.blocking = True
        window = self.make_window()
        window.url_input.setPlainText(f"{base}/split.mpd\n{base}/limited.mp4")
        window.start_download()
        self.wait(window)
        self.assertIn("1 done", window.message.text())
        self.assertIn("hotspot", window.message.text())
        self.assertEqual(window.btn_download.text(), "Try now")
        self.assertEqual(window.url_input.toPlainText(), f"{base}/limited.mp4")
        for minutes in COOL_DOWNS:  # still blocked each time, so it waits longer and then gives up
            self.assertAlmostEqual(window.retry_at - time.time(), minutes * 60, delta=5)
            window.tick()
            self.assertFalse(window.is_running())
            window.retry_at = time.time()
            window.tick()
            self.wait(window)
        self.assertIsNone(window.retry_at)
        self.assertIn("stopped trying", window.message.text())

        window.start_download()  # by hand, so it starts over
        self.wait(window)
        self.assertIsNotNone(window.retry_at)
        window.cancel_download()
        self.assertIsNone(window.retry_at)
        self.assertEqual(window.btn_download.text(), "Start download")
        self.assertIn("limited", window.url_input.toPlainText())

        window.start_download()
        self.wait(window)
        Handler.blocking = False
        window.btn_download.click()  # Try now, after switching networks
        self.wait(window)
        self.assertEqual(window.rows[0].detail.text(), "Done")
        self.assertIsNone(window.retry_at)

    def test_bad_input_and_folder_are_explained(self):
        window = self.make_window()
        window.start_download()
        self.assertIn("at least one link", window.message.text())
        window.url_input.setPlainText("not a link")
        window.start_download()
        self.assertIn("not a link", window.message.text())
        window.url_input.setPlainText(f"{base}/one.html")
        window.folder_input.setText(os.path.join(__file__, "nope"))  # inside a file
        window.start_download()
        self.assertIn("Can't use that folder", window.message.text())
        self.assertFalse(window.is_running())

    def test_update_button_keeps_links_and_asks_the_launcher(self):
        window = self.make_window()
        self.assertEqual(window.version.text(), f"v{updates.__version__}")
        self.assertFalse(window.btn_update.isVisible())
        window.on_update_found("9.0")
        self.assertTrue(window.btn_update.isVisible())
        window.url_input.setPlainText("https://a.com/x\nhttps://a.com/y")
        with mock.patch("lmd.ui.QApplication.exit") as leave:
            window.retry_at = time.time() + 60
            window.btn_update.click()
            leave.assert_not_called()  # downloads are still waiting
            window.retry_at = None
            window.btn_update.click()
            leave.assert_called_once_with(updates.UPDATE_CODE)
        with mock.patch.dict(os.environ, LMD_UPDATE_RESULT="ok"):
            again = AppUI(self.settings)
            self.addCleanup(again.deleteLater)
        self.assertEqual(again.url_input.toPlainText(), "https://a.com/x\nhttps://a.com/y")
        self.assertIn("now version", again.message.text())
        self.assertNotIn("links", AppUI(self.settings).settings.allKeys())

    def test_settings_are_remembered(self):
        window = self.make_window()
        window.radio_video.setChecked(True)
        window.video_quality.setCurrentIndex(3)
        window.close()
        again = AppUI(self.settings)
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.mode(), "video")
        self.assertEqual(again.video_quality.currentData(), "720")
        self.assertEqual(again.folder_input.text(), self.out)


if __name__ == "__main__":
    unittest.main()
