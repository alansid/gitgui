from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QCheckBox


# ---------------------------------------------------------------------------
# Design Tokens (Shadcn/ui Zinc + Apple HIG Semantic Colors + WCAG AA >=4.5:1)
# Baseline spacing grid: 4px (4, 8, 12, 16, 20, 24)
# Base typography: 14px body, 12px caption, 18px page title, 24px hero title
# ---------------------------------------------------------------------------
DARK_TOKENS: dict[str, str] = {
    "mode": "dark",
    # Surfaces (Zinc neutral hierarchy)
    "bg": "#09090b",
    "sidebar": "#111114",
    "topbar": "#111114",
    "card": "#141418",
    "surface_alt": "#18181c",
    "input_bg": "#0c0c0f",
    "hover": "#202026",
    "active_bg": "#1e293b",
    "selection_bg": "#1d3557",
    # Borders & focus ring
    "border": "#27272a",
    "border_strong": "#3f3f46",
    "divider": "#1f1f23",
    "ring": "#3b82f6",
    # Text (all >= 4.5:1 WCAG AA contrast)
    "fg": "#fafafa",
    "fg_secondary": "#d4d4d8",
    "fg_muted": "#a1a1aa",
    "fg_disabled": "#52525b",
    # Semantic colors (Apple HIG Dark + Tailwind)
    "primary": "#0a84ff",
    "primary_hover": "#389bff",
    "primary_fg": "#ffffff",
    "primary_soft_bg": "#0c223d",
    "primary_soft_fg": "#7cc4ff",
    "primary_soft_border": "#1d4ed8",
    "success": "#16a34a",
    "success_hover": "#22c55e",
    "success_fg": "#ffffff",
    "success_soft_bg": "#0c2618",
    "success_soft_fg": "#86efac",
    "success_soft_border": "#15803d",
    "warning_soft_bg": "#2e1f07",
    "warning_soft_fg": "#fde047",
    "warning_soft_border": "#ca8a04",
    "danger": "#dc2626",
    "danger_hover": "#ef4444",
    "danger_fg": "#ffffff",
    "danger_soft_bg": "#2d1215",
    "danger_soft_fg": "#fca5a5",
    "danger_soft_border": "#991b1b",
    "azure": "#0284c7",
    "azure_hover": "#0ea5e9",
    "azure_soft_bg": "#0b2234",
    "azure_soft_fg": "#7dd3fc",
    "azure_soft_border": "#0369a1",
    # Icon defaults
    "icon_default": "#d4d4d8",
    "icon_muted": "#a1a1aa",
    "icon_active": "#60a5fa",
    # Diff colors
    "diff_add_fg": "#86efac",
    "diff_add_bg": "#0f291c",
    "diff_del_fg": "#fca5a5",
    "diff_del_bg": "#2f1418",
    "diff_hunk_fg": "#7dd3fc",
    "diff_hunk_bg": "#112238",
    "diff_meta_fg": "#c4b5fd",
    "diff_header_fg": "#a1a1aa",
    "diff_conflict_fg": "#fde047",
    "diff_conflict_bg": "#452b06",
    # Table accents
    "hash_fg": "#c4b5fd",
    "ref_fg": "#4ade80",
    "graph_fg": "#38bdf8",
    "remote_fg": "#7dd3fc",
}

LIGHT_TOKENS: dict[str, str] = {
    "mode": "light",
    # Surfaces (Shadcn/ui crisp white & Zinc-50/100)
    "bg": "#f8f9fb",
    "sidebar": "#ffffff",
    "topbar": "#ffffff",
    "card": "#ffffff",
    "surface_alt": "#f4f4f5",
    "input_bg": "#ffffff",
    "hover": "#f4f4f5",
    "active_bg": "#eff6ff",
    "selection_bg": "#dbeafe",
    # Borders & focus ring
    "border": "#e4e4e7",
    "border_strong": "#d4d4d8",
    "divider": "#f1f1f4",
    "ring": "#007aff",
    # Text (strict WCAG AA >= 4.5:1)
    "fg": "#09090b",
    "fg_secondary": "#27272a",
    "fg_muted": "#52525b",
    "fg_disabled": "#a1a1aa",
    # Semantic colors (Apple HIG Light + Tailwind)
    "primary": "#007aff",
    "primary_hover": "#0066d6",
    "primary_fg": "#ffffff",
    "primary_soft_bg": "#eff6ff",
    "primary_soft_fg": "#1d4ed8",
    "primary_soft_border": "#bfdbfe",
    "success": "#16a34a",
    "success_hover": "#15803d",
    "success_fg": "#ffffff",
    "success_soft_bg": "#f0fdf4",
    "success_soft_fg": "#15803d",
    "success_soft_border": "#bbf7d0",
    "warning_soft_bg": "#fffbeb",
    "warning_soft_fg": "#92400e",
    "warning_soft_border": "#fcd34d",
    "danger": "#dc2626",
    "danger_hover": "#b91c1c",
    "danger_fg": "#ffffff",
    "danger_soft_bg": "#fef2f2",
    "danger_soft_fg": "#b91c1c",
    "danger_soft_border": "#fecaca",
    "azure": "#0284c7",
    "azure_hover": "#0369a1",
    "azure_soft_bg": "#f0f9ff",
    "azure_soft_fg": "#0369a1",
    "azure_soft_border": "#bae6fd",
    # Icon defaults
    "icon_default": "#27272a",
    "icon_muted": "#52525b",
    "icon_active": "#007aff",
    # Diff colors (GitHub Light high clarity)
    "diff_add_fg": "#14532d",
    "diff_add_bg": "#dcfce7",
    "diff_del_fg": "#7f1d1d",
    "diff_del_bg": "#fee2e2",
    "diff_hunk_fg": "#1e40af",
    "diff_hunk_bg": "#dbeafe",
    "diff_meta_fg": "#6d28d9",
    "diff_header_fg": "#52525b",
    "diff_conflict_fg": "#78350f",
    "diff_conflict_bg": "#fef08a",
    # Table accents
    "hash_fg": "#6d28d9",
    "ref_fg": "#15803d",
    "graph_fg": "#0284c7",
    "remote_fg": "#0369a1",
}


def get_tokens(theme: str = "dark") -> dict[str, str]:
    return LIGHT_TOKENS if theme == "light" else DARK_TOKENS


def get_status_badge_styles(theme: str = "dark") -> dict[str, tuple[str, str, str]]:
    if theme == "light":
        return {
            "衝突": ("#92400e", "#fef3c7", "#f59e0b"),
            "修改": ("#92400e", "#fffbeb", "#fcd34d"),
            "新增": ("#166534", "#dcfce7", "#86efac"),
            "未追蹤": ("#15803d", "#f0fdf4", "#86efac"),
            "刪除": ("#991b1b", "#fee2e2", "#fca5a5"),
            "改名": ("#1e40af", "#dbeafe", "#93c5fd"),
        }
    return {
        "衝突": ("#fde047", "#452b06", "#ca8a04"),
        "修改": ("#fcd34d", "#332408", "#a16207"),
        "新增": ("#86efac", "#0d291a", "#15803d"),
        "未追蹤": ("#4ade80", "#0c2518", "#16a34a"),
        "刪除": ("#fca5a5", "#351418", "#b91c1c"),
        "改名": ("#93c5fd", "#112442", "#2563eb"),
    }


def enable_windows_titlebar_theme(window, dark: bool = True) -> None:
    """Sync native Windows 10/11 titlebar with current dark/light theme."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(window.winId())
        value = ctypes.c_int(1 if dark else 0)
        dwmapi = ctypes.windll.dwmapi
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def enable_windows_dark_titlebar(window) -> None:
    enable_windows_titlebar_theme(window, dark=True)


class ModernCheckBox(QCheckBox):
    """Token-aware QCheckBox with crisp anti-aliased rounded box and white checkmark."""

    def __init__(self, text: str = "", parent=None, theme: str = "dark") -> None:
        super().__init__(text, parent)
        self._theme = theme

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        t = get_tokens(self._theme)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        box_size = 18
        y = (self.height() - box_size) / 2.0
        rect = QRectF(1.0, y, box_size, box_size)

        if self.isChecked():
            p.setPen(QPen(QColor(t["primary"]), 1.2))
            p.setBrush(QColor(t["primary"]))
            p.drawRoundedRect(rect, 5.0, 5.0)
            pen = QPen(QColor("#ffffff"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(rect.left() + 4.4, rect.top() + 9.2), QPointF(rect.left() + 7.8, rect.top() + 12.6))
            p.drawLine(QPointF(rect.left() + 7.8, rect.top() + 12.6), QPointF(rect.left() + 13.6, rect.top() + 5.4))
        else:
            border_c = QColor(t["ring"]) if self.underMouse() else QColor(t["border_strong"])
            p.setPen(QPen(border_c, 1.3))
            p.setBrush(QColor(t["input_bg"]))
            p.drawRoundedRect(rect, 5.0, 5.0)

        text = self.text()
        if text:
            p.setPen(QColor(t["fg_secondary"]) if self.isEnabled() else QColor(t["fg_disabled"]))
            text_rect = QRectF(box_size + 10.0, 0, self.width() - box_size - 12.0, self.height())
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        p.end()


def build_stylesheet(theme: str = "dark") -> str:
    t = get_tokens(theme)
    return f"""
QMainWindow, QDialog {{
    background-color: {t["bg"]};
    color: {t["fg"]};
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 14px;
}}

QWidget {{
    color: {t["fg"]};
    font-family: "Microsoft JhengHei UI", "Segoe UI", sans-serif;
    font-size: 14px;
}}

/* --- Left Sidebar --- */
QFrame#Sidebar {{
    background-color: {t["sidebar"]};
    border-right: 1px solid {t["border"]};
}}

QFrame#RepoCard {{
    background-color: {t["surface_alt"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QLabel#BrandTitle {{
    font-size: 18px;
    font-weight: 700;
    color: {t["fg"]};
}}

QLabel#BrandSub {{
    font-size: 12px;
    color: {t["fg_muted"]};
}}

QLabel#SectionCaption {{
    font-size: 11px;
    font-weight: 700;
    color: {t["fg_muted"]};
    padding-left: 8px;
}}

QPushButton#NavBtn {{
    background-color: transparent;
    color: {t["fg_muted"]};
    border: none;
    border-left: 3px solid transparent;
    border-radius: 8px;
    padding: 10px 12px;
    text-align: left;
    font-size: 14px;
    font-weight: 600;
}}

QPushButton#NavBtn:hover {{
    background-color: {t["hover"]};
    color: {t["fg"]};
}}

QPushButton#NavBtn[active="true"] {{
    background-color: {t["active_bg"]};
    color: {t["primary"]};
    border-left: 3px solid {t["primary"]};
}}

QPushButton#NavActionBtn {{
    background-color: {t["surface_alt"]};
    color: {t["fg_secondary"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 9px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#NavActionBtn:hover {{
    background-color: {t["hover"]};
    border-color: {t["ring"]};
    color: {t["fg"]};
}}

QPushButton#NavAzureBtn {{
    background-color: {t["azure_soft_bg"]};
    color: {t["azure_soft_fg"]};
    border: 1px solid {t["azure_soft_border"]};
    border-radius: 8px;
    padding: 9px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#NavAzureBtn:hover {{
    background-color: {t["azure"]};
    border-color: {t["azure"]};
    color: #ffffff;
}}

QPushButton#NavAzureBtn:disabled {{
    background-color: {t["surface_alt"]};
    border-color: {t["border"]};
    color: {t["fg_disabled"]};
}}

/* --- Top Bar --- */
QFrame#TopBar {{
    background-color: {t["topbar"]};
    border-bottom: 1px solid {t["border"]};
}}

QLabel#PageTitle {{
    font-size: 18px;
    font-weight: 700;
    color: {t["fg"]};
}}

QLabel#CardTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {t["fg"]};
}}

QLabel#MutedLabel {{
    color: {t["fg_muted"]};
    font-size: 12px;
}}

QLabel#BranchBadge {{
    background-color: {t["primary_soft_bg"]};
    border: 1px solid {t["primary_soft_border"]};
    border-radius: 8px;
    padding: 5px 10px;
    color: {t["primary_soft_fg"]};
    font-weight: 700;
    font-size: 12px;
}}

QLabel#SyncBadge {{
    background-color: {t["success_soft_bg"]};
    border: 1px solid {t["success_soft_border"]};
    border-radius: 8px;
    padding: 4px 10px;
    color: {t["success_soft_fg"]};
    font-size: 12px;
    font-weight: 600;
}}

QLabel#DeltaBadge {{
    background-color: {t["surface_alt"]};
    border: 1px solid {t["border"]};
    border-radius: 6px;
    padding: 3px 8px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12px;
    font-weight: 700;
}}

/* --- Cards & Banners --- */
QFrame#Card {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    border-radius: 12px;
}}

QFrame#HeroCard {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    border-radius: 16px;
}}

QFrame#ConflictBanner {{
    background-color: {t["warning_soft_bg"]};
    border: 1px solid {t["warning_soft_border"]};
    border-radius: 10px;
}}

QFrame#DialogHeader {{
    background-color: {t["topbar"]};
    border-bottom: 1px solid {t["border"]};
}}

/* --- Buttons (Shadcn/ui Variant Hierarchy: Secondary/Outline, Primary, Success, Ghost, Destructive) --- */
QPushButton {{
    background-color: {t["card"]};
    color: {t["fg"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {t["hover"]};
    border-color: {t["fg_muted"]};
}}

QPushButton:pressed {{
    background-color: {t["surface_alt"]};
}}

QPushButton:disabled {{
    background-color: {t["surface_alt"]};
    color: {t["fg_disabled"]};
    border-color: {t["border"]};
}}

QPushButton#GhostBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {t["fg_muted"]};
    padding: 6px 10px;
}}

QPushButton#GhostBtn:hover {{
    background-color: {t["hover"]};
    color: {t["fg"]};
}}

QPushButton#PrimaryBtn {{
    background-color: {t["primary"]};
    border: 1px solid {t["primary"]};
    color: {t["primary_fg"]};
    font-weight: 700;
}}
QPushButton#PrimaryBtn:hover {{
    background-color: {t["primary_hover"]};
    border-color: {t["primary_hover"]};
}}
QPushButton#PrimaryBtn:disabled {{
    background-color: {t["surface_alt"]};
    border-color: {t["border"]};
    color: {t["fg_disabled"]};
}}

QPushButton#SuccessBtn {{
    background-color: {t["success"]};
    border: 1px solid {t["success"]};
    color: {t["success_fg"]};
    font-weight: 700;
}}
QPushButton#SuccessBtn:hover {{
    background-color: {t["success_hover"]};
    border-color: {t["success_hover"]};
}}
QPushButton#SuccessBtn:disabled {{
    background-color: {t["surface_alt"]};
    border-color: {t["border"]};
    color: {t["fg_disabled"]};
}}

QPushButton#AzureBtn {{
    background-color: {t["azure"]};
    border: 1px solid {t["azure"]};
    color: #ffffff;
    font-weight: 700;
}}
QPushButton#AzureBtn:hover {{
    background-color: {t["azure_hover"]};
    border-color: {t["azure_hover"]};
}}

QPushButton#DangerBtn {{
    background-color: {t["danger_soft_bg"]};
    border: 1px solid {t["danger_soft_border"]};
    color: {t["danger_soft_fg"]};
    font-weight: 600;
}}
QPushButton#DangerBtn:hover {{
    background-color: {t["danger"]};
    border-color: {t["danger"]};
    color: {t["danger_fg"]};
}}

/* --- Inputs with Shadcn Focus Ring --- */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {{
    background-color: {t["input_bg"]};
    color: {t["fg"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 13px;
    selection-background-color: {t["primary"]};
    selection-color: #ffffff;
}}

QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {{
    border: 1.5px solid {t["ring"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {t["card"]};
    color: {t["fg"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["fg"]};
}}

/* --- Dialog Tabs --- */
QTabWidget::pane {{
    border: 1px solid {t["border"]};
    background-color: {t["card"]};
    border-radius: 10px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {t["fg_muted"]};
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 10px 16px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: {t["card"]};
    color: {t["primary"]};
    border: 1px solid {t["border"]};
    border-bottom: 2px solid {t["primary"]};
}}

QTabBar::tab:hover:!selected {{
    color: {t["fg"]};
    background-color: {t["hover"]};
}}

/* --- Lists & Clean Tables --- */
QListWidget {{
    background-color: {t["input_bg"]};
    color: {t["fg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    padding: 4px;
    outline: none;
}}

QListWidget::item {{
    border-radius: 8px;
    margin: 2px 2px;
    padding: 2px;
}}

QListWidget::item:hover {{
    background-color: {t["hover"]};
}}

QListWidget::item:selected {{
    background-color: {t["selection_bg"]};
    border: 1px solid {t["ring"]};
}}

QTableWidget {{
    background-color: {t["input_bg"]};
    alternate-background-color: {t["surface_alt"]};
    color: {t["fg"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    gridline-color: transparent;
    outline: none;
    font-size: 13px;
}}

QTableWidget::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {t["divider"]};
}}

QTableWidget::item:selected {{
    background-color: {t["selection_bg"]};
    color: {t["fg"]};
}}

QHeaderView::section {{
    background-color: {t["surface_alt"]};
    color: {t["fg_muted"]};
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {t["border"]};
    font-weight: 700;
    font-size: 12px;
}}

QSplitter::handle {{
    background-color: transparent;
}}

QSplitter::handle:hover {{
    background-color: {t["ring"]};
    border-radius: 2px;
}}

QGroupBox {{
    background-color: {t["surface_alt"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
    margin-top: 12px;
    padding: 16px 12px 12px 12px;
    font-weight: 700;
    color: {t["fg"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}}

QMenu {{
    background-color: {t["card"]};
    border: 1px solid {t["border_strong"]};
    border-radius: 8px;
    padding: 4px;
}}

QMenu::item {{
    padding: 7px 20px;
    border-radius: 6px;
    color: {t["fg"]};
}}

QMenu::item:selected {{
    background-color: {t["primary"]};
    color: #ffffff;
}}

QStatusBar {{
    background-color: {t["topbar"]};
    color: {t["fg_muted"]};
    border-top: 1px solid {t["border"]};
    padding: 4px 12px;
    font-size: 12px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {t["border_strong"]};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t["fg_muted"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t["border_strong"]};
    min-width: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {t["fg_muted"]};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
"""


APP_STYLESHEET = build_stylesheet("dark")


class DiffHighlighter(QSyntaxHighlighter):
    """Theme-aware syntax highlighter for git diff and git show output."""

    def __init__(self, document, theme: str = "dark") -> None:
        super().__init__(document)
        self.apply_theme(theme)

    def apply_theme(self, theme: str) -> None:
        t = get_tokens(theme)

        self.fmt_add = QTextCharFormat()
        self.fmt_add.setForeground(QColor(t["diff_add_fg"]))
        self.fmt_add.setBackground(QColor(t["diff_add_bg"]))

        self.fmt_del = QTextCharFormat()
        self.fmt_del.setForeground(QColor(t["diff_del_fg"]))
        self.fmt_del.setBackground(QColor(t["diff_del_bg"]))

        self.fmt_hunk = QTextCharFormat()
        self.fmt_hunk.setForeground(QColor(t["diff_hunk_fg"]))
        self.fmt_hunk.setBackground(QColor(t["diff_hunk_bg"]))
        self.fmt_hunk.setFontWeight(QFont.Weight.Bold)

        self.fmt_meta = QTextCharFormat()
        self.fmt_meta.setForeground(QColor(t["diff_meta_fg"]))
        self.fmt_meta.setFontWeight(QFont.Weight.Bold)

        self.fmt_header = QTextCharFormat()
        self.fmt_header.setForeground(QColor(t["diff_header_fg"]))
        self.fmt_header.setFontWeight(QFont.Weight.Bold)

        self.fmt_conflict = QTextCharFormat()
        self.fmt_conflict.setForeground(QColor(t["diff_conflict_fg"]))
        self.fmt_conflict.setBackground(QColor(t["diff_conflict_bg"]))
        self.fmt_conflict.setFontWeight(QFont.Weight.Bold)

        self.rehighlight()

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
