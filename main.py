from ui import AppUI, QApplication
import sys

if __name__ == "__main__":
    # The UI file now handles the app run logic in its if-main block, 
    # but for this entry point we should do it properly.
    
    # Check if QApplication already exists (rare in this context but good practice)
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)
    
    window = AppUI()
    window.show()
    
    sys.exit(app.exec())
