"""Theme, Farbkonstanten und UI-Helper für VidFlow (GitHub-Dark-Stil)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

DARK_QSS = """
QMainWindow, QWidget {
    background-color: #0d1117;
    color: #c9d1d9;
    font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
}
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
}
QFrame#HeaderBar {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
}
QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #f0f6fc;
}
QLabel#ToolPill {
    background-color: #0f1e30;
    color: #58a6ff;
    border: 1px solid #1f6feb;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#ToolPill[allOk="true"] {
    background-color: #0e2416;
    color: #3fb950;
    border: 1px solid #2ea043;
}
QGroupBox {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 14px;
    font-weight: 600;
    color: #f0f6fc;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #58a6ff;
}
QTableWidget, QListWidget, QPlainTextEdit {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    gridline-color: #21262d;
    selection-background-color: #1f6feb;
    selection-color: #ffffff;
}
QTableWidget[dragActive="true"] {
    border: 2px dashed #58a6ff;
    background-color: #0f1e30;
}
QHeaderView::section {
    background-color: #161b22;
    color: #8b949e;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #30363d;
    font-weight: 600;
}
QListWidget::item {
    padding: 8px 10px;
    margin: 2px 4px;
    border-radius: 5px;
    border: 1px solid transparent;
}
QListWidget::item:selected {
    background-color: #1f6feb;
    color: #ffffff;
}
QListWidget::item:hover:!selected {
    background-color: #21262d;
}
QLineEdit, QComboBox {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 8px;
    color: #f0f6fc;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #58a6ff;
}
QPushButton {
    background-color: #21262d;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #30363d;
    border-color: #8b949e;
}
QPushButton#PrimaryBtn {
    background-color: #238636;
    color: #ffffff;
    border: 1px solid #2ea043;
}
QPushButton#PrimaryBtn:hover {
    background-color: #2ea043;
}
QPushButton#PrimaryBtn:disabled {
    background-color: #161b22;
    color: #8b949e;
    border-color: #30363d;
}
QProgressBar {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    text-align: center;
    color: #f0f6fc;
    height: 22px;
}
QProgressBar::chunk {
    background-color: #1f6feb;
    border-radius: 5px;
}
QFrame#DiagnosisCard {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 8px 10px;
}
QSplitter::handle {
    background-color: #21262d;
}
QPlainTextEdit {
    font-family: "Consolas", "JetBrains Mono", "Fira Code", monospace;
    font-size: 12px;
}
"""


def make_badge(text: str, fg_color: str, bg_color: str) -> QLabel:
    """Erstellt ein abgerundetes Farb-Badge für HDR-/DV-Formate."""
    lbl = QLabel(text)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setStyleSheet(
        f"background-color: {bg_color}; color: {fg_color}; "
        f"border: 1px solid {fg_color}; border-radius: 10px; "
        f"padding: 2px 10px; margin: 3px 6px; font-weight: 600; font-size: 12px;"
    )
    return lbl