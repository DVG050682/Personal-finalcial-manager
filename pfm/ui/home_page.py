from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ..i18n import tr
from ..services.app import App
from .common import format_datetime, label


class HomePage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label(tr("app.title"), "title"))
        self.warning = label(tr("home.backup_failed"), "warning")
        layout.addWidget(self.warning)
        cards = QHBoxLayout()
        self.figures = {}
        for name in ("people", "accounts", "cards", "movements", "unclassified"):
            frame = QFrame()
            frame.setObjectName("card")
            column = QVBoxLayout(frame)
            self.figures[name] = label("0", "figure")
            column.addWidget(self.figures[name])
            column.addWidget(label(tr(f"home.{name}"), "help"))
            cards.addWidget(frame)
        layout.addLayout(cards)
        layout.addSpacing(8)
        layout.addWidget(label(tr("home.steps"), "subtitle"))
        self.steps = {name: label("") for name in ("people", "accounts", "cards", "import", "classify")}
        for step in self.steps.values():
            layout.addWidget(step)
        layout.addSpacing(8)
        self.backup = label("", "help")
        layout.addWidget(self.backup)
        layout.addStretch()

    def refresh(self) -> None:
        people = self.app.people
        counts = {"people": sum(u.active for u in people.users()), "accounts": sum(a.active for a in people.accounts()),
                  "cards": sum(c.active for c in people.cards()), "movements": people.transaction_count(),
                  "unclassified": self.app.classification.pending_count()}
        for name, figure in self.figures.items():
            figure.setText(str(counts[name]))
        for name, step in self.steps.items():
            done = counts["movements"] and not counts["unclassified"] if name == "classify" else \
                counts["movements" if name == "import" else name]
            step.setText(f"{'✔' if done else '○'}  {tr(f'home.step_{name}')}")
        backups = self.app.backups.list()
        self.backup.setText(tr("home.last_backup", when=format_datetime(backups[0].created_at)) if backups
                            else tr("home.no_backup"))
        self.warning.setVisible(self.app.backup_failed)
