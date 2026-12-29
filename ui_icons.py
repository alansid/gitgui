from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def make_app_logo_pixmap(size: int = 64) -> QPixmap:
    """Draw a crisp modern gradient Git-branch app logo."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded square gradient background
    rect = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#3b82f6"))
    grad.setColorAt(0.55, QColor("#2563eb"))
    grad.setColorAt(1.0, QColor("#06b6d4"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(rect, size * 0.24, size * 0.24)

    # Subtle inner highlight border
    p.setPen(QPen(QColor(255, 255, 255, 45), max(1.0, size * 0.025)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), size * 0.23, size * 0.23)

    # Stylized white Git branch glyph
    stroke = max(2.0, size * 0.085)
    pen = QPen(QColor("#ffffff"), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    x1 = size * 0.34
    x2 = size * 0.67
    y_top = size * 0.27
    y_mid = size * 0.50
    y_bot = size * 0.73

    # Trunk vertical line
    p.drawLine(QPointF(x1, y_top), QPointF(x1, y_bot))

    # Curved branch line from x2/y_top down into trunk
    branch = QPainterPath()
    branch.moveTo(x2, y_top + size * 0.04)
    branch.cubicTo(x2, y_mid + size * 0.08, x1, y_mid, x1, y_bot - size * 0.08)
    p.drawPath(branch)

    # Nodes
    node_r = size * 0.085
    p.setBrush(QColor("#ffffff"))
    p.setPen(QPen(QColor("#1d4ed8"), max(1.2, size * 0.03)))
    for cx, cy in ((x1, y_top), (x1, y_bot), (x2, y_top + size * 0.04)):
        p.drawEllipse(QPointF(cx, cy), node_r, node_r)

    p.end()
    return pm


def make_app_icon() -> QIcon:
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(make_app_logo_pixmap(sz))
    return icon


def make_icon(name: str, color: str = "#cbd5e1", size: int = 18) -> QIcon:
    """Create crisp Lucide-style stroked vector icons using QPainter (zero external deps)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    s = float(size)
    u = s / 24.0
    pen = QPen(QColor(color), max(1.4, 1.9 * u), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def pt(x: float, y: float) -> QPointF:
        return QPointF(x * u, y * u)

    if name == "changes":
        # File diff icon
        p.drawRoundedRect(QRectF(4 * u, 3 * u, 16 * u, 18 * u), 2.5 * u, 2.5 * u)
        p.drawLine(pt(8, 9), pt(16, 9))
        p.drawLine(pt(12, 6), pt(12, 12))
        p.drawLine(pt(8, 16), pt(16, 16))
    elif name == "branch":
        # Git branch icon
        p.drawLine(pt(6, 5), pt(6, 19))
        path = QPainterPath()
        path.moveTo(pt(18, 8))
        path.cubicTo(pt(18, 14), pt(6, 12), pt(6, 17))
        p.drawPath(path)
        p.drawEllipse(pt(6, 5), 2.3 * u, 2.3 * u)
        p.drawEllipse(pt(6, 19), 2.3 * u, 2.3 * u)
        p.drawEllipse(pt(18, 6.5), 2.3 * u, 2.3 * u)
    elif name == "merge":
        # Git merge icon
        p.drawLine(pt(6, 5), pt(6, 19))
        path = QPainterPath()
        path.moveTo(pt(6, 7.5))
        path.cubicTo(pt(6, 13), pt(18, 12), pt(18, 17))
        p.drawPath(path)
        p.drawEllipse(pt(6, 5), 2.2 * u, 2.2 * u)
        p.drawEllipse(pt(6, 19), 2.2 * u, 2.2 * u)
        p.drawEllipse(pt(18, 18.5), 2.2 * u, 2.2 * u)
    elif name == "history":
        # Clock / commit history icon
        p.drawArc(QRectF(4 * u, 4 * u, 16 * u, 16 * u), 0, 360 * 16)
        p.drawLine(pt(12, 7.5), pt(12, 12.2))
        p.drawLine(pt(12, 12.2), pt(15.8, 14.5))
    elif name == "pull":
        # Download / arrow down to tray
        p.drawLine(pt(12, 4), pt(12, 15.5))
        p.drawLine(pt(7.5, 11.2), pt(12, 15.8))
        p.drawLine(pt(16.5, 11.2), pt(12, 15.8))
        p.drawLine(pt(5, 19.5), pt(19, 19.5))
    elif name == "push":
        # Upload / arrow up from tray
        p.drawLine(pt(12, 16), pt(12, 4.5))
        p.drawLine(pt(7.5, 9), pt(12, 4.2))
        p.drawLine(pt(16.5, 9), pt(12, 4.2))
        p.drawLine(pt(5, 19.5), pt(19, 19.5))
    elif name == "cloud":
        # Cloud / Azure sync icon
        path = QPainterPath()
        path.moveTo(pt(7, 18))
        path.lineTo(pt(17.5, 18))
        path.cubicTo(pt(21, 18), pt(21.5, 12.5), pt(18, 11.5))
        path.cubicTo(pt(18, 6.5), pt(11, 5), pt(9.2, 9.2))
        path.cubicTo(pt(4.5, 9.2), pt(3.5, 18), pt(7, 18))
        p.drawPath(path)
    elif name == "wizard":
        # Compass / setup wizard icon
        p.drawEllipse(QRectF(3.5 * u, 3.5 * u, 17 * u, 17 * u))
        poly = QPainterPath()
        poly.moveTo(pt(15.5, 8.5))
        poly.lineTo(pt(13.2, 13.2))
        poly.lineTo(pt(8.5, 15.5))
        poly.lineTo(pt(10.8, 10.8))
        poly.closeSubpath()
        p.drawPath(poly)
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(pt(3.5, 6.5))
        path.lineTo(pt(9.5, 6.5))
        path.lineTo(pt(11.5, 8.8))
        path.lineTo(pt(20.5, 8.8))
        path.lineTo(pt(20.5, 18.5))
        path.lineTo(pt(3.5, 18.5))
        path.closeSubpath()
        p.drawPath(path)
    elif name == "refresh":
        p.drawArc(QRectF(4.5 * u, 4.5 * u, 15 * u, 15 * u), 35 * 16, 285 * 16)
        p.drawLine(pt(18.5, 4.8), pt(18.8, 9.2))
        p.drawLine(pt(14.5, 8.8), pt(18.8, 9.2))
    elif name == "terminal":
        p.drawRoundedRect(QRectF(3.5 * u, 4.5 * u, 17 * u, 15 * u), 2.5 * u, 2.5 * u)
        p.drawLine(pt(7.5, 9.5), pt(10.8, 12.2))
        p.drawLine(pt(7.5, 15), pt(10.8, 12.2))
        p.drawLine(pt(13, 15), pt(16.8, 15))
    elif name == "plus":
        p.drawLine(pt(12, 5), pt(12, 19))
        p.drawLine(pt(5, 12), pt(19, 12))
    elif name == "check":
        p.drawLine(pt(5, 12.5), pt(10, 17.5))
        p.drawLine(pt(10, 17.5), pt(19.5, 6.5))
    elif name == "stash":
        p.drawRoundedRect(QRectF(4 * u, 6 * u, 16 * u, 13 * u), 2 * u, 2 * u)
        p.drawLine(pt(4, 10.5), pt(20, 10.5))
        p.drawLine(pt(9.5, 14.2), pt(14.5, 14.2))
    elif name == "edit":
        p.drawLine(pt(15.5, 4.5), pt(19.5, 8.5))
        path = QPainterPath()
        path.moveTo(pt(5, 19))
        path.lineTo(pt(6.5, 14.2))
        path.lineTo(pt(15.5, 5.2))
        path.lineTo(pt(18.8, 8.5))
        path.lineTo(pt(9.8, 17.5))
        path.closeSubpath()
        p.drawPath(path)
    elif name == "undo":
        p.drawLine(pt(8.5, 8), pt(4.5, 11.5))
        p.drawLine(pt(8.5, 15), pt(4.5, 11.5))
        path = QPainterPath()
        path.moveTo(pt(5, 11.5))
        path.lineTo(pt(14.5, 11.5))
        path.cubicTo(pt(20, 11.5), pt(20, 19), pt(14.5, 19))
        path.lineTo(pt(9.5, 19))
        p.drawPath(path)
    elif name == "trash":
        p.drawLine(pt(4.5, 6.5), pt(19.5, 6.5))
        p.drawLine(pt(9.5, 4), pt(14.5, 4))
        p.drawLine(pt(6.5, 6.5), pt(7.5, 19.5))
        p.drawLine(pt(17.5, 6.5), pt(16.5, 19.5))
        p.drawLine(pt(7.5, 19.5), pt(16.5, 19.5))
    elif name == "search":
        p.drawEllipse(QRectF(4.5 * u, 4.5 * u, 11.5 * u, 11.5 * u))
        p.drawLine(pt(14.5, 14.5), pt(19.5, 19.5))
    elif name == "sun":
        p.drawEllipse(pt(12, 12), 4.0 * u, 4.0 * u)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)):
            p.drawLine(pt(12 + dx * 6.8, 12 + dy * 6.8), pt(12 + dx * 9.2, 12 + dy * 9.2))
    elif name == "moon":
        path = QPainterPath()
        path.moveTo(pt(19, 13.5))
        path.cubicTo(pt(17.2, 17.8), pt(11.5, 19.5), pt(7.5, 16.5))
        path.cubicTo(pt(4.0, 13.8), pt(4.2, 7.8), pt(8.5, 5.5))
        path.cubicTo(pt(9.2, 5.1), pt(10.0, 4.9), pt(10.8, 4.8))
        path.cubicTo(pt(9.2, 8.2), pt(10.5, 12.2), pt(13.8, 13.8))
        path.cubicTo(pt(15.5, 14.6), pt(17.4, 14.4), pt(19, 13.5))
        p.drawPath(path)

    p.end()
    return QIcon(pm)


def save_windows_ico(ico_path: str | Path) -> Path:
    """Export the vector app logo as a multi-resolution Windows .ico file."""
    target = Path(ico_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Use QImage/QPixmap rendered at 256px and save via Pillow if available, else Qt ICO
    pm256 = make_app_logo_pixmap(256)
    tmp_png = target.with_suffix(".png")
    pm256.save(str(tmp_png), "PNG")
    try:
        from PIL import Image

        img = Image.open(tmp_png)
        img.save(str(target), format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    except Exception:
        pm256.save(str(target), "ICO")
    finally:
        if tmp_png.exists():
            os.remove(tmp_png)
    return target
