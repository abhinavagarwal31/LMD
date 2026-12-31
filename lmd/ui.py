import os
import shutil
import sys
import threading
import time

from PySide6.QtCore import QObject, QSettings, QStandardPaths, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .downloader import (AUDIO_QUALITIES, VIDEO_QUALITIES, MediaDownloader,
                         find_js_runtimes, normalize_url, parse_urls)
from .hud import (ACCENT, ERROR, MUTED, SUCCESS, TEXT, WARNING, Backdrop, Core, Panel,
                  SegmentBar, TypedLabel, mono_font)
from .tools import find_tool
from . import __version__, updates

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the project folder
DEFAULT_FOLDER = os.path.normpath(os.path.join(
    QStandardPaths.writableLocation(QStandardPaths.DownloadLocation), "LMD"))
SETTINGS_FILE = os.path.join(APP_DIR, "settings.ini")
FFMPEG_INSTALL = {
    "win32": "winget install Gyan.FFmpeg",
    "darwin": "brew install ffmpeg",
}.get(sys.platform, "sudo apt install ffmpeg")

# Minutes to wait before each automatic retry when a site blocks the connection.
# A YouTube block we timed was still there after 36 minutes and gone after 70.
COOL_DOWNS = (60, 60, 120)

FIELD = "rgba(0, 20, 30, 200)"
BORDER = "#1D4A5A"
POPUP = "#071821"

STYLESHEET = f"""
    QScrollArea, #rows {{ background: transparent; border: none; }}
    QLabel, QRadioButton {{ color: {TEXT}; }}
    QMessageBox {{ background-color: {POPUP}; }}
    QToolTip {{ background-color: {POPUP}; color: {TEXT}; border: 1px solid {BORDER}; }}
    QPlainTextEdit, QLineEdit, QComboBox {{
        background-color: {FIELD}; color: {TEXT};
        border: 1px solid {BORDER}; border-radius: 2px; padding: 5px;
        selection-background-color: {ACCENT}; selection-color: black;
    }}
    QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
    QComboBox QAbstractItemView {{
        background-color: {POPUP}; color: {TEXT};
        selection-background-color: {ACCENT}; selection-color: black;
    }}
    QPushButton {{
        background-color: rgba(0, 229, 255, 18); color: {TEXT};
        border: 1px solid {BORDER}; border-radius: 2px; padding: 8px 14px;
    }}
    QPushButton:hover, QPushButton:focus {{ border-color: {ACCENT}; background-color: rgba(0, 229, 255, 45); }}
    QPushButton:disabled {{ color: #557480; background-color: transparent; }}
    QPushButton#primary {{
        background-color: rgba(0, 229, 255, 50); color: {ACCENT};
        border: 1px solid {ACCENT}; padding: 10px 14px;
    }}
    QPushButton#primary:hover, QPushButton#primary:focus {{ background-color: {ACCENT}; color: black; }}
    QPushButton#primary:disabled {{ background-color: rgba(0, 229, 255, 15); color: {MUTED}; border-color: {BORDER}; }}
    QRadioButton::indicator {{
        width: 12px; height: 12px; border-radius: 7px;
        border: 1px solid {MUTED}; background-color: {FIELD};
    }}
    QRadioButton::indicator:checked {{ background-color: {ACCENT}; border-color: {ACCENT}; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; }}
    QScrollBar::handle:vertical {{ background: {BORDER}; min-height: 24px; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent; height: 0;
    }}
"""


def format_speed(bytes_per_second):
    for unit in ("B/s", "KB/s", "MB/s"):
        if bytes_per_second < 1024:
            return f"{bytes_per_second:.0f} {unit}" if unit == "B/s" else f"{bytes_per_second:.1f} {unit}"
        bytes_per_second /= 1024
    return f"{bytes_per_second:.1f} GB/s"


def format_eta(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def greeting():
    hour = time.localtime().tm_hour
    part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening"
    return f"Good {part}. All systems ready."


def free_space(folder):
    """Free disk space where the folder is, or will be created."""
    while not os.path.exists(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    try:
        return f"{shutil.disk_usage(folder).free / 1e9:.0f} GB free"
    except OSError:
        return "unknown"


class ElidedLabel(QLabel):
    """A single-line label that shortens long text with an ellipsis."""

    def __init__(self, text):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text):
        self._full_text = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, self.width()))


class DownloadRow(Panel):
    """Shows the title, progress and status of one link."""

    def __init__(self, url):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)
        self.title = ElidedLabel(url)
        self.bar = SegmentBar()
        self.detail = QLabel()
        self.detail.setFont(mono_font(11))
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setWordWrap(True)
        for widget in (self.title, self.bar, self.detail):
            layout.addWidget(widget)
        self.finished = False  # nothing more will happen to this link
        self._set_detail("Waiting")

    def _set_detail(self, text, color=MUTED):
        self.detail.setText(text)
        self.detail.setStyleSheet(f"color: {color};")
        accent = ACCENT if color == MUTED else color
        self.set_color(accent)
        self.bar.set_color(accent)

    def update_from(self, data):
        status = data["status"]
        self.finished = status in ("finished", "error", "blocked", "cancelled")
        if data.get("title"):
            self.title.set_full_text(data["title"])
        if "percentage" in data:
            self.bar.setValue(int(data["percentage"] * 10))
        item = f"Item {data['item']} of {data['count']}" if data.get("count", 1) > 1 else None

        if status == "starting":
            self._set_detail("Looking up link…")
        elif status == "downloading":
            parts = [item, f"{data['percentage']:.0f}%"]
            if data.get("speed"):
                parts.append(format_speed(data["speed"]))
            if data.get("eta") is not None:
                parts.append(f"{format_eta(data['eta'])} left")
            self._set_detail("  ·  ".join(p for p in parts if p))
        elif status == "processing":
            self._set_detail("  ·  ".join(p for p in (item, "Converting…") if p))
        elif status == "finished":
            self.bar.setValue(1000)
            saved, existing = data["saved"], data["existing"]
            if existing >= saved:
                text = "Already in this folder"
            elif saved > 1:
                text = f"Done  ·  {saved} files" + (f" ({existing} already there)" if existing else "")
            else:
                text = "Done"
            self._set_detail(text, SUCCESS)
        elif status == "error":
            self._set_detail(f"Failed: {data['error']}", ERROR)
        elif status == "blocked":
            self._set_detail(f"Waiting: {data['site']} is blocking this connection", WARNING)
        elif status == "cancelled":
            self._set_detail("Cancelled")


class WorkerSignals(QObject):
    """Carries events from the worker thread to the UI thread."""
    progress = Signal(dict)
    update_found = Signal(str)  # its version
    batch_finished = Signal(str)  # error message, or "" when the batch ran normally


class AppUI(QMainWindow):
    def __init__(self, settings_file=SETTINGS_FILE):
        super().__init__()
        self.setWindowTitle("Local Media Downloader")
        self.resize(860, 760)
        self.setStyleSheet(STYLESHEET)

        self.settings = QSettings(settings_file, QSettings.IniFormat)
        self.downloader = MediaDownloader()
        self.worker = None
        self.rows = []
        self.results = {}  # link -> final status, for the current batch
        self.speed = None  # bytes per second of the current download
        self.blocked_sites = set()  # sites that refused this batch
        self.retry_at = None  # when a cool-down ends, or None outside of one
        self.retries = 0  # automatic retries since the user last pressed Start
        self.cool_down_note = ""

        self.signals = WorkerSignals()
        self.signals.progress.connect(self.on_progress)
        self.signals.batch_finished.connect(self.on_batch_finished)

        self.signals.update_found.connect(self.on_update_found)

        self.init_ui()
        self.load_settings()
        self.status.type_text(greeting())
        self.show_update_result(os.environ.pop("LMD_UPDATE_RESULT", None))
        if not self.check_tools():
            self.set_status("error", "OFFLINE", "FFmpeg is missing.")
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.update_telemetry()
        if updates.can_update():
            threading.Thread(target=self._look_for_update, daemon=True).start()

    # --- Layout ---
    def init_ui(self):
        central = Backdrop()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        layout.addLayout(self._build_header())

        layout.addWidget(self._caption("Paste links, one per line"))
        self.url_input = QPlainTextEdit()
        self.url_input.setPlaceholderText("https://youtube.com/watch?v=...\nhttps://youtu.be/...")
        self.url_input.setTabChangesFocus(True)
        self.url_input.setFont(mono_font(12))
        self.url_input.setMaximumHeight(110)
        layout.addWidget(self.url_input)

        mode_row = QHBoxLayout()
        self.radio_audio = QRadioButton("Audio only")
        self.radio_video = QRadioButton("Video + audio")
        self.radio_group = QButtonGroup(self)
        for radio in (self.radio_audio, self.radio_video):
            self.radio_group.addButton(radio)
            mode_row.addWidget(radio)
        mode_row.addStretch()
        mode_row.addWidget(self._caption("Quality"))
        self.audio_quality = self._quality_combo(AUDIO_QUALITIES)
        self.video_quality = self._quality_combo(VIDEO_QUALITIES)
        mode_row.addWidget(self.audio_quality)
        mode_row.addWidget(self.video_quality)
        layout.addLayout(mode_row)
        self.radio_audio.toggled.connect(self.on_mode_changed)
        self.radio_audio.setChecked(True)

        folder_row = QHBoxLayout()
        folder_row.addWidget(self._caption("Save to"))
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText(DEFAULT_FOLDER)
        folder_row.addWidget(self.folder_input)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_folder)
        folder_row.addWidget(browse)
        open_folder = QPushButton("Open folder")
        open_folder.clicked.connect(self.open_folder)
        folder_row.addWidget(open_folder)
        layout.addLayout(folder_row)

        action_row = QHBoxLayout()
        self.btn_download = QPushButton("Start download")
        self.btn_download.setObjectName("primary")
        self.btn_download.setFont(mono_font(13, 2, bold=True))
        self.btn_download.clicked.connect(self.start_download)
        action_row.addWidget(self.btn_download, 1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_download)
        action_row.addWidget(self.btn_cancel)
        layout.addLayout(action_row)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.btn_download.click)

        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("rows")
        self.rows_layout = QVBoxLayout(container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setAlignment(Qt.AlignTop)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)

    def _build_header(self):
        header = QHBoxLayout()
        header.setSpacing(18)
        self.core = Core()
        header.addWidget(self.core)

        titles = QVBoxLayout()
        titles.setSpacing(6)
        title = QLabel("LOCAL MEDIA DOWNLOADER")
        title.setFont(mono_font(19, 3, bold=True))
        title.setStyleSheet(f"color: {ACCENT};")
        self.status = TypedLabel()
        self.status.setFont(mono_font(12))
        titles.addStretch()
        self.version = QLabel(f"v{__version__}")
        self.version.setFont(mono_font(11))
        self.version.setStyleSheet(f"color: {MUTED};")
        title_row = QHBoxLayout()
        title_row.addWidget(title)
        title_row.addWidget(self.version, 0, Qt.AlignBottom)
        title_row.addStretch()
        titles.addLayout(title_row)
        titles.addWidget(self.status)
        titles.addStretch()
        header.addLayout(titles, 1)

        panel = Panel()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(14, 10, 14, 10)
        self.telemetry = QLabel()
        self.telemetry.setTextFormat(Qt.PlainText)
        self.telemetry.setFont(mono_font(11))
        self.telemetry.setMinimumWidth(self.telemetry.fontMetrics().horizontalAdvance("SPEED  1023.9 MB/s"))
        panel_layout.addWidget(self.telemetry)
        self.btn_update = QPushButton()
        self.btn_update.setVisible(False)  # until there is one
        self.btn_update.clicked.connect(self.update_app)
        side = QVBoxLayout()
        side.addStretch()
        side.addWidget(panel)
        side.addWidget(self.btn_update)
        side.addStretch()
        header.addLayout(side)
        return header

    @staticmethod
    def _caption(text):
        label = QLabel(text.upper())
        label.setFont(mono_font(10, 1.5))
        label.setStyleSheet(f"color: {MUTED};")
        return label

    @staticmethod
    def _quality_combo(choices):
        combo = QComboBox()
        for key, label in choices:
            combo.addItem(label, key)
        return combo

    def on_mode_changed(self):
        audio = self.radio_audio.isChecked()
        self.audio_quality.setVisible(audio)
        self.video_quality.setVisible(not audio)

    def show_message(self, text, color=MUTED):
        self.message.setText(text)
        self.message.setStyleSheet(f"color: {color};")

    def set_status(self, state, caption, text, progress=0.0):
        """Update the core and the typed status line together."""
        self.core.set_state(state, caption, progress)
        self.status.type_text(text, ERROR if state == "error" else ACCENT)

    def tick(self):
        self.update_telemetry()
        if self.retry_at is None:
            return
        if time.time() >= self.retry_at:
            self.retries += 1
            self._start()
        else:
            self.show_cool_down()

    def update_telemetry(self):
        queue = f"{len(self.results)} of {len(self.rows)}" if self.is_running() else "empty"
        if self.retry_at is not None:
            queue = f"{list(self.results.values()).count('blocked')} waiting"
        speed = format_speed(self.speed) if self.is_running() and self.speed else "--"
        self.telemetry.setText("\n".join((
            f"TIME   {time.strftime('%H:%M:%S')}",
            f"DISK   {free_space(self.output_folder())}",
            f"QUEUE  {queue}",
            f"SPEED  {speed}")))

    def batch_progress(self):
        done = sum(1000 if row.finished else row.bar.value() for row in self.rows)
        return done / (10 * len(self.rows))

    # --- Settings ---
    def load_settings(self):
        self.folder_input.setText(self.settings.value("folder", ""))
        self.url_input.setPlainText(self.settings.value("links", ""))  # set only by an update
        self.settings.remove("links")
        if self.settings.value("mode") == "video":
            self.radio_video.setChecked(True)
        for name, combo in (("audio_quality", self.audio_quality), ("video_quality", self.video_quality)):
            index = combo.findData(self.settings.value(name))
            if index >= 0:
                combo.setCurrentIndex(index)

    def save_settings(self):
        self.settings.setValue("folder", self.folder_input.text().strip())
        self.settings.setValue("mode", self.mode())
        self.settings.setValue("audio_quality", self.audio_quality.currentData())
        self.settings.setValue("video_quality", self.video_quality.currentData())
        self.settings.sync()

    # --- Updates ---
    def _look_for_update(self):
        """Runs in its own thread. Being offline is no reason to bother anyone."""
        try:
            version = updates.new_version()
            if version:
                self.signals.update_found.emit(version)
        except Exception as e:
            print(f"Could not look for updates: {e}", file=sys.stderr)

    @Slot(str)
    def on_update_found(self, version):
        self.btn_update.setText(f"Update to {version}")
        self.btn_update.setToolTip("Installs the new version and reopens LMD")
        self.btn_update.setVisible(True)

    def update_app(self):
        if self.is_running() or self.retry_at is not None:
            self.show_message("Finish or cancel your downloads first, then update.")
            return
        self.save_settings()
        self.settings.setValue("links", self.url_input.toPlainText())
        self.settings.sync()
        QApplication.exit(updates.UPDATE_CODE)  # launch.py takes over from here

    def show_update_result(self, result):
        if result == "ok":
            self.show_message(f"LMD is now version {__version__}.", SUCCESS)
        elif result:
            self.show_message(f"The update didn't work, so LMD is unchanged. Reason: {result}", ERROR)

    def mode(self):
        return "audio" if self.radio_audio.isChecked() else "video"

    def output_folder(self):
        return os.path.expanduser(self.folder_input.text().strip()) or DEFAULT_FOLDER

    # --- Actions ---
    def check_tools(self):
        """Explain missing tools. Returns False when downloading cannot work."""
        if not (find_tool("ffmpeg") and find_tool("ffprobe")):
            self.show_message(f"FFmpeg is missing. Install it with: {FFMPEG_INSTALL}. "
                              "Then restart this app.", ERROR)
            return False
        if not find_js_runtimes():
            self.show_message("No JavaScript runtime found, so YouTube may offer lower quality. "
                              "Run: pip install -r requirements.txt")
        return True

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select download folder", self.output_folder())
        if folder:
            self.folder_input.setText(folder)

    def open_folder(self):
        folder = self.output_folder()
        if os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        else:
            self.show_message("That folder doesn't exist yet. It is created by your first download.")

    def is_running(self):
        return self.worker is not None

    def start_download(self):
        self.retries = 0
        self._start()

    def _start(self):
        if self.is_running():
            return
        self.end_cool_down()
        urls, invalid = parse_urls(self.url_input.toPlainText())
        if invalid:
            self.show_message(f"This line is not a link: {invalid[0]}", ERROR)
            return
        if not urls:
            self.show_message("Paste at least one link first.", ERROR)
            return
        if not self.check_tools():
            return
        folder = self.output_folder()
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            self.show_message(f"Can't use that folder: {e.strerror or e}", ERROR)
            return
        if not os.access(folder, os.W_OK):
            self.show_message("Can't save to that folder: no write permission.", ERROR)
            return

        self.save_settings()
        for row in self.rows:
            row.deleteLater()
        self.rows = [DownloadRow(url) for url in urls]
        for row in self.rows:
            self.rows_layout.addWidget(row)
        self.results = {}
        self.blocked_sites = set()
        self.speed = None
        self.set_status("active", "ACTIVE", "Acquiring media…")

        self.btn_download.setEnabled(False)
        self.btn_download.setText("Downloading…")
        self.btn_cancel.setEnabled(True)
        self.show_message("")

        combo = self.audio_quality if self.mode() == "audio" else self.video_quality
        self.worker = threading.Thread(
            target=self._run, args=(urls, folder, self.mode(), combo.currentData()), daemon=True)
        self.worker.start()

    def _run(self, *args):
        """Worker thread body; talks to the UI only through signals."""
        error = ""
        try:
            self.downloader.download(*args, self.signals.progress.emit)
        except Exception as e:
            error = str(e) or type(e).__name__
        self.signals.batch_finished.emit(error)

    def start_cool_down(self, note):
        """Leave the sites alone for a while, then try the unfinished links again."""
        self.cool_down_note = note
        self.retry_at = time.time() + COOL_DOWNS[self.retries] * 60
        self.btn_download.setText("Try now")
        self.btn_cancel.setEnabled(True)
        self.status.type_text("Cooling down. Standing by to retry.", WARNING)
        self.show_cool_down()
        self.update_telemetry()

    def show_cool_down(self):
        left = format_eta(max(self.retry_at - time.time(), 0))
        self.core.set_state("paused", left)
        self.show_message(f"{self.cool_down_note} Trying again in {left}, if you keep LMD open. In a hurry? "
                          "Switch to another network, such as your phone's hotspot, and press Try now.", WARNING)

    def end_cool_down(self):
        if self.retry_at is None:
            return
        self.retry_at = None
        self.btn_download.setText("Start download")
        self.btn_cancel.setEnabled(False)
        self.set_status("idle", "READY", "Standing by.")

    def cancel_download(self):
        if self.retry_at is not None:
            self.end_cool_down()
            self.show_message("Stopped waiting. Unfinished links are still in the box.")
            self.update_telemetry()
            return
        self.downloader.cancel()
        self.btn_cancel.setEnabled(False)
        self.show_message("Cancelling…")

    @Slot(dict)
    def on_progress(self, data):
        row = self.rows[data["id"]]
        row.update_from(data)
        self.speed = data.get("speed") if data["status"] == "downloading" else None
        self.core.set_state("active", "ACTIVE", self.batch_progress())
        if row.finished:
            self.results[data["url"]] = data["status"]
        if data["status"] == "blocked":
            self.blocked_sites.add(data["site"])

    @Slot(str)
    def on_batch_finished(self, error):
        self.worker = None
        self.btn_download.setEnabled(True)
        self.btn_download.setText("Start download")
        self.btn_cancel.setEnabled(False)

        # Keep only unfinished links, so pressing Start again retries them.
        lines = self.url_input.toPlainText().splitlines()
        self.url_input.setPlainText("\n".join(
            line for line in lines if self.results.get(normalize_url(line)) != "finished"))

        if error:
            self.show_message(f"Something went wrong: {error}", ERROR)
            self.set_status("error", "ERROR", "Download stopped.", self.batch_progress())
            return
        counts = {s: list(self.results.values()).count(s) for s in ("finished", "error", "cancelled")}
        parts = [f"{counts[s]} {label}" for s, label in
                 (("finished", "done"), ("error", "failed"), ("cancelled", "cancelled")) if counts[s]]
        text = ", ".join(parts) + "." if parts else ""
        if self.blocked_sites and not counts["cancelled"]:
            sites = " and ".join(sorted(self.blocked_sites))
            note = f"{text} {sites} is blocking this connection for now.".strip()
            if self.retries < len(COOL_DOWNS):
                self.start_cool_down(note)
            else:
                self.show_message(f"{note} LMD has stopped trying. Switch to another network, or try again "
                                  "tomorrow. Unfinished links are still in the box.", ERROR)
                self.set_status("error", "BLOCKED", "Still blocked after several tries.", 100)
            return
        if counts["error"] or counts["cancelled"]:
            text += " Unfinished links are still in the box; press Start download to retry."
        self.show_message(text, ERROR if counts["error"] else TEXT)
        if counts["error"]:
            self.set_status("error", "ALERT", "Some links need attention.", 100)
        elif counts["cancelled"]:
            self.set_status("idle", "READY", "Download cancelled. Standing by.")
        else:
            self.set_status("done", "DONE", "All downloads complete.", 100)

    def closeEvent(self, event):
        worker = self.worker
        if self.retry_at is not None:
            answer = QMessageBox.question(self, "Quit?", "Some downloads are waiting to be tried again. Quit anyway?")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        if worker is not None:
            answer = QMessageBox.question(self, "Quit?", "Downloads are still running. Stop them and quit?")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.downloader.cancel()
            worker.join(timeout=3)
        self.save_settings()
        event.accept()
