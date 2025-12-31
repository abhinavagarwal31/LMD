import sys
import os
import threading
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QLabel, QTextEdit, QRadioButton, 
                               QLineEdit, QPushButton, QProgressBar, QFileDialog, 
                               QScrollArea, QFrame, QButtonGroup)
from PySide6.QtCore import Qt, Signal, QObject, Slot
from PySide6.QtGui import QFont, QPalette, QColor
from downloader import MediaDownloader

# Signal Emitter for Thread Safety
class WorkerSignals(QObject):
    progress = Signal(dict)

class AppUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Local Media Downloader")
        self.resize(800, 600)
        
        # Theme Colors
        self.bg_color = "#121212"
        self.surface_color = "#1E1E1E"
        self.accent_color = "#00E5FF"
        self.text_color = "#E0E0E0"
        
        self.apply_theme()
        
        self.signals = WorkerSignals()
        self.signals.progress.connect(self.update_progress)
        
        self.downloader = MediaDownloader()
        self.progress_widgets = {} # Map key -> (lbl, bar, status_lbl)
        
        self.init_ui()

    def apply_theme(self):
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(self.bg_color))
        palette.setColor(QPalette.WindowText, QColor(self.text_color))
        palette.setColor(QPalette.Base, QColor(self.surface_color))
        palette.setColor(QPalette.Text, QColor(self.text_color))
        palette.setColor(QPalette.Button, QColor(self.accent_color))
        palette.setColor(QPalette.ButtonText, QColor("#000000"))
        self.setPalette(palette)
        
        # Global Stylesheet for finer control
        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {self.bg_color}; }}
            QLabel {{ color: {self.text_color}; font-family: 'Segoe UI', sans-serif; }}
            QTextEdit {{ background-color: {self.surface_color}; color: {self.text_color}; border: 1px solid #333; border-radius: 4px; padding: 5px; }}
            QLineEdit {{ background-color: {self.surface_color}; color: {self.text_color}; border: 1px solid #333; border-radius: 4px; padding: 5px; }}
            QPushButton {{ background-color: {self.accent_color}; color: black; border-radius: 4px; padding: 8px; font-weight: bold; }}
            QPushButton:hover {{ background-color: #00B8CC; }}
            QPushButton:disabled {{ background-color: #333; color: #888; }}
            QRadioButton {{ color: {self.text_color}; }}
            QRadioButton::indicator:checked {{ background-color: {self.accent_color}; border: 2px solid {self.accent_color}; border-radius: 6px; }}
            QProgressBar {{ border: none; background-color: {self.surface_color}; border-radius: 4px; text-align: center; color: transparent; }}
            QProgressBar::chunk {{ background-color: {self.accent_color}; border-radius: 4px; }}
        """)

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)
        
        # Header
        header = QLabel("Local Media Downloader")
        header.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {self.accent_color};")
        main_layout.addWidget(header)
        
        # Input Area
        main_layout.addWidget(QLabel("Paste Links (one per line):"))
        self.url_input = QTextEdit()
        self.url_input.setPlaceholderText("https://youtube.com/watch?v=...\nhttps://youtu.be/...")
        self.url_input.setMaximumHeight(150)
        main_layout.addWidget(self.url_input)
        
        # Mode Selection
        mode_layout = QHBoxLayout()
        self.radio_group = QButtonGroup(self)
        
        self.radio_audio = QRadioButton("Audio Only (Best Quality)")
        self.radio_audio.setChecked(True)
        self.radio_group.addButton(self.radio_audio)
        mode_layout.addWidget(self.radio_audio)
        
        self.radio_video = QRadioButton("Video + Audio (Best Quality)")
        self.radio_group.addButton(self.radio_video)
        mode_layout.addWidget(self.radio_video)
        
        mode_layout.addStretch()
        main_layout.addLayout(mode_layout)
        
        # Folder Selection
        folder_layout = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText(os.path.join(os.getcwd(), "dnlds"))
        folder_layout.addWidget(self.folder_input)
        
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self.browse_folder)
        folder_layout.addWidget(browse_btn)
        
        main_layout.addLayout(folder_layout)
        
        # Download Button
        self.btn_download = QPushButton("START DOWNLOAD")
        self.btn_download.clicked.connect(self.start_download)
        main_layout.addWidget(self.btn_download)
        
        # Progress Area
        main_layout.addWidget(QLabel("Progress:"))
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"background-color: {self.bg_color}; border: none;")
        
        self.progress_container = QWidget()
        self.progress_container.setStyleSheet(f"background-color: {self.bg_color};")
        self.progress_layout = QVBoxLayout(self.progress_container)
        self.progress_layout.setAlignment(Qt.AlignTop)
        
        scroll.setWidget(self.progress_container)
        main_layout.addWidget(scroll)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Download Folder")
        if folder:
            self.folder_input.setText(folder)

    def start_download(self):
        raw_text = self.url_input.toPlainText()
        urls = [line.strip() for line in raw_text.splitlines() if line.strip()]
        
        if not urls:
            return
            
        output_path = self.folder_input.text().strip() or os.path.join(os.getcwd(), "dnlds")
        mode = "audio" if self.radio_audio.isChecked() else "video"
        
        self.btn_download.setEnabled(False)
        self.btn_download.setText("DOWNLOADING...")
        
        # Start Thread
        t = threading.Thread(target=self.run_download, args=(urls, output_path, mode), daemon=True)
        t.start()

    def run_download(self, urls, output_path, mode):
        # Callback wrapper to emit signals
        def callback(data):
            self.signals.progress.emit(data)
            
        try:
            if mode == "audio":
                self.downloader.download_audio(urls, output_path, callback)
            else:
                self.downloader.download_video(urls, output_path, callback)
        except Exception as e:
            self.signals.progress.emit({'status': 'critical_error', 'error': str(e)})
        finally:
            self.signals.progress.emit({'status': 'batch_finished'})

    @Slot(dict)
    def update_progress(self, data):
        status = data.get('status')
        
        if status == 'batch_finished':
            self.btn_download.setEnabled(True)
            self.btn_download.setText("START DOWNLOAD")
            return
            
        if status == 'critical_error':
            # Could show a message box here
            print(f"Critical Error: {data.get('error')}")
            self.btn_download.setEnabled(True)
            self.btn_download.setText("START DOWNLOAD")
            return

        # Identify item
        key = data.get('filename') or data.get('url')
        if not key: return
        
        # Create row if not exists
        if key not in self.progress_widgets:
            self.add_progress_row(key)
            
        lbl, bar, stat_lbl = self.progress_widgets[key]
        
        if status == 'downloading':
            p = data.get('percentage', 0)
            bar.setValue(int(p))
            
            # Update label if it was a generic URL and now we have a filename
            if data.get('filename') and lbl.text() != data.get('filename'):
                lbl.setText(data.get('filename'))
                
            stat_lbl.setText(f"{p:.1f}%")
            
        elif status == 'finished':
            bar.setValue(100)
            stat_lbl.setText("Done")
            stat_lbl.setStyleSheet("color: #03DAC6;") # Success Color
            
        elif status == 'error':
            stat_lbl.setText("Failed")
            stat_lbl.setStyleSheet("color: #CF6679;") # Error Color
            
        elif status == 'starting':
            stat_lbl.setText("Starting...")

    def add_progress_row(self, title):
        row_widget = QWidget()
        row_widget.setStyleSheet(f"background-color: {self.surface_color}; border-radius: 4px;")
        layout = QHBoxLayout(row_widget)
        layout.setContentsMargins(10, 5, 10, 5)
        
        lbl = QLabel(title)
        lbl.setFixedWidth(300)
        # lbl.setWordWrap(True) # Optional, might mess up height
        
        bar = QProgressBar()
        bar.setRange(0, 100)
        
        stat_lbl = QLabel("0%")
        stat_lbl.setFixedWidth(80)
        stat_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        layout.addWidget(lbl)
        layout.addWidget(bar)
        layout.addWidget(stat_lbl)
        
        self.progress_layout.addWidget(row_widget)
        self.progress_widgets[title] = (lbl, bar, stat_lbl)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AppUI()
    window.show()
    sys.exit(app.exec())
