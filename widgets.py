"""Reusable pieces: the orb, cards, sparkline and a helper for running slow work off the UI thread."""
import math
from collections import deque
from datetime import datetime

from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QFrame, QLabel, QProgressBar, QVBoxLayout, QWidget

import theme


def label(text="", name=None, wrap=False):
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def ago(ts):
    secs = max(0, (datetime.now() - datetime.fromtimestamp(ts)).total_seconds())
    for limit, div, word in ((3600, 60, "min"), (86400, 3600, "hour"), (86400 * 30, 86400, "day"), (86400 * 365, 86400 * 30, "month")):
        if secs < limit:
            n = max(1, int(secs // div))
            return "just now" if secs < 60 else f"{n} {word}{'s' if n != 1 else ''} ago"
    n = int(secs // (86400 * 365))
    return f"{n} year{'s' if n != 1 else ''} ago"


# ---------------------------------------------------------------- slow work off the UI thread
class _Dispatcher(QObject):
    call = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.call.connect(lambda cb, res: cb(res))  # runs in the UI thread


_disp = None
_live = set()


class _Task(QRunnable):
    def __init__(self, fn, cb):
        super().__init__()
        self.fn, self.cb = fn, cb

    def run(self):
        try:
            res = self.fn()
        except Exception as e:  # shown to the user instead of crashing
            res = e
        _disp.call.emit(self.cb, res)
        _live.discard(self)


def run_async(fn, callback):
    """Run fn() in a thread, then call callback(result) back in the UI thread (result may be an Exception)."""
    global _disp
    if _disp is None:
        _disp = _Dispatcher()
    task = _Task(fn, callback)
    _live.add(task)
    QThreadPool.globalInstance().start(task)


# ---------------------------------------------------------------- widgets
class Card(QFrame):
    def __init__(self, title=None):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 16, 18, 16)
        self.box.setSpacing(8)
        if title:
            self.box.addWidget(label(title, "h2"))

    def add(self, widget):
        self.box.addWidget(widget)
        return widget


class OrbWidget(QWidget):
    """NOVA's glowing orb. Its look changes with what NOVA is doing."""

    def __init__(self, size=120):
        super().__init__()
        self.state, self.t = "loading", 0.0
        self.setFixedSize(size, size)
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    def set_state(self, state):
        self.state = state
        self.update()

    def _tick(self):
        if self.isVisible():
            self.t += 0.16 if self.state == "speaking" else 0.08
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        c = QColor(theme.STATE_COLORS.get(self.state, theme.MUTED))
        animated = self.state in ("listening", "thinking", "speaking")
        pulse = (math.sin(self.t) * 0.5 + 0.5) if animated else 0.0
        centre, core_r, half = QPointF(w / 2, h / 2), min(w, h) * 0.27, min(w, h) / 2

        glow = QRadialGradient(centre, half)
        a = QColor(c); a.setAlpha(int(70 + 90 * pulse))
        b = QColor(c); b.setAlpha(0)
        glow.setColorAt(0.35, a); glow.setColorAt(1.0, b)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(glow))
        p.drawEllipse(centre, half, half)

        if self.state == "speaking":  # ripple
            ring = QColor(c); ring.setAlpha(int(140 * (1 - (self.t % 2) / 2)))
            p.setPen(QPen(ring, 2)); p.setBrush(Qt.NoBrush)
            r = core_r + (half - core_r) * ((self.t % 2) / 2)
            p.drawEllipse(centre, r, r)

        core = QRadialGradient(QPointF(centre.x() - core_r * 0.3, centre.y() - core_r * 0.4), core_r * 1.5)
        core.setColorAt(0, c.lighter(160)); core.setColorAt(1, c.darker(125))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(core))
        p.drawEllipse(centre, core_r, core_r)

        if self.state == "thinking":  # spinning arc
            p.setPen(QPen(QColor("white"), 3, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
            rect = QRectF(centre.x() - core_r - 7, centre.y() - core_r - 7, (core_r + 7) * 2, (core_r + 7) * 2)
            p.drawArc(rect, int(-self.t * 600) % 5760, 1300)


class Sparkline(QWidget):
    def __init__(self, n=40):
        super().__init__()
        self.values, self.color = deque([0] * n, maxlen=n), theme.BLUE
        self.setFixedHeight(34)

    def push(self, v, color):
        self.values.append(v)
        self.color = color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, n = self.width(), self.height() - 2, len(self.values)
        pts = [QPointF(i * w / (n - 1), h - (v / 100) * (h - 3)) for i, v in enumerate(self.values)]
        poly = QPolygonF(pts + [QPointF(w, h), QPointF(0, h)])
        fill = QLinearGradient(0, 0, 0, h)
        top = QColor(self.color); top.setAlpha(80)
        bottom = QColor(self.color); bottom.setAlpha(0)
        fill.setColorAt(0, top); fill.setColorAt(1, bottom)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(fill)); p.drawPolygon(poly)
        p.setPen(QPen(QColor(self.color), 1.6)); p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF(pts))


class StatCard(Card):
    def __init__(self, title, spark=True):
        super().__init__()
        self.box.setSpacing(4)
        self.box.addWidget(label(title, "muted"))
        self.value = self.add(label("-", "big"))
        self.detail = self.add(label("", "muted"))
        self.bar = self.add(QProgressBar())
        self.bar.setRange(0, 100); self.bar.setTextVisible(False); self.bar.setFixedHeight(6)
        self.spark = Sparkline() if spark else None
        if self.spark:
            self.add(self.spark)
        self._color = None

    def show_stat(self, pct, value, detail=""):
        self.value.setText(value)
        self.detail.setText(detail)
        self.bar.setValue(int(pct))
        color = theme.RED if pct >= 90 else theme.AMBER if pct >= 75 else theme.BLUE
        if color != self._color:
            self._color = color
            self.bar.setStyleSheet(f"QProgressBar::chunk{{background:{color};border-radius:3px}}")
        if self.spark:
            self.spark.push(pct, color)
