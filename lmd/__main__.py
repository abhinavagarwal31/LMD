import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .ui import APP_DIR, AppUI

if __name__ == "__main__":
    if sys.platform == "win32":
        # Without its own ID, the taskbar shows Python's icon instead of ours.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("local.lmd")
    app = QApplication(sys.argv)
    if sys.platform != "darwin":
        app.setStyle("Fusion")  # native styles there ignore parts of our dark theme
    app.setWindowIcon(QIcon(os.path.join(APP_DIR, "assets", "icon.png")))
    window = AppUI()
    window.show()
    sys.exit(app.exec())
