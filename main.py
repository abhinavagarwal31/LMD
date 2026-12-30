import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ui import APP_DIR, AppUI

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(os.path.join(APP_DIR, "icon.png")))
    window = AppUI()
    window.show()
    sys.exit(app.exec())
