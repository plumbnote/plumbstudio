"""Vector icons painted at runtime, so no binary icon assets are required."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

_SIZE = 64


def _canvas() -> QPixmap:
    pixmap = QPixmap(_SIZE, _SIZE)
    pixmap.fill(Qt.transparent)
    return pixmap


def _draw(name: str, color: str) -> QPixmap:
    pixmap = _canvas()
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if name == "brief":
        painter.drawRoundedRect(QRectF(14, 8, 36, 48), 6, 6)
        for y in (22, 32, 42):
            painter.drawLine(QPointF(23, y), QPointF(41, y))
    elif name == "drafts":
        painter.drawPolygon(
            [QPointF(12, 52), QPointF(16, 38), QPointF(42, 12),
             QPointF(52, 22), QPointF(26, 48)]
        )
        painter.drawLine(QPointF(35, 19), QPointF(45, 29))
    elif name == "schedule":
        painter.drawRoundedRect(QRectF(10, 14, 44, 40), 6, 6)
        painter.drawLine(QPointF(10, 27), QPointF(54, 27))
        for x in (22, 42):
            painter.drawLine(QPointF(x, 8), QPointF(x, 19))
        painter.drawLine(QPointF(23, 40), QPointF(29, 46))
        painter.drawLine(QPointF(29, 46), QPointF(42, 35))
    elif name == "settings":
        # Three horizontal slider tracks with knobs
        for y, knob_x in ((18, 26), (32, 42), (46, 22)):
            painter.drawLine(QPointF(12, y), QPointF(52, y))
            painter.drawEllipse(QPointF(knob_x, y), 4, 4)
    painter.end()
    return pixmap


def nav_icon(name: str, color: str) -> QIcon:
    """Sidebar icon in the theme colour, white while selected."""
    icon = QIcon()
    icon.addPixmap(_draw(name, color), QIcon.Normal)
    icon.addPixmap(_draw(name, "#ffffff"), QIcon.Selected)
    return icon


def app_icon() -> QIcon:
    """Window icon: the Plumbnote mark on its lilac tile."""
    pixmap = _canvas()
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
