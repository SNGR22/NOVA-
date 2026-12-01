"""The main window: a sidebar of pages, with NOVA's live status at the bottom."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

import theme
from pages import AskPage, FilesPage, HomePage, MemoryPage, PCPage, RemindersPage, SettingsPage
from widgets import OrbWidget, label


class Dashboard(QWidget):
    hidden_to_tray = Signal()
    settings_saved = Signal()

    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.setObjectName("root")
        self.setWindowTitle("NOVA")
        self.resize(1140, 760)
        self.setMinimumSize(940, 620)
        self._told_tray = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QWidget(); side.setObjectName("sidebar"); side.setFixedWidth(220)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 18, 14, 16); sl.setSpacing(4)
        brand = QHBoxLayout()
        self.logo = OrbWidget(46)
        brand.addWidget(self.logo)
        title = QVBoxLayout(); title.setSpacing(0)
        title.addWidget(label("NOVA", "h2")); title.addWidget(label("Your desktop assistant", "muted"))
        brand.addLayout(title); brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(14)

        self.stack = QStackedWidget(); self.stack.setObjectName("pages")
        self.pages = [("Home", HomePage(worker)), ("Ask NOVA", AskPage(worker)), ("My PC", PCPage(worker)),
                      ("My Files", FilesPage(worker)), ("Reminders", RemindersPage(worker)),
                      ("Memory", MemoryPage(worker)), ("Settings", SettingsPage(worker))]
        group = QButtonGroup(self); group.setExclusive(True)
        self.nav = []
        for i, (name, page) in enumerate(self.pages):
            b = QPushButton(name); b.setObjectName("nav"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.show_page(i))
            group.addButton(b); sl.addWidget(b); self.nav.append(b)
            self.stack.addWidget(page)
        self.pages[-1][1].saved.connect(self.settings_saved)
        sl.addStretch()

        self.state = label("Starting up...", "muted")
        sl.addWidget(self.state)
        self.pause = QPushButton("Pause listening"); self.pause.setCursor(Qt.PointingHandCursor)
        self.pause.clicked.connect(self.toggle_pause)
        sl.addWidget(self.pause)

        outer.addWidget(side)
        outer.addWidget(self.stack, 1)
        worker.status.connect(self.on_status)
        self.show_page(0)

    def show_page(self, i):
        self.nav[i].setChecked(True)
        self.stack.setCurrentIndex(i)
        self.pages[i][1].on_show()

    def goto(self, name):
        for i, (n, _) in enumerate(self.pages):
            if n == name:
                self.show_page(i)

    def on_status(self, s):
        self.logo.set_state(s)
        self.state.setText(theme.STATE_TEXT.get(s, s))

    def toggle_pause(self):
        self.worker.paused = not self.worker.paused
        self.pause.setText("Resume listening" if self.worker.paused else "Pause listening")
        if self.worker.paused:
            self.on_status("paused")

    def closeEvent(self, e):
        e.ignore()  # closing the window keeps NOVA running in the tray
        self.hide()
        if not self._told_tray:
            self._told_tray = True
            self.hidden_to_tray.emit()
