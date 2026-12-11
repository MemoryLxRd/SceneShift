# -*- coding: utf-8 -*-
"""
Векторная отрисовка всех иконок (QPainter) без использования системных эмодзи.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap)


def _new_pixmap(size: int, scale: int = 2) -> tuple[QPixmap, QPainter]:
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    return pm, p


def draw_vector(name: str, color: str | QColor, size: int = 20) -> QPixmap:
    """Нарисовать чёткую векторную иконку размера size×size в цвете color."""
    pm, p = _new_pixmap(size)
    c = QColor(color)
    s = size / 24.0
    stroke = max(1.9, 2.2 * s) if size <= 24 else max(1.9, 1.85 * s)
    pen = QPen(c, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if name == "monitor":
        p.drawRoundedRect(QRectF(2.5 * s, 3.5 * s, 19 * s, 13 * s), 2.2 * s, 2.2 * s)
        p.drawLine(QPointF(12 * s, 16.5 * s), QPointF(12 * s, 20 * s))
        p.drawLine(QPointF(7.5 * s, 20 * s), QPointF(16.5 * s, 20 * s))

    elif name == "tv":
        p.drawRoundedRect(QRectF(2 * s, 4.5 * s, 20 * s, 13 * s), 2 * s, 2 * s)
        p.drawLine(QPointF(8 * s, 20 * s), QPointF(16 * s, 20 * s))
        p.drawLine(QPointF(9.5 * s, 17.5 * s), QPointF(8.5 * s, 20 * s))
        p.drawLine(QPointF(14.5 * s, 17.5 * s), QPointF(15.5 * s, 20 * s))

    elif name == "soundbar":
        p.drawRoundedRect(QRectF(2 * s, 8 * s, 20 * s, 8 * s), 3.5 * s, 3.5 * s)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        for x in (6.5, 10.2, 13.8, 17.5):
            p.drawEllipse(QPointF(x * s, 12 * s), 1.3 * s, 1.3 * s)

    elif name == "headphones":
        p.drawArc(QRectF(4 * s, 4 * s, 16 * s, 16 * s), 0, 180 * 16)
        p.drawRoundedRect(QRectF(3.5 * s, 12.5 * s, 3.8 * s, 6.5 * s), 1.6 * s, 1.6 * s)
        p.drawRoundedRect(QRectF(16.7 * s, 12.5 * s, 3.8 * s, 6.5 * s), 1.6 * s, 1.6 * s)

    elif name == "airpods":
        # Два аккуратных вкладыша с ножками
        p.drawEllipse(QRectF(4 * s, 5 * s, 6 * s, 5.5 * s))
        p.drawLine(QPointF(8.5 * s, 10 * s), QPointF(8.5 * s, 19 * s))
        p.drawEllipse(QRectF(14 * s, 5 * s, 6 * s, 5.5 * s))
        p.drawLine(QPointF(15.5 * s, 10 * s), QPointF(15.5 * s, 19 * s))

    elif name == "tiles":
        r = 1.6 * s
        p.drawRoundedRect(QRectF(3.5 * s, 3.5 * s, 7.2 * s, 7.2 * s), r, r)
        p.drawRoundedRect(QRectF(13.3 * s, 3.5 * s, 7.2 * s, 7.2 * s), r, r)
        p.drawRoundedRect(QRectF(3.5 * s, 13.3 * s, 7.2 * s, 7.2 * s), r, r)
        p.drawRoundedRect(QRectF(13.3 * s, 13.3 * s, 7.2 * s, 7.2 * s), r, r)

    elif name == "devices":
        # Три вертикальных ползунка (аудио/устройства)
        for x, y_dot in ((6.0, 9.0), (12.0, 15.0), (18.0, 8.0)):
            p.drawLine(QPointF(x * s, 4 * s), QPointF(x * s, (y_dot - 2) * s))
            p.drawLine(QPointF(x * s, (y_dot + 2) * s), QPointF(x * s, 20 * s))
            p.drawEllipse(QPointF(x * s, y_dot * s), 2 * s, 2 * s)

    elif name == "hotkeys":
        p.drawRoundedRect(QRectF(2.5 * s, 5.5 * s, 19 * s, 13 * s), 2.5 * s, 2.5 * s)
        for x in (6.5, 10.2, 13.8, 17.5):
            p.drawLine(QPointF(x * s, 9.5 * s), QPointF((x + 0.3) * s, 9.5 * s))
        p.drawLine(QPointF(7 * s, 14.5 * s), QPointF(17 * s, 14.5 * s))

    elif name == "settings":
        p.drawEllipse(QPointF(12 * s, 12 * s), 3.3 * s, 3.3 * s)
        p.drawEllipse(QPointF(12 * s, 12 * s), 7.5 * s, 7.5 * s)
        # 4 выступа шестерёнки
        for dx, dy in ((0, -9.2), (0, 9.2), (-9.2, 0), (9.2, 0)):
            p.drawLine(QPointF((12 + dx * 0.8) * s, (12 + dy * 0.8) * s),
                       QPointF((12 + dx) * s, (12 + dy) * s))

    elif name == "theme":
        # Полумесяц + звезда
        path = QPainterPath()
        path.moveTo(15.5 * s, 4.5 * s)
        path.cubicTo(9.5 * s, 4.5 * s, 5 * s, 9 * s, 5 * s, 14.5 * s)
        path.cubicTo(5 * s, 18.5 * s, 8.5 * s, 20.5 * s, 13 * s, 20.5 * s)
        path.cubicTo(16.5 * s, 20.5 * s, 19.2 * s, 18.2 * s, 19.8 * s, 15.2 * s)
        path.cubicTo(16.2 * s, 16.2 * s, 12.2 * s, 14 * s, 12.2 * s, 10 * s)
        path.cubicTo(12.2 * s, 7.6 * s, 13.5 * s, 5.6 * s, 15.5 * s, 4.5 * s)
        p.drawPath(path)

    elif name == "widget":
        p.drawRoundedRect(QRectF(3 * s, 3 * s, 18 * s, 18 * s), 3 * s, 3 * s)
        p.drawRoundedRect(QRectF(11.5 * s, 11.5 * s, 6.5 * s, 6.5 * s), 1.4 * s, 1.4 * s)

    elif name == "refresh":
        p.drawArc(QRectF(4.5 * s, 4.5 * s, 15 * s, 15 * s), 35 * 16, 290 * 16)
        p.drawLine(QPointF(17 * s, 5 * s), QPointF(19.5 * s, 7.5 * s))
        p.drawLine(QPointF(19.5 * s, 7.5 * s), QPointF(16 * s, 8.5 * s))

    elif name == "record":
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12 * s, 12 * s), 5 * s, 5 * s)

    elif name == "save":
        p.drawLine(QPointF(5 * s, 12.5 * s), QPointF(9.8 * s, 17 * s))
        p.drawLine(QPointF(9.8 * s, 17 * s), QPointF(19 * s, 7.5 * s))

    elif name == "adb":
        path = QPainterPath()
        path.moveTo(13 * s, 3 * s)
        path.lineTo(6 * s, 13 * s)
        path.lineTo(11.5 * s, 13 * s)
        path.lineTo(10.5 * s, 21 * s)
        path.lineTo(18 * s, 11 * s)
        path.lineTo(12.5 * s, 11 * s)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "expand":
        p.drawRoundedRect(QRectF(3.5 * s, 4.5 * s, 17 * s, 15 * s), 2.5 * s, 2.5 * s)
        p.drawLine(QPointF(9 * s, 4.5 * s), QPointF(9 * s, 19.5 * s))

    elif name == "hide":
        p.drawLine(QPointF(6 * s, 12 * s), QPointF(18 * s, 12 * s))

    elif name == "lock":
        p.drawRoundedRect(QRectF(5.5 * s, 11 * s, 13 * s, 9.5 * s), 2 * s, 2 * s)
        p.drawArc(QRectF(8 * s, 4.5 * s, 8 * s, 12 * s), 0, 180 * 16)

    elif name == "unlock":
        p.drawRoundedRect(QRectF(5.5 * s, 11 * s, 13 * s, 9.5 * s), 2 * s, 2 * s)
        p.drawArc(QRectF(8 * s, 4.5 * s, 8 * s, 12 * s), 30 * 16, 150 * 16)

    elif name == "win_min":
        p.drawLine(QPointF(6.5 * s, 12 * s), QPointF(17.5 * s, 12 * s))

    elif name == "win_max":
        p.drawRoundedRect(QRectF(6.5 * s, 6.5 * s, 11 * s, 11 * s), 1.5 * s, 1.5 * s)

    elif name == "win_close":
        p.drawLine(QPointF(7 * s, 7 * s), QPointF(17 * s, 17 * s))
        p.drawLine(QPointF(17 * s, 7 * s), QPointF(7 * s, 17 * s))

    elif name == "search":
        p.drawEllipse(QPointF(10.5 * s, 10.5 * s), 6 * s, 6 * s)
        p.drawLine(QPointF(15 * s, 15 * s), QPointF(20 * s, 20 * s))

    elif name == "hdmi":
        p.drawArc(QRectF(4 * s, 4 * s, 16 * s, 16 * s), 30 * 16, 120 * 16)
        p.drawArc(QRectF(7.5 * s, 7.5 * s, 9 * s, 9 * s), 30 * 16, 120 * 16)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12 * s, 13 * s), 1.8 * s, 1.8 * s)

    elif name == "gamepad":
        # Корпус геймпада
        p.drawRoundedRect(QRectF(2.5 * s, 6.5 * s, 19 * s, 11 * s), 5.2 * s, 5.2 * s)
        # Крестовина слева
        p.drawLine(QPointF(6.5 * s, 12 * s), QPointF(10 * s, 12 * s))
        p.drawLine(QPointF(8.25 * s, 10.25 * s), QPointF(8.25 * s, 13.75 * s))
        # Кнопки справа
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(16.8 * s, 10.7 * s), 1.15 * s, 1.15 * s)
        p.drawEllipse(QPointF(14.8 * s, 13.3 * s), 1.15 * s, 1.15 * s)

    p.end()
    return pm


def get_icon(name: str, color: str | QColor, size: int = 18) -> QIcon:
    return QIcon(draw_vector(name, color, size))


def make_logo_pixmap(theme: dict, size: int = 28) -> QPixmap:
    """Градиентный значок логотипа в сайдбаре."""
    pm, p = _new_pixmap(size)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor(theme["accent"]))
    grad.setColorAt(1.0, QColor(theme["accent_alt"]))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)

    # Внутри белая пиктограмма дисплея
    s = size / 28.0
    p.setPen(QPen(QColor("#FFFFFF"), 1.8 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(6 * s, 7 * s, 16 * s, 10.5 * s), 2 * s, 2 * s)
    p.drawLine(QPointF(10 * s, 21 * s), QPointF(18 * s, 21 * s))
    p.end()
    return pm


def make_tray_icon(kind: str, theme: dict) -> QIcon:
    """kind: pc | tv | stream | idle"""
    color = QColor({
        "pc": theme["accent"],
        "tv": theme["accent_alt"],
        "stream": theme["accent_alt"],
    }.get(kind, theme["text_muted"]))
    bg_inner = QColor(theme["bg"])
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size / 64.0
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        if kind == "tv":
            p.drawRoundedRect(QRectF(4 * s, 12 * s, 56 * s, 38 * s), 7 * s, 7 * s)
            p.setBrush(bg_inner)
            p.drawRoundedRect(QRectF(10 * s, 18 * s, 44 * s, 26 * s), 3 * s, 3 * s)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(16 * s, 53 * s, 32 * s, 5 * s), 2 * s, 2 * s)
        else:
            p.drawRoundedRect(QRectF(4 * s, 6 * s, 56 * s, 40 * s), 7 * s, 7 * s)
            p.setBrush(bg_inner)
            p.drawRoundedRect(QRectF(10 * s, 12 * s, 44 * s, 28 * s), 3 * s, 3 * s)
            p.setBrush(color)
            p.drawRect(QRectF(28 * s, 46 * s, 8 * s, 8 * s))
            p.drawRoundedRect(QRectF(16 * s, 53 * s, 32 * s, 5 * s), 2 * s, 2 * s)
        p.end()
        icon.addPixmap(pm)
    return icon
