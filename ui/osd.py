# -*- coding: utf-8 -*-
"""
OSD-оверлей поверх всех окон, адаптированный под цвета активной темы.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from ui.themes import get_theme


class OsdOverlay(QWidget):
    SHOW_MS = 3000

    def __init__(self, theme_id: str = "midnight"):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._theme = get_theme(theme_id)
        self._title = ""
        self._sub = ""
        self._state = "info"
        self._angle = 0
        self._progress = 0.0

        self._hide_timer = QTimer(self, singleShot=True, timeout=self._fade_out)
        self._spin = QTimer(self, interval=16, timeout=self._tick)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.finished.connect(self._on_fade_done)

        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(320)
        self._slide.setEasingCurve(QEasingCurve.OutBack)

        self._shown_at = 0.0
        self.f_title = QFont("Segoe UI Variable Display", 13, QFont.DemiBold)
        self.f_sub = QFont("Segoe UI", 10)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 175))
        self.setGraphicsEffect(shadow)

        app = QGuiApplication.instance()
        app.primaryScreenChanged.connect(lambda *_: self._reposition(animate=False))
        app.screenAdded.connect(lambda *_: QTimer.singleShot(300, lambda: self._reposition(False)))
        app.screenRemoved.connect(lambda *_: QTimer.singleShot(300, lambda: self._reposition(False)))

    def apply_theme(self, theme: dict | str) -> None:
        self._theme = theme if isinstance(theme, dict) else get_theme(theme)
        if self.isVisible():
            self.update()

    def show_message(self, title: str, sub: str, state: str = "info") -> None:
        first = not self.isVisible() or self._fade.endValue() == 0.0
        self._title, self._sub, self._state = title, sub, state
        self._resize_to_text()
        self._shown_at = time.monotonic()

        if not self._spin.isActive():
            self._spin.start()

        if first:
            target = self._target_pos()
            self.setWindowOpacity(0.0)
            self.move(target + QPoint(0, 30))
            self.show()
            self._fade.stop()
            self._fade.setDuration(220)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
            self._slide.stop()
            self._slide.setStartValue(self.pos())
            self._slide.setEndValue(target)
            self._slide.start()
        else:
            self._fade.stop()
            self.setWindowOpacity(1.0)
            self._reposition(animate=False)
        self.raise_()
        self._hide_timer.start(self.SHOW_MS)
        self.update()

    def _resize_to_text(self):
        fm_t, fm_s = QFontMetrics(self.f_title), QFontMetrics(self.f_sub)
        w = max(fm_t.horizontalAdvance(self._title), fm_s.horizontalAdvance(self._sub)) + 96
        self.setFixedSize(max(380, min(w, 900)) + 24, 84 + 24)

    def _target_pos(self) -> QPoint:
        scr = QGuiApplication.primaryScreen().availableGeometry()
        return QPoint(
            scr.x() + (scr.width() - self.width()) // 2,
            scr.y() + scr.height() - self.height() - 56,
        )

    def _reposition(self, animate: bool = False):
        if not self.isVisible():
            return
        self._slide.stop()
        self.move(self._target_pos())
        self.raise_()

    def _tick(self):
        self._angle = (self._angle + 6) % 360
        el = (time.monotonic() - self._shown_at) * 1000
        self._progress = min(1.0, el / self.SHOW_MS)
        self.update()

    def _fade_out(self):
        self._fade.stop()
        self._fade.setDuration(380)
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _on_fade_done(self):
        if self._fade.endValue() == 0.0:
            self.hide()
            self._spin.stop()

    def paintEvent(self, _):
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(12, 12, -12, -12)

        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, QColor(*t["osd_bg"]))
        p.setPen(QPen(QColor(*t["osd_border"]), 1.5))
        p.drawPath(path)

        accent = QColor({
            "ok": t["ok"],
            "error": t["error"],
            "wait": t["accent"],
        }.get(self._state, t["accent"]))

        cx, cy, rad = r.left() + 43, r.center().y(), 18
        circle = QRectF(cx - rad, cy - rad, rad * 2, rad * 2)
        bg = QColor(accent)
        bg.setAlpha(40)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(circle)

        pen = QPen(accent, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if self._state == "wait":
            p.drawArc(circle.adjusted(5, 5, -5, -5), -self._angle * 16, 100 * 16)
        elif self._state == "ok":
            path_c = QPainterPath()
            path_c.moveTo(cx - 7, cy + 1)
            path_c.lineTo(cx - 2, cy + 6)
            path_c.lineTo(cx + 8, cy - 6)
            p.drawPath(path_c)
        elif self._state == "error":
            p.drawLine(cx, cy - 8, cx, cy + 2)
            p.drawPoint(cx, cy + 7)
        else:
            p.setBrush(accent)
            p.drawEllipse(QRectF(cx - 5, cy - 5, 10, 10))

        p.setPen(QColor(t["text"]))
        p.setFont(self.f_title)
        p.drawText(QRectF(r.left() + 75, r.top() + 15, r.width() - 91, 28), Qt.AlignVCenter | Qt.AlignLeft, self._title)
        p.setPen(QColor(t["text_muted"]))
        p.setFont(self.f_sub)
        p.drawText(QRectF(r.left() + 75, r.top() + 41, r.width() - 91, 24), Qt.AlignVCenter | Qt.AlignLeft, self._sub)

        bar_w = (r.width() - 36) * (1.0 - self._progress)
        if bar_w > 0:
            c = QColor(accent)
            c.setAlpha(170)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(r.left() + 18, r.bottom() - 6, bar_w, 2.5), 1.2, 1.2)
        p.end()
