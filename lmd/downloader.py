"""Download engine: wraps yt-dlp and reports progress as simple dict events.

Every event carries the `id` of the link it belongs to (its position in the
batch), so one link is always one row in the UI no matter how many streams,
conversions or playlist items it involves.

Event statuses: starting, downloading, processing, finished, error, blocked, cancelled.
"""
import os
import re
import threading
import time
from urllib.parse import urlsplit

import yt_dlp
from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.utils import DownloadCancelled

from .tools import find_tool

# Choices offered by the UI, as (key, label). The first entry is the default.
AUDIO_QUALITIES = [
    ("mp3", "MP3 (320 kbps)"),
    ("original", "Original format (no re-encoding)"),
]
VIDEO_QUALITIES = [
    ("best", "Best available"),
    ("compatible", "Most compatible (H.264)"),
    ("1080", "Up to 1080p"),
    ("720", "Up to 720p"),
    ("480", "Up to 480p"),
]

PROGRESS_INTERVAL = 0.1  # seconds between progress events


def find_js_runtimes():
    """JavaScript runtimes yt-dlp can use to unlock all YouTube formats."""
    found = {name: find_tool(name) for name in ("deno", "node", "bun")}
    return {name: {"path": path} for name, path in found.items() if path}


def parse_urls(text):
    """Split pasted text into (unique links in order, lines that are not links)."""
    urls, invalid = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        url = normalize_url(line)
        if url is None:
            invalid.append(line)
        elif url not in urls:
            urls.append(url)
    return urls, invalid


def normalize_url(line):
    line = line.strip()
    if re.match(r"https?://[^\s/]+\S*$", line, re.I):
        return line
    if re.match(r"[\w-]+(\.[\w-]+)+(/\S*)?$", line):  # e.g. youtu.be/abc
        return "https://" + line
    return None


def clean_error(message):
    """Turn a yt-dlp error into one readable sentence."""
    message = re.sub(r"\x1b\[[0-9;]*m", "", str(message))
    message = re.sub(r"^ERROR:\s*", "", message)
    message = re.sub(r"^\[[^\]]+\]\s*", "", message)
    message = re.split(r"\s*\(caused by |; please report this issue on ", message)[0]
    return message.strip() or "Unknown error"


def is_block(message):
    """Whether an error means the site is refusing this connection for a while."""
    return bool(re.search(r"not a bot|HTTP Error 429|Too Many Requests|rate-limited", message, re.I))


def site_name(url):
    host = (urlsplit(url).hostname or url).removeprefix("www.")
    return "YouTube" if re.search(r"(^|\.)(youtube\.com|youtu\.be)$", host) else host


class _Blocked(DownloadCancelled):
    """Ends a link at once, because more requests can make a block last longer."""


class _Job:
    """Tracks one link and acts as yt-dlp's logger and hook target."""

    def __init__(self, job_id, url, emit, cancel_event):
        self.id = job_id
        self.url = url
        self._emit = emit
        self._cancel = cancel_event
        self.errors = []
        self.saved = 0
        self.existing = 0
        self.silent = 0  # kept as video, because there was no sound to extract
        self.item, self.count = 1, 1
        self._sizes = {}  # format_id -> expected bytes, for the current item
        self._done = {}  # format_id -> finished fraction, for the current item
        self._last_emit = 0.0

    def emit(self, status, **data):
        self._emit({"id": self.id, "url": self.url, "status": status, **data})

    def check_cancelled(self):
        if self._cancel.is_set():
            raise DownloadCancelled("Cancelled")

    # --- yt-dlp logger interface ---
    def debug(self, message):
        if "has already been downloaded" in message:
            self.existing += 1
        self.check_cancelled()

    def warning(self, message):
        pass

    def error(self, message):
        if "unable to obtain file audio codec" in message:
            self.silent += 1
            self.errors.append("This video has no sound, so it was saved as a video instead.")
            return
        self.errors.append(clean_error(message))
        if is_block(message):
            raise _Blocked(message)

    # --- yt-dlp hooks ---
    def item_started(self, info):
        """Called once per video, before its streams are downloaded."""
        self.check_cancelled()
        self.item = info.get("playlist_autonumber") or 1
        self.count = info.get("n_entries") or 1
        formats = info.get("requested_formats") or [info]
        sizes = [f.get("filesize") or f.get("filesize_approx") for f in formats]
        if not all(sizes):
            sizes = [1] * len(formats)
        self._sizes = {f.get("format_id"): size for f, size in zip(formats, sizes)}
        self._done = {}
        title = info.get("title") or self.url
        if self.count > 1:
            title = f"{info.get('playlist_title') or 'Playlist'}: {title}"
        self.emit("downloading", title=title, **self._position())

    def on_progress(self, d):
        self.check_cancelled()
        if d["status"] not in ("downloading", "finished"):
            return
        if d["status"] == "finished":
            fraction = 1.0
        else:
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            fraction = min((d.get("downloaded_bytes") or 0) / total, 1.0) if total else 0.0
        format_id = (d.get("info_dict") or {}).get("format_id")
        # Size estimates wobble while streaming; never let the bar go backwards.
        self._done[format_id] = max(fraction, self._done.get(format_id, 0.0))

        now = time.monotonic()
        if fraction < 1.0 and now - self._last_emit < PROGRESS_INTERVAL:
            return
        self._last_emit = now
        self.emit("downloading", speed=d.get("speed"), eta=d.get("eta"), **self._position())

    def on_postprocess(self, d):
        self.check_cancelled()
        # Before any data has arrived this is only cover art being prepared.
        if d["status"] == "started" and self._done:
            self.emit("processing", **self._position())

    def on_saved(self, filepath):
        self.saved += 1

    def _position(self):
        total = sum(self._sizes.values()) or 1
        fraction = sum(self._sizes.get(k, 0) * v for k, v in self._done.items()) / total
        percentage = (self.item - 1 + min(fraction, 1.0)) / self.count * 100
        return {"percentage": percentage, "item": self.item, "count": self.count}


class _ItemStartPP(PostProcessor):
    """Runs before each video downloads; the only place all chosen streams are known."""

    def __init__(self, job):
        super().__init__()
        self._job = job

    def run(self, info):
        self._job.item_started(info)
        return [], info


class MediaDownloader:
    def __init__(self):
        self._cancel = threading.Event()

    def cancel(self):
        """Stop the running batch as soon as possible (safe from any thread)."""
        self._cancel.set()

    def download(self, urls, output_path, mode, quality, callback):
        """Download links one after another. Blocks; call from a worker thread."""
        self._cancel.clear()
        blocked = set()  # sites to leave alone for the rest of this batch
        for job_id, url in enumerate(urls):
            job = _Job(job_id, url, callback, self._cancel)
            if self._cancel.is_set():
                job.emit("cancelled")
                continue
            site = site_name(url)
            if site in blocked:
                job.emit("blocked", site=site)
                continue
            job.emit("starting")
            try:
                with yt_dlp.YoutubeDL(self._options(job, output_path, mode, quality)) as ydl:
                    ydl.add_post_processor(_ItemStartPP(job), when="before_dl")
                    ydl.download([url])
            except _Blocked:
                blocked.add(site)
                job.emit("blocked", site=site)
                continue
            except DownloadCancelled:
                job.emit("cancelled")
                continue
            except Exception as e:
                job.errors.append(clean_error(e))
            self._report_result(job)

    @staticmethod
    def _report_result(job):
        if job.errors:
            error = job.errors[0]
            saved = job.saved - job.silent  # yt-dlp counts silent ones as saved
            if saved > 0:
                error = f"Saved {saved}, failed {len(job.errors)}. First problem: {error}"
            job.emit("error", error=error)
        elif not job.saved:
            job.emit("error", error="Nothing to download at this link")
        else:
            job.emit("finished", saved=job.saved, existing=job.existing)

    @staticmethod
    def _options(job, output_path, mode, quality):
        # The video ID keeps two videos with the same title from colliding.
        name = "%(title).150B [%(id).40B]"
        opts = {
            "logger": job,
            "noprogress": True,
            "progress_hooks": [job.on_progress],
            "postprocessor_hooks": [job.on_postprocess],
            "post_hooks": [job.on_saved],
            "ignoreerrors": True,  # one dead playlist item must not stop the rest
            "noplaylist": True,  # watch?v=X&list=Y means video X, not the whole list
            "retries": 10,
            "fragment_retries": 10,
            "extractor_retries": 3,
            "socket_timeout": 30,
            "skip_unavailable_fragments": False,  # fail rather than save a broken file
            "concurrent_fragment_downloads": 4,
            "js_runtimes": find_js_runtimes(),
        }
        ffmpeg = find_tool("ffmpeg")
        if ffmpeg:
            opts["ffmpeg_location"] = os.path.dirname(ffmpeg)

        tags = {"key": "FFmpegMetadata", "add_metadata": True}
        if mode == "audio":
            opts["format"] = "bestaudio/best"
            if quality == "original":
                # Distinct name: otherwise a later MP3 download of the same video
                # would treat this file as its source and delete it.
                name += " original"
                opts["postprocessors"] = [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "best"}, tags]
            else:
                opts["final_ext"] = "mp3"  # recognise files that are already converted
                opts["writethumbnail"] = True
                opts["postprocessors"] = [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"},
                    tags,
                    {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                    {"key": "EmbedThumbnail"},
                ]
        else:
            # Resolution in the name lets different qualities sit side by side.
            name += "%(height& {}p|)s"
            opts["format"] = "bestvideo+bestaudio/best"
            opts["merge_output_format"] = "mp4"
            opts["postprocessors"] = [tags]
            if quality == "compatible":
                name += " H.264"
                opts["format_sort"] = ["vcodec:h264", "res", "fps", "acodec:aac"]
            elif quality != "best":
                opts["format_sort"] = [f"res:{quality}"]
        opts["outtmpl"] = os.path.join(output_path.replace("%", "%%"), name + ".%(ext)s")
        return opts
