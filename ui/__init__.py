# -*- coding: utf-8 -*-
"""Общие вспомогательные утилиты для UI."""
from __future__ import annotations

from PySide6.QtCore import Qt


def next_tile_index(cur: int, count: int, cols: int, key: int) -> int | None:
    """Вычисляет новый индекс плитки в сетке по нажатию стрелок."""
    if count <= 0:
        return None
    if cur < 0 or cur >= count:
        return 0
    if key == Qt.Key_Left:
        return (cur - 1) % count
    if key == Qt.Key_Right:
        return (cur + 1) % count
    if key == Qt.Key_Up:
        return (cur - cols) % count
    if key == Qt.Key_Down:
        return (cur + cols) % count
    return None
