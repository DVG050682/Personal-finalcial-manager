"""Gráficos dibujados con QPainter: columnas o líneas por mes y barras horizontales."""
import math
from dataclasses import dataclass
from decimal import Decimal
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..common import format_amount

INCOME, EXPENSE, SAVINGS, BEFORE = "#257de0", "#f47230", "#00b894", "#9ca3af"
INK, SOFT, GRID, AXIS, HOVER = "#1f2933", "#52606d", "#e6eaef", "#b6c0cb", "#f1f5f9"


@dataclass
class Series:
    name: str
    color: str
    values: list[Decimal | None]  # None: no hay datos, que no es lo mismo que cero


@dataclass
class Bar:
    name: str
    value: Decimal
    text: str
    color: str = EXPENSE
    key: object = None  # lo que se emite al pulsar; None: no se puede pulsar


def ticks(low: float, high: float, count: int = 4) -> list[float]:
    """Marcas redondas que cubren el intervalo. El cero está siempre."""
    low, high = min(low, 0), max(high, 0)
    if low == high:
        high = 1
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(n * power for n in (1, 2, 2.5, 5, 10) if n * power >= raw * 0.999)
    return [n * step for n in range(math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9) + 1)]


def _tick_text(value: float) -> str:
    text = format_amount(Decimal(str(round(value, 2))))
    return text[:-3] if value == int(value) else text


def _bar_path(area: QRectF, radius: float, up: bool = True, sideways: bool = False) -> QPainterPath:
    """Rectángulo con las esquinas redondeadas solo en el extremo del dato."""
    full = QPainterPath()
    full.addRoundedRect(area, radius, radius)
    flat = QRectF(area)
    if sideways:
        flat.setRight(area.right() - min(radius, area.width()))
    elif up:
        flat.setTop(area.top() + min(radius, area.height()))
    else:
        flat.setBottom(area.bottom() - min(radius, area.height()))
    base = QPainterPath()
    base.addRect(flat)
    return full.united(base)


class _Chart(QWidget):
    def __init__(self):
        super().__init__()
        self.hover = -1
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def index_at(self, pos: QPointF) -> int:
        raise NotImplementedError

    def tooltip(self, index: int) -> str:
        raise NotImplementedError

    def mouseMoveEvent(self, event) -> None:
        index = self.index_at(event.position())
        if index != self.hover:
            self.hover = index
            self.update()
        if index >= 0:
            QToolTip.showText(event.globalPosition().toPoint(), self.tooltip(index), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _event) -> None:
        self.hover = -1
        self.update()


class MonthChart(_Chart):
    """Un hueco por mes; columnas o líneas, con un solo eje."""
    clicked = Signal(int)
    HEIGHT, LEGEND, BOTTOM = 230, 24, 24

    def __init__(self, lines: bool = False):
        super().__init__()
        self.lines, self.labels, self.full, self.series, self.selected = lines, [], [], [], -1
        self.setFixedHeight(self.HEIGHT)

    def load(self, labels: list[str], full: list[str], series: list[Series], selected: int = -1) -> None:
        """`labels` van en el eje; `full`, en el aviso al pasar el ratón."""
        self.labels, self.full, self.series, self.selected, self.hover = labels, full, series, selected, -1
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update()

    def _layout(self) -> tuple[QRectF, list[float]]:
        values = [float(v) for s in self.series for v in s.values if v is not None]
        marks = ticks(min(values, default=0), max(values, default=0))
        left = max(self.fontMetrics().horizontalAdvance(_tick_text(m)) for m in marks) + 10
        top = self.LEGEND + 6 if len(self.series) > 1 else 10
        return QRectF(left, top, max(1, self.width() - left - 4), self.height() - top - self.BOTTOM), marks

    def index_at(self, pos: QPointF) -> int:
        plot, _ = self._layout()
        if not self.labels or not plot.left() <= pos.x() < plot.right():
            return -1
        return min(len(self.labels) - 1, int((pos.x() - plot.left()) / plot.width() * len(self.labels)))

    def tooltip(self, index: int) -> str:
        rows = [f"{escape(s.name)}: <b>{'—' if s.values[index] is None else format_amount(s.values[index])}</b>" for s in self.series]
        return "<br>".join([escape(self.full[index]), *rows])

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and (index := self.index_at(event.position())) >= 0:
            self.clicked.emit(index)

    def paintEvent(self, _event) -> None:
        if not self.series:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot, marks = self._layout()
        slot = plot.width() / len(self.labels)

        def y(value) -> float:
            return plot.bottom() - (float(value) - marks[0]) / (marks[-1] - marks[0]) * plot.height()

        if self.hover >= 0:
            p.fillRect(QRectF(plot.left() + slot * self.hover, plot.top(), slot, plot.height()), QColor(HOVER))
        for mark in marks:
            p.setPen(QPen(QColor(AXIS if mark == 0 else GRID), 1))
            p.drawLine(QPointF(plot.left(), y(mark)), QPointF(plot.right(), y(mark)))
            p.setPen(QColor(SOFT))
            p.drawText(QRectF(0, y(mark) - 9, plot.left() - 6, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, _tick_text(mark))
        font = p.font()
        for n, text in enumerate(self.labels):
            font.setBold(n == self.selected)
            p.setFont(font)
            p.setPen(QColor(INK if n == self.selected else SOFT))
            p.drawText(QRectF(plot.left() + slot * n - 6, plot.bottom() + 4, slot + 12, 18), Qt.AlignmentFlag.AlignCenter, text)
        font.setBold(False)
        p.setFont(font)
        if len(self.series) > 1:
            self._legend(p, plot.left())
        (self._draw_lines if self.lines else self._draw_columns)(p, plot, slot, y)

    def _legend(self, p: QPainter, x: float) -> None:
        for s in self.series:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(s.color))
            p.drawRoundedRect(QRectF(x, 7, 10, 10), 2, 2)
            p.setPen(QColor(INK))
            width = self.fontMetrics().horizontalAdvance(s.name)
            p.drawText(QRectF(x + 15, 2, width + 4, 20), Qt.AlignmentFlag.AlignVCenter, s.name)
            x += width + 34

    def _draw_columns(self, p: QPainter, plot: QRectF, slot: float, y) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        count = len(self.series)
        width = min(24.0, (slot * 0.7 - 2 * (count - 1)) / count)
        for k, s in enumerate(self.series):
            p.setBrush(QColor(s.color))
            for n, value in enumerate(s.values):
                if value:
                    x = plot.left() + slot * (n + 0.5) + (k - count / 2) * (width + 2) + 1
                    top, bottom = sorted((y(value), y(0)))
                    p.drawPath(_bar_path(QRectF(x, top, width, bottom - top), min(4, width / 2), up=value > 0))

    def _draw_lines(self, p: QPainter, plot: QRectF, slot: float, y) -> None:
        for s in self.series:
            points = [None if v is None else QPointF(plot.left() + slot * (n + 0.5), y(v)) for n, v in enumerate(s.values)]
            p.setPen(QPen(QColor(s.color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for a, b in zip(points, points[1:]):
                if a and b:  # un hueco sin datos corta la línea
                    p.drawLine(a, b)
            p.setPen(QPen(QColor("white"), 2))
            p.setBrush(QColor(s.color))
            for n, point in enumerate(points):
                if point:
                    radius = 6 if n == self.hover else 5
                    p.drawEllipse(point, radius, radius)


class BarList(_Chart):
    """Barras horizontales con el nombre encima y la cifra a la derecha. Sin eje: cada barra lleva su valor."""
    clicked = Signal(object)
    ROW = 38

    def __init__(self):
        super().__init__()
        self.bars, self.top = [], 1.0

    def load(self, bars: list[Bar], top: Decimal | None = None) -> None:
        """`top` es el valor de una barra completa; si falta, el mayor."""
        self.bars, self.hover = bars, -1
        self.top = float(top or max((b.value for b in bars), default=1) or 1)
        self.setFixedHeight(max(1, len(bars)) * self.ROW)
        self.update()

    def index_at(self, pos: QPointF) -> int:
        index = int(pos.y() // self.ROW)
        found = index if 0 <= index < len(self.bars) else -1
        clickable = found >= 0 and self.bars[found].key is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)
        return found

    def tooltip(self, index: int) -> str:
        return f"{escape(self.bars[index].name)}<br><b>{escape(self.bars[index].text)}</b>"

    def mousePressEvent(self, event) -> None:
        index = self.index_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and index >= 0 and self.bars[index].key is not None:
            self.clicked.emit(self.bars[index].key)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = self.fontMetrics()
        for n, bar in enumerate(self.bars):
            area = QRectF(0, n * self.ROW, self.width(), self.ROW)
            if n == self.hover:
                p.fillRect(area, QColor(HOVER))
            text_width = metrics.horizontalAdvance(bar.text) + 8
            line = QRectF(2, area.y() + 3, area.width() - 4, 18)
            p.setPen(QColor(INK))
            p.drawText(line, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, bar.text)
            room = int(line.width() - text_width)
            p.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       metrics.elidedText(bar.name, Qt.TextElideMode.ElideRight, room))
            track = QRectF(2, area.y() + 24, area.width() - 4, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(GRID))
            p.drawRoundedRect(track, 4, 4)
            width = track.width() * max(0.0, min(1.0, float(bar.value) / self.top))
            if width:
                p.setBrush(QColor(bar.color))
                p.drawPath(_bar_path(QRectF(track.x(), track.y(), width, track.height()), 4, sideways=True))
