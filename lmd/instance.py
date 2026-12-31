"""Keeps LMD to one open window: starting it again shows the one that is there."""
import hashlib
import sys

from PySide6.QtCore import QObject, Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance(QObject):
    def __init__(self, folder):
        super().__init__()
        # Per folder, so that an installed copy and a git clone can both be open.
        self._name = "lmd-" + hashlib.sha256(folder.encode()).hexdigest()[:16]
        self._server = None
        self._window = None

    def already_open(self):
        """Ask an LMD that is already open to show itself. Returns False if there is none."""
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # or only its taskbar icon would flash
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(1000):
            return False
        # Wait for an answer, because a copy that is closing or stuck can't show itself.
        return socket.waitForReadyRead(3000)

    def listen(self, window):
        """Show this window whenever LMD is started again."""
        self._window = window
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)
        self._server.newConnection.connect(self._show)
        if not self._server.listen(self._name):  # left behind by a crash
            QLocalServer.removeServer(self._name)
            self._server.listen(self._name)

    def _show(self):
        socket = self._server.nextPendingConnection()
        socket.disconnected.connect(socket.deleteLater)
        socket.write(b"ok")
        socket.flush()
        self._window.setWindowState(self._window.windowState() & ~Qt.WindowMinimized)
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()
