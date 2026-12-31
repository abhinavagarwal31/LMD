import os
import subprocess
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import updates
from .instance import SingleInstance
from .ui import APP_DIR, AppUI


def main():
    if sys.platform == "win32":
        # Without its own ID, the taskbar shows Python's icon instead of ours.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("local.lmd")
    app = QApplication(sys.argv)
    instance = SingleInstance(APP_DIR)
    if instance.already_open():
        return 0
    if sys.platform != "darwin":
        app.setStyle("Fusion")  # native styles there ignore parts of our dark theme
    app.setWindowIcon(QIcon(os.path.join(APP_DIR, "assets", "icon.png")))
    window = AppUI()
    window.show()
    instance.listen(window)
    code = app.exec()
    if code == updates.UPDATE_CODE and "LMD_APP" in os.environ:
        # Inside LMD.app no launch.py is waiting for us, so start one that takes over.
        subprocess.Popen([sys.executable, "launch.py", "--update-app", str(os.getpid())],
                         cwd=APP_DIR, stdin=subprocess.DEVNULL, start_new_session=True)
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())
