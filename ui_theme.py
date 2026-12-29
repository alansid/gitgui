from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QCheckBox


class ModernCheckBox(QCheckBox):
    """QCheckBox with crisp anti-aliased rounded box and white checkmark."""

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        box_size = 17
        y = (self.height() - box_size) / 2.0
        rect = QRectF(1.0, y, box_size, box_size)

        if self.isChecked():
            p.setPen(QPen(QColor("#60a5fa"), 1.2))
            p.setBrush(QColor("#2563eb"))
            p.drawRoundedRect(rect, 4.5, 4.5)
            # Crisp white checkmark
            pen = QPen(QColor("#ffffff"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(rect.left() + 4.2, rect.top() + 8.8), QPointF(rect.left() + 7.4, rect.top() + 12.2))
            p.drawLine(QPointF(rect.left() + 7.4, rect.top() + 12.2), QPointF(rect.left() + 13.0, rect.top() + 5.2))
        else:
            border_c = QColor("#60a5fa") if self.underMouse() else QColor("#3b4968")
            p.setPen(QPen(border_c, 1.3))
            p.setBrush(QColor("#0e131e"))
            p.drawRoundedRect(rect, 4.5, 4.5)

        text = self.text()
        if text:
            p.setPen(QColor("#cbd5e1") if self.isEnabled() else QColor("#475569"))
            text_rect = QRectF(box_size + 9.0, 0, self.width() - box_size - 10.0, self.height())
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        p.end()


def enable_windows_dark_titlebar(window) -> None:
    """Enable native Windows 10/11 dark titlebar on a QWidget/QMainWindow/QDialog."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1)
        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win10 2004+ & Win11), fallback 19
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0b0e14;
    color: #e2e8f0;
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e2e8f0;
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

/* --- Left Sidebar --- */
QFrame#Sidebar {
    background-color: #111622;
    border-right: 1px solid #1e2638;
}

QFrame#RepoCard {
    background-color: #161d2e;
    border: 1px solid #243049;
    border-radius: 10px;
}

QLabel#BrandTitle {
    font-size: 17px;
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: 0.4px;
}

QLabel#BrandSub {
    font-size: 11px;
    color: #64748b;
}

QLabel#SectionCaption {
    font-size: 11px;
    font-weight: 700;
    color: #64748b;
    padding-left: 6px;
}

QPushButton#NavBtn {
    background-color: transparent;
    color: #94a3b8;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 8px;
    padding: 10px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#NavBtn:hover {
    background-color: #182135;
    color: #f1f5f9;
}

QPushButton#NavBtn[active="true"] {
    background-color: #1b2845;
    color: #60a5fa;
    border-left: 3px solid #3b82f6;
}

QPushButton#NavActionBtn {
    background-color: #161d2e;
    color: #cbd5e1;
    border: 1px solid #243049;
    border-radius: 8px;
    padding: 9px 12px;
    text-align: left;
    font-weight: 600;
}

QPushButton#NavActionBtn:hover {
    background-color: #1e2942;
    border-color: #3b82f6;
    color: #ffffff;
}

QPushButton#NavAzureBtn {
    background-color: #0c233a;
    color: #7dd3fc;
    border: 1px solid #0369a1;
    border-radius: 8px;
    padding: 9px 12px;
    text-align: left;
    font-weight: 600;
}

QPushButton#NavAzureBtn:hover {
    background-color: #0e3252;
    border-color: #38bdf8;
    color: #e0f2fe;
}

QPushButton#NavAzureBtn:disabled {
    background-color: #131926;
    border-color: #1e2638;
    color: #475569;
}

/* --- Top Header Bar --- */
QFrame#TopBar {
    background-color: #111622;
    border-bottom: 1px solid #1e2638;
}

QLabel#PageTitle {
    font-size: 16px;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#MutedLabel {
    color: #94a3b8;
    font-size: 12px;
}

QLabel#BranchBadge {
    background-color: #152238;
    border: 1px solid #2563eb;
    border-radius: 12px;
    padding: 4px 12px;
    color: #93c5fd;
    font-weight: 700;
    font-size: 12px;
}

QLabel#SyncBadge {
    background-color: #15251f;
    border: 1px solid #1f5c3e;
    border-radius: 11px;
    padding: 4px 10px;
    color: #6ee7b7;
    font-size: 12px;
    font-weight: 600;
}

QLabel#DeltaBadge {
    background-color: #161d2e;
    border: 1px solid #243049;
    border-radius: 6px;
    padding: 2px 8px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12px;
    font-weight: 600;
}

/* --- Cards & Banners --- */
QFrame#Card {
    background-color: #141a27;
    border: 1px solid #222b3e;
    border-radius: 10px;
}

QFrame#HeroCard {
    background-color: #141a27;
    border: 1px solid #243049;
    border-radius: 14px;
}

QFrame#ConflictBanner {
    background-color: #2f1d08;
    border: 1px solid #d97706;
    border-radius: 10px;
}

QFrame#DialogHeader {
    background-color: #111622;
    border-bottom: 1px solid #1e2638;
}

/* --- Buttons --- */
QPushButton {
    background-color: #1b2234;
    color: #e2e8f0;
    border: 1px solid #2b354d;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #242e45;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #151b29;
}

QPushButton:disabled {
    background-color: #121723;
    color: #475569;
    border-color: #1c2436;
}

QPushButton#GhostBtn {
    background-color: transparent;
    border: 1px solid transparent;
    color: #94a3b8;
    padding: 5px 10px;
}

QPushButton#GhostBtn:hover {
    background-color: #1b2234;
    color: #f1f5f9;
}

QPushButton#PrimaryBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b82f6, stop:1 #2563eb);
    border: 1px solid #60a5fa;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #60a5fa, stop:1 #3b82f6);
}
QPushButton#PrimaryBtn:disabled {
    background-color: #17233a;
    border-color: #1e2d4a;
    color: #475569;
}

QPushButton#SuccessBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22c55e, stop:1 #16a34a);
    border: 1px solid #4ade80;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#SuccessBtn:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4ade80, stop:1 #22c55e);
}
QPushButton#SuccessBtn:disabled {
    background-color: #12291c;
    border-color: #1a3827;
    color: #475569;
}

QPushButton#AzureBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0284c7, stop:1 #0369a1);
    border: 1px solid #38bdf8;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#AzureBtn:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0ea5e9, stop:1 #0284c7);
}

QPushButton#DangerBtn {
    background-color: #3b171b;
    border: 1px solid #b91c1c;
    color: #fca5a5;
    font-weight: 600;
}
QPushButton#DangerBtn:hover {
    background-color: #dc2626;
    border-color: #f87171;
    color: #ffffff;
}

/* --- Inputs --- */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {
    background-color: #0e131e;
    color: #f1f5f9;
    border: 1px solid #243049;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #2563eb;
}

QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {
    border-color: #3b82f6;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #141a27;
    color: #f1f5f9;
    border: 1px solid #2b354d;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #1d4ed8;
}

/* --- Dialog Tabs --- */
QTabWidget::pane {
    border: 1px solid #222b3e;
    background-color: #121723;
    border-radius: 10px;
    top: -1px;
}

QTabBar::tab {
    background-color: transparent;
    color: #94a3b8;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 9px 16px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #121723;
    color: #60a5fa;
    border: 1px solid #222b3e;
    border-bottom: 2px solid #3b82f6;
}

QTabBar::tab:hover:!selected {
    color: #e2e8f0;
    background-color: #161d2e;
}

/* --- Lists & Modern Borderless Tables --- */
QListWidget {
    background-color: #0e131e;
    color: #e2e8f0;
    border: 1px solid #222b3e;
    border-radius: 10px;
    padding: 4px;
    outline: none;
}

QListWidget::item {
    border-radius: 7px;
    margin: 2px 2px;
    padding: 2px;
}

QListWidget::item:hover {
    background-color: #182135;
}

QListWidget::item:selected {
    background-color: #1e3256;
    border: 1px solid #3b82f6;
}

QTableWidget {
    background-color: #0e131e;
    alternate-background-color: #121826;
    color: #e2e8f0;
    border: 1px solid #222b3e;
    border-radius: 10px;
    gridline-color: transparent;
    outline: none;
}

QTableWidget::item {
    padding: 6px 10px;
    border-bottom: 1px solid #182032;
}

QTableWidget::item:selected {
    background-color: #1e3256;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #141a27;
    color: #94a3b8;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #243049;
    font-weight: 700;
    font-size: 12px;
}

QSplitter::handle {
    background-color: transparent;
}

QSplitter::handle:hover {
    background-color: #3b82f6;
    border-radius: 2px;
}

QCheckBox {
    spacing: 8px;
    color: #cbd5e1;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3b4968;
    background-color: #0e131e;
}

QCheckBox::indicator:checked {
    background-color: #2563eb;
    border-color: #60a5fa;
}

QGroupBox {
    background-color: #141a27;
    border: 1px solid #222b3e;
    border-radius: 10px;
    margin-top: 12px;
    padding: 14px 12px 12px 12px;
    font-weight: 700;
    color: #cbd5e1;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QMenu {
    background-color: #161d2e;
    border: 1px solid #2b354d;
    border-radius: 8px;
    padding: 4px;
}

QMenu::item {
    padding: 7px 20px;
    border-radius: 5px;
}

QMenu::item:selected {
    background-color: #1d4ed8;
    color: #ffffff;
}

QStatusBar {
    background-color: #0f141f;
    color: #94a3b8;
    border-top: 1px solid #1e2638;
    padding: 2px 8px;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2b354d;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #475569;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #2b354d;
    min-width: 28px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover {
    background: #475569;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
"""


class DiffHighlighter(QSyntaxHighlighter):
    """Refined syntax highlighter for git diff and git show output."""

    def __init__(self, document) -> None:
        super().__init__(document)

        self.fmt_add = QTextCharFormat()
        self.fmt_add.setForeground(QColor("#86efac"))
        self.fmt_add.setBackground(QColor("#11291e"))

        self.fmt_del = QTextCharFormat()
        self.fmt_del.setForeground(QColor("#fca5a5"))
        self.fmt_del.setBackground(QColor("#2f161b"))

        self.fmt_hunk = QTextCharFormat()
        self.fmt_hunk.setForeground(QColor("#7dd3fc"))
        self.fmt_hunk.setBackground(QColor("#13233b"))
        self.fmt_hunk.setFontWeight(QFont.Weight.Bold)

        self.fmt_meta = QTextCharFormat()
        self.fmt_meta.setForeground(QColor("#c4b5fd"))
        self.fmt_meta.setFontWeight(QFont.Weight.Bold)

        self.fmt_header = QTextCharFormat()
        self.fmt_header.setForeground(QColor("#64748b"))
        self.fmt_header.setFontWeight(QFont.Weight.Bold)

        self.fmt_conflict = QTextCharFormat()
        self.fmt_conflict.setForeground(QColor("#fde047"))
        self.fmt_conflict.setBackground(QColor("#452b06"))
        self.fmt_conflict.setFontWeight(QFont.Weight.Bold)

    def highlightBlock(self, text: str) -> None:
        if not text:
            return
        if text.startswith("<<<<<<<") or text.startswith("=======") or text.startswith(">>>>>>>"):
            self.setFormat(0, len(text), self.fmt_conflict)
        elif text.startswith("@@"):
            self.setFormat(0, len(text), self.fmt_hunk)
        elif text.startswith("diff --git") or text.startswith("commit "):
            self.setFormat(0, len(text), self.fmt_meta)
        elif (
            text.strip() == "---"
            or text.startswith("--- ")
            or text.startswith("+++ ")
            or text.startswith("index ")
            or text.startswith("Author:")
            or text.startswith("Commit:")
            or text.startswith("AuthorDate:")
            or text.startswith("CommitDate:")
            or text.startswith("new file")
            or text.startswith("deleted file")
        ):
            self.setFormat(0, len(text), self.fmt_header)
        elif text.startswith("+"):
            self.setFormat(0, len(text), self.fmt_add)
        elif text.startswith("-"):
            self.setFormat(0, len(text), self.fmt_del)
