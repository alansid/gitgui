from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e6edf3;
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}

QFrame#TopBar {
    background-color: #161b22;
    border-bottom: 1px solid #30363d;
}

QFrame#ConflictBanner {
    background-color: #3d2306;
    border: 1px solid #d29922;
    border-radius: 6px;
}

QFrame#Card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
}

QLabel#TitleLabel {
    font-size: 16px;
    font-weight: 700;
    color: #f0f6fc;
}

QLabel#MutedLabel {
    color: #8b949e;
    font-size: 12px;
}

QLabel#BranchBadge {
    background-color: #1f2937;
    border: 1px solid #388bfd;
    border-radius: 12px;
    padding: 3px 12px;
    color: #79c0ff;
    font-weight: 600;
}

QLabel#SyncBadge {
    background-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 10px;
    padding: 3px 10px;
    color: #c9d1d9;
    font-size: 12px;
}

QPushButton {
    background-color: #21262d;
    color: #e6edf3;
    border: 1px solid #363b42;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #30363d;
    border-color: #8b949e;
}

QPushButton:pressed {
    background-color: #161b22;
}

QPushButton:disabled {
    background-color: #161b22;
    color: #484f58;
    border-color: #21262d;
}

QPushButton#PrimaryBtn {
    background-color: #1f6feb;
    border-color: #388bfd;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #388bfd;
}

QPushButton#SuccessBtn {
    background-color: #238636;
    border-color: #2ea043;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#SuccessBtn:hover {
    background-color: #2ea043;
}

QPushButton#AzureBtn {
    background-color: #005a9e;
    border-color: #0078d4;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#AzureBtn:hover {
    background-color: #0078d4;
}

QPushButton#WarningBtn {
    background-color: #9e6a03;
    border-color: #d29922;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#WarningBtn:hover {
    background-color: #bb8009;
}

QPushButton#DangerBtn {
    background-color: #9e2226;
    border-color: #da3633;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#DangerBtn:hover {
    background-color: #da3633;
}

QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {
    background-color: #0d1117;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #1f6feb;
}

QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {
    border-color: #58a6ff;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #161b22;
    color: #e6edf3;
    border: 1px solid #30363d;
    selection-background-color: #1f6feb;
}

QTabWidget::pane {
    border: 1px solid #30363d;
    background-color: #0d1117;
    border-radius: 6px;
    top: -1px;
}

QTabBar::tab {
    background-color: #161b22;
    color: #8b949e;
    border: 1px solid #30363d;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 8px 18px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #0d1117;
    color: #58a6ff;
    border-bottom: 2px solid #58a6ff;
}

QTabBar::tab:hover:!selected {
    color: #e6edf3;
    background-color: #21262d;
}

QListWidget, QTableWidget, QTreeWidget {
    background-color: #0d1117;
    alternate-background-color: #131820;
    color: #e6edf3;
    border: 1px solid #30363d;
    border-radius: 6px;
    gridline-color: #21262d;
    outline: none;
}

QListWidget::item, QTableWidget::item {
    padding: 4px 6px;
}

QListWidget::item:selected, QTableWidget::item:selected {
    background-color: #1f3b5c;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #161b22;
    color: #8b949e;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #21262d;
    border-bottom: 1px solid #30363d;
    font-weight: 600;
}

QSplitter::handle {
    background-color: #21262d;
}

QSplitter::handle:hover {
    background-color: #388bfd;
}

QStatusBar {
    background-color: #161b22;
    color: #8b949e;
    border-top: 1px solid #30363d;
}

QScrollBar:vertical {
    background: #0d1117;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #30363d;
    min-height: 24px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #484f58;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #0d1117;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #30363d;
    min-width: 24px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background: #484f58;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QGroupBox {
    border: 1px solid #30363d;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 10px;
    font-weight: 600;
    color: #c9d1d9;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
}
"""


class DiffHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for git diff and git show output."""

    def __init__(self, document) -> None:
        super().__init__(document)

        self.fmt_add = QTextCharFormat()
        self.fmt_add.setForeground(QColor("#7ee787"))
        self.fmt_add.setBackground(QColor("#12261e"))

        self.fmt_del = QTextCharFormat()
        self.fmt_del.setForeground(QColor("#ffa198"))
        self.fmt_del.setBackground(QColor("#2d1619"))

        self.fmt_hunk = QTextCharFormat()
        self.fmt_hunk.setForeground(QColor("#79c0ff"))
        self.fmt_hunk.setBackground(QColor("#152238"))
        self.fmt_hunk.setFontWeight(QFont.Weight.Bold)

        self.fmt_meta = QTextCharFormat()
        self.fmt_meta.setForeground(QColor("#d2a8ff"))
        self.fmt_meta.setFontWeight(QFont.Weight.Bold)

        self.fmt_header = QTextCharFormat()
        self.fmt_header.setForeground(QColor("#8b949e"))
        self.fmt_header.setFontWeight(QFont.Weight.Bold)

        self.fmt_conflict = QTextCharFormat()
        self.fmt_conflict.setForeground(QColor("#f2cc60"))
        self.fmt_conflict.setBackground(QColor("#4a3208"))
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
            text.startswith("--- ")
            or text.startswith("+++ ")
            or text.startswith("index ")
            or text.startswith("Author:")
            or text.startswith("Commit:")
            or text.startswith("AuthorDate:")
            or text.startswith("CommitDate:")
            or text.startswith("new file")
        ):
            self.setFormat(0, len(text), self.fmt_header)
        elif text.startswith("+"):
            self.setFormat(0, len(text), self.fmt_add)
        elif text.startswith("-"):
            self.setFormat(0, len(text), self.fmt_del)
