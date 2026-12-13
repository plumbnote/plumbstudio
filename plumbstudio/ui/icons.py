"""Icons: the shared Lucide set from plumbnote-common, plus the app's brand tile.

Two Lucide icons the shared set lacks (pen-line, calendar-check) ship in ``ui/lucide`` with the
Lucide ISC licence; they belong in plumbnote-common and can move there.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from plumbnote_common.qt import icon_pixmap as _shared_pixmap

_SIZE = 64
_LOCAL = Path(__file__).resolve().parent / "lucide"

# Sidebar page -> Lucide icon name.
NAV_ICONS = {"brief": "scroll-text", "drafts": "pen-line", "schedule": "calendar-check", "settings": "settings"}


@lru_cache(maxsize=64)
def icon_pixmap(name: str, color: str, size: int = 16, stroke: float = 1.75, dpr: float = 2.0) -> QPixmap:
    """A Lucide icon in ``color``: from ``ui/lucide`` if it is there, else from plumbnote-common."""
    path = _LOCAL / f"{name}.svg"
    if not path.is_file():
        return _shared_pixmap(name, color, size, stroke, dpr)
    from PySide6.QtSvg import QSvgRenderer

    data = path.read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(data.replace('stroke-width="2"', f'stroke-width="{stroke}"').encode()))
    px = max(1, round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def nav_icon(name: str, color: str, selected: Optional[str] = None) -> QIcon:
    """Sidebar icon for a page ("brief", "drafts", ...) in ``color``; ``selected`` while current."""
    lucide = NAV_ICONS.get(name, name)
    icon = QIcon()
    icon.addPixmap(icon_pixmap(lucide, color), QIcon.Mode.Normal)
    icon.addPixmap(icon_pixmap(lucide, selected or color), QIcon.Mode.Selected)
    return icon


def app_icon() -> QIcon:
    """Window icon: the Plumbnote mark on its lilac tile (the accent comes from this tile)."""
    pixmap = QPixmap(_SIZE, _SIZE)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#D5A8F4"))
    painter.drawRoundedRect(QRectF(0, 0, _SIZE, _SIZE), 14, 14)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#131923"), 4, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
    painter.drawPolyline(
        [QPointF(15, 44), QPointF(15, 33), QPointF(28, 20), QPointF(28, 44),
         QPointF(37, 35), QPointF(37, 20), QPointF(49, 20), QPointF(49, 44)]
    )
    painter.end()
    return QIcon(pixmap)
