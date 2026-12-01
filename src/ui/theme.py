"""
The app's look: a dark-green sidebar, warm off-white background, and white cards.
Colours are named here once; everything else refers to these names.
"""

from PyQt5.QtGui import QColor, QPalette

# ── colours ───────────────────────────────────────────────────────────────────
INK, SUBTLE, MUTED = "#1A1A18", "#5F5E5A", "#8A8984"
BG, CARD, BORDER, DIVIDER = "#F4F3EF", "#FFFFFF", "#E7E5E0", "#F0EEE9"
ACCENT, ACCENT_DARK, ACCENT_SOFT = "#1F6B4F", "#18573F", "#E3F1EA"
SIDEBAR, SIDEBAR_HOVER, SIDEBAR_ACTIVE = "#1E3A2F", "#264A3C", "#2E5747"
SIDEBAR_TEXT, SIDEBAR_MUTED = "#CFDDD5", "#8FAA9C"
GREEN, AMBER, RED, BLUE = "#2E7D4F", "#9A6408", "#B03A2E", "#2F5E9E"

# status pills: kind → (background, text)
PILLS = {"ok":      ("#E3F1EA", "#2E6B45"),
         "low":     ("#FBEFD5", "#8A5A0B"),
         "out":     ("#FBE3E1", "#A32D2D"),
         "info":    ("#E4ECF8", "#2F5E9E"),
         "neutral": ("#EFEEEA", "#5F5E5A")}
LEVEL_PILL = {0: "out", 1: "low", 2: "ok"}                 # stock level → pill kind
LEVEL_COLOR = {0: RED, 1: AMBER, 2: GREEN}
UNIT_PILL = {"working": "ok", "loaned": "info", "broken": "out", "in repairs": "low", "dormant": "neutral"}
UNIT_COLORS = {"working": GREEN, "loaned": BLUE, "broken": RED, "in repairs": AMBER, "dormant": MUTED}

STYLESHEET = f"""
    QWidget {{ font-size: 13px; color: {INK}; }}
    QMainWindow, QDialog, QWidget#content, QStackedWidget, QScrollArea, QWidget#page {{ background: {BG}; }}
    QLabel {{ background: transparent; }}
    QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
    QFrame#panel {{ background: {CARD}; border-left: 1px solid {BORDER}; }}
    QFrame#sidebar {{ background: {SIDEBAR}; }}
    QFrame#sideCard {{ background: #24443A; border-radius: 10px; }}
    QFrame#hline {{ background: {DIVIDER}; max-height: 1px; min-height: 1px; border: none; }}

    QLineEdit, QSpinBox {{
        background: #FFFFFF; border: 1px solid #DAD8D2; border-radius: 8px;
        padding: 7px 10px; selection-background-color: {ACCENT};
    }}
    QLineEdit:focus, QSpinBox:focus {{ border: 1px solid {ACCENT}; }}
    QLineEdit#search {{ padding-left: 12px; border-radius: 10px; min-width: 280px; }}
    QComboBox {{ background: #FFFFFF; border: 1px solid #DAD8D2; border-radius: 8px; padding: 6px 10px; }}
    QCheckBox {{ spacing: 8px; }}

    QPushButton {{
        background: #FFFFFF; border: 1px solid #DAD8D2; border-radius: 8px; padding: 7px 14px;
    }}
    QPushButton:hover {{ background: {BG}; }}
    QPushButton:pressed {{ background: {BORDER}; }}
    QPushButton:disabled {{ color: #B4B2AC; }}
    QPushButton#primary {{
        background: {ACCENT}; color: #FFFFFF; border: 1px solid {ACCENT}; font-weight: 600;
    }}
    QPushButton#primary:hover {{ background: {ACCENT_DARK}; border-color: {ACCENT_DARK}; }}
    QPushButton#primary:disabled {{ background: #9DBFAF; border-color: #9DBFAF; }}
    QPushButton#danger {{ background: #FBE3E1; color: #A32D2D; border: 1px solid #F3C4BF; }}
    QPushButton#danger:hover {{ background: #F7D3CF; }}
    QPushButton#link {{ background: transparent; border: none; color: {ACCENT}; padding: 2px 4px; }}
    QPushButton#link:hover {{ text-decoration: underline; }}
    QPushButton#chip {{ border-radius: 14px; padding: 5px 12px; }}
    QPushButton#chip:checked {{ background: {ACCENT}; color: #FFFFFF; border-color: {ACCENT}; }}
    QPushButton#nav {{
        text-align: left; color: {SIDEBAR_TEXT}; background: transparent; border: none;
        border-radius: 8px; padding: 9px 12px; font-size: 14px;
    }}
    QPushButton#nav:hover {{ background: {SIDEBAR_HOVER}; }}
    QPushButton#nav:checked {{ background: {SIDEBAR_ACTIVE}; color: #FFFFFF; font-weight: 600; }}
    QPushButton#update {{
        background: #2A78D6; color: #FFFFFF; border: none; font-weight: 600;
        padding: 6px 10px; border-radius: 7px; font-size: 12px;
    }}
    QPushButton#update:hover {{ background: #1F63B8; }}

    QTableWidget {{
        background: #FFFFFF; border: none; gridline-color: {DIVIDER};
        selection-background-color: #EAF3EE; selection-color: {INK};
    }}
    QTableWidget::item {{ padding: 0 10px; border: none; border-bottom: 1px solid {DIVIDER}; }}
    QTableWidget::item:selected {{
        padding: 0 10px; border: none; border-bottom: 1px solid {DIVIDER}; background: #EAF3EE; color: {INK};
    }}
    QHeaderView::section {{
        background: #FFFFFF; color: {MUTED}; font-size: 11px; font-weight: 600;
        padding: 8px 10px; border: none; border-bottom: 1px solid {BORDER};
    }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: #CFCDC7; border-radius: 3px; min-height: 30px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: #CFCDC7; border-radius: 3px; min-width: 30px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QToolTip {{ background: #FFFFFF; color: {INK}; border: 1px solid {BORDER}; padding: 6px; }}
"""


def palette():
    """A light palette, so dialogs stay readable when macOS is in dark mode."""
    pal = QPalette()
    for role, color in [(QPalette.Window, BG), (QPalette.WindowText, INK),
                        (QPalette.Base, "#FFFFFF"), (QPalette.AlternateBase, "#FAFAF8"),
                        (QPalette.Text, INK), (QPalette.Button, "#FFFFFF"),
                        (QPalette.ButtonText, INK), (QPalette.ToolTipBase, "#FFFFFF"),
                        (QPalette.ToolTipText, INK), (QPalette.Highlight, ACCENT),
                        (QPalette.HighlightedText, "#FFFFFF"), (QPalette.PlaceholderText, MUTED),
                        (QPalette.Link, ACCENT)]:
        pal.setColor(role, QColor(color))
    return pal
