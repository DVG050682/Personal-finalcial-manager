"""Las tarjetas del panel: cifras, y gráficos que también se pueden ver como tabla."""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from ...i18n import tr
from ..analysis_tabs import align_numbers
from ..common import button, fill, format_amount, label, table
from .charts import Bar, BarList, MonthChart, Series


class Tile(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        box = QVBoxLayout(self)
        box.setSpacing(2)
        self.figure, self.note = label("", "number"), label("", "help")
        for widget in (label(title, "help"), self.figure, self.note):
            box.addWidget(widget)
        box.addStretch()

    def show_value(self, value: str, note: str = "") -> None:
        self.figure.setText(value)
        self.note.setText(note)


class Card(QFrame):
    """Título, contenido y, si está vacío, el motivo."""

    def __init__(self, title: str, content: QWidget, empty: str | None = None):
        super().__init__()
        self.setObjectName("card")
        self.box, self.head, self.content = QVBoxLayout(self), QHBoxLayout(), content
        self.title = label(title, "subtitle")
        self.head.addWidget(self.title, 1)
        self.box.addLayout(self.head)
        self.empty = label(empty or tr("dashboard.nothing"), "help")
        self.box.addWidget(content)
        self.box.addWidget(self.empty)
        self.box.addStretch()

    def set_empty(self, empty: bool) -> None:
        self.content.setVisible(not empty)
        self.empty.setVisible(empty)


class _Switch(QStackedWidget):
    """Mide lo que la vista que se ve, no lo que la más alta."""

    def sizeHint(self):
        return self.currentWidget().sizeHint()

    def minimumSizeHint(self):
        return self.currentWidget().minimumSizeHint()


class ChartCard(Card):
    def __init__(self, title: str, chart: MonthChart | BarList, columns: list[str]):
        self.chart, self.switch = chart, _Switch()
        self.table = table(columns)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.switch.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.switch.addWidget(chart)
        self.switch.addWidget(self.table)
        super().__init__(title, self.switch)
        self.toggle = button(tr("dashboard.show_table"), self.on_toggle)
        self.head.addWidget(self.toggle)

    def on_toggle(self) -> None:
        self.switch.setCurrentIndex(1 - self.switch.currentIndex())
        self.toggle.setText(tr("dashboard.show_chart" if self.switch.currentIndex() else "dashboard.show_table"))
        self._fit()

    def _fit(self) -> None:
        current = self.switch.currentWidget()
        self.switch.setFixedHeight(current.minimumHeight())

    def _rows(self, headers: list[str], rows: list[list[str]]) -> None:
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        fill(self.table, rows)
        align_numbers(self.table)
        self.table.setFixedHeight(38 + 26 * len(rows))
        self._fit()

    def load_months(self, labels: list[str], full: list[str], series: list[Series], selected: int) -> None:
        self.chart.load(labels, full, series, selected)
        rows = [[name, *("—" if s.values[n] is None else format_amount(s.values[n]) for s in series)] for n, name in enumerate(full)]
        self._rows([tr("analysis.month"), *(s.name for s in series)], rows)
        self.set_empty(all(v is None for s in series for v in s.values))

    def load_bars(self, bars: list[Bar], headers: list[str], top=None) -> None:
        self.chart.load(bars, top)
        self._rows(headers, [[b.name, b.text] for b in bars])
        self.set_empty(not bars)
