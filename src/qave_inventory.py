"""
Qave Inventory — a desktop inventory tracker backed by a shared Google Sheet.

Run from source (from the repo root):
    pip install -r requirements.txt
    python src/qave_inventory.py

Build a double-clickable app:
    ./scripts/build_mac.sh
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # so "ui" and "data" import

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from app_info import APP_TITLE, APP_VERSION
from ui import theme
from ui.main_window import MainWindow


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")             # consistent look on every Mac
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.STYLESHEET)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
