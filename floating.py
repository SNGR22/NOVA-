"""The floating orb: always on top, drag it anywhere, click it to talk, right-click for options."""
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget, QFrame

import settings
from widgets import OrbWidget, label

TOOL = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool


class MiniPanel(QWidget):
    """A small popup next to the orb: shows NOVA's latest reply and takes a typed command."""

    def __init__(self, worker, open_dashboard):
        super().__init__(None, TOOL)
        self.worker = worker
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(360)
        outer = QVBoxLayout(self); outer.setContentsMargins(6, 6, 6, 6)
        frame = QFrame(); frame.setObjectName("panel")
        outer.addWidget(frame)
        v = QVBoxLayout(frame); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(8)
        self.you = label("", "muted", wrap=True)
        self.reply = label("How can I help?", wrap=True)
        v.addWidget(self.you); v.addWidget(self.reply)
        self.input = QLineEdit(); self.input.setPlaceholderText("Ask NOVA anything...")
        self.input.returnPressed.connect(self.send)
        v.addWidget(self.input)
        row = QHBoxLayout()
        dash = QPushButton("Open dashboard"); dash.clicked.connect(open_dashboard)
        row.addWidget(dash); row.addStretch()
        v.addLayout(row)
        self.timer = QTimer(self, singleShot=True, interval=7000)
        self.timer.timeout.connect(self.hide_if_idle)
        worker.log.connect(self.on_log)

    def send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.worker.submit(text)

    def on_log(self, who, text):
        if who == "You":
            self.you.setText("You: " + text[:120])
        else:
            self.reply.setText(text[:400])
            if not self.isVisible():
                self.popup(activate=False)
            self.timer.start()

    def hide_if_idle(self):
        if not self.input.hasFocus() and not self.input.text():
            self.hide()

    def popup(self, activate=True):
        self.setAttribute(Qt.WA_ShowWithoutActivating, not activate)
        self.adjustSize()
        self.place()
        self.show()
        if activate:
            self.raise_(); self.activateWindow(); self.input.setFocus()

    def place(self):
        orb = self.parent_orb
        screen = orb.screen().availableGeometry()
        x = orb.x() - self.width() - 6 if orb.x() > screen.center().x() else orb.x() + orb.width() + 6
        y = orb.y() + orb.height() - self.height()
        self.move(max(screen.left(), min(x, screen.right() - self.width())), max(screen.top(), min(y, screen.bottom() - self.height())))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)


class FloatingOrb(QWidget):
    def __init__(self, worker, open_dashboard, quit_app):
        super().__init__(None, TOOL)
        self.worker, self.open_dashboard, self.quit_app = worker, open_dashboard, quit_app
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(92, 92)
        self.setToolTip("NOVA - click to talk, drag to move, right-click for options")
        self.orb = OrbWidget(92)
        box = QVBoxLayout(self); box.setContentsMargins(0, 0, 0, 0); box.addWidget(self.orb)
        self.orb.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.panel = MiniPanel(worker, open_dashboard)
        self.panel.parent_orb = self
        worker.status.connect(self.orb.set_state)
        self._press = self._start = None
        self._moved = False
        pos = settings.ui().get("orb_pos")
        if pos:
            self.move(*pos)
        else:
            g = QGuiApplication.primaryScreen().availableGeometry()
            self.move(g.right() - 120, g.bottom() - 140)

    # drag to move, click to talk
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._start = self.pos()
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._press is not None:
            delta = e.globalPosition().toPoint() - self._press
            if delta.manhattanLength() > 5:
                self._moved = True
            if self._moved:
                self.move(self._start + delta)
                if self.panel.isVisible():
                    self.panel.place()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self._press is None:
            return
        self._press = None
        if self._moved:
            settings.save({"ui": {"orb_pos": [self.x(), self.y()]}})
        elif self.panel.isVisible() and self.panel.input.hasFocus():
            self.panel.hide()
        else:
            self.panel.popup()

    def mouseDoubleClickEvent(self, e):
        self.open_dashboard()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("Open dashboard", self.open_dashboard)
        m.addAction("Resume listening" if self.worker.paused else "Pause listening", self.toggle_pause)
        speak = m.addAction("Speak replies"); speak.setCheckable(True); speak.setChecked(self.worker.speak_enabled)
        speak.triggered.connect(self.toggle_speak)
        m.addSeparator()
        m.addAction("Hide orb", self.hide)
        m.addAction("Quit NOVA", self.quit_app)
        m.exec(e.globalPos())

    def toggle_pause(self):
        self.worker.paused = not self.worker.paused
        if self.worker.paused:
            self.orb.set_state("paused")

    def toggle_speak(self, on):
        self.worker.speak_enabled = on
        settings.save({"ui": {"speak": on}})
