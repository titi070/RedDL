"""Thème sombre, couleurs et icônes (police d'icônes Windows)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPen, QPixmap

ACCENT = "#e53935"
ACCENT_HOVER = "#ef5350"
ACCENT_PRESSED = "#c62828"
BG = "#1c1c1c"
SURFACE = "#262626"
TOOLBAR = "#2a2a2a"
HOVER = "#303030"
BORDER = "#363636"
TEXT = "#e8e8e8"
MUTED = "#8c8c8c"
ERROR = "#ff6b6b"
SUCCESS = "#66bb6a"


class G:
    """Codes des glyphes Segoe Fluent Icons / Segoe MDL2 Assets."""
    PASTE = ""
    SETTINGS = ""
    SEARCH = ""
    SORT = ""
    CANCEL = ""
    RETRY = ""
    FOLDER = ""
    PLAY = ""
    DELETE = ""
    CHEVRON = ""
    AUDIO = ""
    VIDEO = ""
    LINK = ""
    DOWNLOAD = ""
    ERROR = ""
    CHECK = ""
    LIST = ""
    MORE = ""


_icon_family = None


def icon_family() -> str:
    global _icon_family
    if _icon_family is None:
        fams = set(QFontDatabase.families())
        _icon_family = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), "")
    return _icon_family


def icon_font(px: int = 14) -> QFont:
    f = QFont(icon_family())
    f.setPixelSize(px)
    return f


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, size, size).adjusted(size * .04, size * .04, -size * .04, -size * .04)
        p.setBrush(QColor(ACCENT))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, size * .22, size * .22)
        pen = QPen(QColor("white"), max(1.5, size * .1), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        c = size / 2
        p.drawLine(QPointF(c, size * .22), QPointF(c, size * .62))
        path = QPainterPath(QPointF(size * .32, size * .46))
        path.lineTo(c, size * .64)
        path.lineTo(size * .68, size * .46)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawLine(QPointF(size * .28, size * .78), QPointF(size * .72, size * .78))
        p.end()
        icon.addPixmap(pm)
    return icon


QSS = f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QMenuBar {{ background: {BG}; padding: 2px 4px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 4px; background: transparent; }}
QMenuBar::item:selected {{ background: {HOVER}; }}
QMenu {{ background: #2c2c2c; border: 1px solid {BORDER}; padding: 4px; border-radius: 6px; }}
QMenu::item {{ padding: 6px 28px 6px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: #3a3a3a; }}
QMenu::item:disabled {{ color: {MUTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 6px; }}
QMenu::indicator {{ width: 12px; height: 12px; left: 6px; }}
QMenu::indicator:checked {{ image: none; background: {ACCENT}; border-radius: 6px; width: 8px; height: 8px; left: 8px; }}

#toolbar {{ background: {TOOLBAR}; border-bottom: 1px solid #222; }}
#accentButton {{ background: {ACCENT}; border: none; border-radius: 4px; padding: 9px 22px;
    font-size: 13px; font-weight: 600; color: white; }}
#accentButton:hover {{ background: {ACCENT_HOVER}; }}
#accentButton:pressed {{ background: {ACCENT_PRESSED}; }}
#accentButton:disabled {{ background: #5a3434; color: #bbb; }}
#selector {{ border-radius: 4px; }}
#selector:hover {{ background: {HOVER}; }}
#selLabel {{ color: {MUTED}; }}
#muted {{ color: {MUTED}; }}
#glyphButton {{ background: transparent; border: none; border-radius: 4px; color: #bdbdbd; padding: 4px; }}
#glyphButton:hover {{ background: #3a3a3a; color: white; }}
#glyphButton:checked {{ color: {ACCENT}; }}
#glyphButton:disabled {{ color: #555; }}

#tab {{ background: transparent; border: none; border-bottom: 2px solid transparent;
    padding: 6px 2px; margin-right: 18px; color: {MUTED}; font-size: 13px; }}
#tab:hover {{ color: {TEXT}; }}
#tab:checked {{ color: white; font-weight: 600; border-bottom: 2px solid {ACCENT}; }}

#searchBox {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px 8px; }}
#searchBox:focus {{ border-color: {ACCENT}; }}

QListWidget#downloads {{ background: {SURFACE}; border: none; outline: none; border-radius: 6px; }}
QListWidget#downloads::item {{ border-bottom: 1px solid #2f2f2f; }}
QListWidget#downloads::item:hover {{ background: {HOVER}; }}
QListWidget#downloads::item:selected {{ background: #3a2a2a; }}
#rowTitle {{ color: #f2f2f2; font-size: 13px; }}
#rowMeta {{ color: {MUTED}; font-size: 12px; }}
#rowError {{ color: {ERROR}; font-size: 12px; }}

QProgressBar {{ background: #3a3a3a; border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #4a4a4a; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #5c5c5c; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}

#banner {{ background: #3a2626; border: 1px solid #5a3434; border-radius: 6px; }}
#banner QLabel {{ color: white; }}
#statusBar {{ background: {TOOLBAR}; border-top: 1px solid #222; }}

QLineEdit, QComboBox, QSpinBox {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 4px;
    padding: 5px 8px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{ background: #2c2c2c; border: 1px solid {BORDER}; selection-background-color: #3a3a3a; }}
QPushButton {{ background: #333; border: 1px solid #3d3d3d; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: #3b3b3b; }}
QPushButton:pressed {{ background: #2d2d2d; }}
QPushButton:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 3px; border: 1px solid #5a5a5a; background: {SURFACE}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QListWidget {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 4px; outline: none; }}
QListWidget::item {{ padding: 6px 8px; }}
QListWidget::item:selected {{ background: #3a2a2a; color: white; }}
QListWidget::item:hover {{ background: {HOVER}; }}
QToolTip {{ background: #2c2c2c; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 6px; margin-top: 14px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {MUTED}; }}
"""
