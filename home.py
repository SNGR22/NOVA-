"""The Home dashboard (avatar, conversation, status, themes, shortcuts, voice) and the Ask NOVA page."""
import html
from datetime import datetime

import psutil
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

import avatar
import reminders
import settings
import system_tools
import theme
from chat import ChatView
from pages import Page, button
from shortcuts import ShortcutBar
from widgets import Card, RingGauge, Sparkline, Waveform, human_size, label, mic_icon, run_async


class UpdateBanner(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        text = QVBoxLayout(); text.setSpacing(0)
        self.title, self.notes = label("", "h2"), label("", "muted")
        text.addWidget(self.title); text.addWidget(self.notes)
        row.addLayout(text, 1)
        self.view = button("View release", lambda: None, primary=True)
        row.addWidget(self.view)
        row.addWidget(button("Dismiss", self.hide))
        self.url = ""
        self.view.clicked.connect(lambda: __import__("webbrowser").open(self.url))
        self.hide()

    def show_update(self, info):
        self.url = info["url"]
        self.title.setText(f"New update available: v{info['version']}")
        self.notes.setText(info["notes"])
        self.show()


class ThemeSwatch(QPushButton):
    def __init__(self, name, on_pick):
        super().__init__()
        self.name = name
        self.setFixedSize(92, 50)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: on_pick(name))
        self.setToolTip(name)

    def paintEvent(self, _):
        t, p = theme.THEMES[self.name], QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor(t["bg"])); g.setColorAt(1, QColor(t["bg2"]))
        current = theme.NAME == self.name
        p.setPen(QPen(QColor(theme.BLUE if current else t["border"]), 2 if current else 1))
        p.setBrush(g)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)
        bar = QLinearGradient(10, 0, 56, 0)
        bar.setColorAt(0, QColor(t["accent"])); bar.setColorAt(1, QColor(t["accent2"]))
        p.setPen(Qt.NoPen); p.setBrush(bar)
        p.drawRoundedRect(10, self.height() - 16, 46, 6, 3, 3)
        p.setPen(QColor(t["text"]))
        f = p.font(); f.setPixelSize(11); f.setBold(True); p.setFont(f)
        p.drawText(10, 8, self.width() - 20, 20, Qt.AlignLeft | Qt.AlignVCenter, self.name)


class HomePage(Page):
    CHIPS = [("Summarise this PDF", "summarize my latest pdf"), ("Find my project", "find my latest project"),
             ("Check PC health", "check my pc"), ("Open VS Code", "open visual studio code")]

    def __init__(self, worker, dash):
        super().__init__(None)
        self.worker, self.dash, self._n = worker, dash, 0
        self.root.setContentsMargins(22, 16, 22, 16)
        self.root.setSpacing(12)

        head = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search your files by name, type or date...")
        self.search.returnPressed.connect(lambda: dash.search_files(self.search.text()))
        head.addWidget(self.search, 1)
        self.root.addLayout(head)
        self.banner = UpdateBanner()
        self.root.addWidget(self.banner)

        grid = QGridLayout(); grid.setSpacing(14)
        self.root.addLayout(grid, 1)

        # avatar
        self.avatar_card = Card()
        self.avatar_card.box.setContentsMargins(6, 6, 6, 12)
        self.avatar = avatar.AvatarWidget(avatar.current_params())
        self.avatar_card.add(self.avatar)
        self.name_label = label("", "h2")
        self.name_label.setAlignment(Qt.AlignCenter)
        self.chip = label("Starting up...", "chip"); self.chip.setAlignment(Qt.AlignCenter)
        self.avatar_card.add(self.name_label); self.avatar_card.add(self.chip)
        grid.addWidget(self.avatar_card, 0, 0)

        # conversation
        mid = QVBoxLayout(); mid.setSpacing(10)
        self.greet = Card()
        self.greet_text = self.greet.add(label("", wrap=True)); self.greet_text.setTextFormat(Qt.RichText)
        mid.addWidget(self.greet)
        self.chat = ChatView(worker)
        mid.addWidget(self.chat, 1)
        chips = QHBoxLayout(); chips.setSpacing(8)
        for text, cmd in self.CHIPS:
            b = button(text, lambda _=False, c=cmd: worker.submit(c)); b.setObjectName("chipbtn"); chips.addWidget(b)
        chips.addStretch()
        mid.addLayout(chips)
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Type a message...")
        self.input.returnPressed.connect(self.send)
        row.addWidget(self.input, 1)
        row.addWidget(button("Send", self.send, primary=True))
        mid.addLayout(row)
        grid.addLayout(mid, 0, 1)

        # right column
        self.right = QWidget()
        rv = QVBoxLayout(self.right); rv.setContentsMargins(0, 0, 0, 0); rv.setSpacing(12)
        status = Card()
        top = QHBoxLayout(); top.addWidget(label("System Status", "h2")); top.addStretch()
        more = QPushButton("View details"); more.setFlat(True); more.setCursor(Qt.PointingHandCursor)
        more.setStyleSheet(f"border:none;color:{theme.BLUE};background:transparent;padding:0")
        more.clicked.connect(lambda: dash.goto("My PC")); top.addWidget(more)
        status.box.addLayout(top)
        rings = QHBoxLayout(); rings.setSpacing(2)
        self.g_cpu, self.g_ram, self.g_disk, self.g_gpu = RingGauge("CPU"), RingGauge("RAM"), RingGauge("Disk"), RingGauge("GPU")
        self.g_gpu.setToolTip("GPU load is read with nvidia-smi, so it only works with NVIDIA graphics")
        for g in (self.g_cpu, self.g_ram, self.g_disk, self.g_gpu):
            rings.addWidget(g)
        status.box.addLayout(rings)
        self.spark = Sparkline(60); status.add(self.spark)
        rv.addWidget(status)
        themes = Card("Interface Themes")
        tg = QGridLayout(); tg.setSpacing(8)
        for i, name in enumerate(theme.THEMES):
            tg.addWidget(ThemeSwatch(name, dash.apply_theme), i // 3, i % 3)
        themes.box.addLayout(tg)
        rv.addWidget(themes)
        pick = Card("Avatar Selection")
        pr = QHBoxLayout(); pr.setSpacing(4)
        self.pick_buttons = {}
        for name, prm in avatar.PRESETS.items():
            b = QToolButton(); b.setObjectName("shortcut"); b.setCheckable(True)
            b.setIcon(__import__("PySide6.QtGui", fromlist=["QIcon"]).QIcon(avatar.thumbnail(prm, 84)))
            b.setIconSize(QSize(64, 64)); b.setText(name); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.clicked.connect(lambda _=False, n=name: dash.set_avatar(n))
            pr.addWidget(b); self.pick_buttons[name] = b
        pick.box.addLayout(pr)
        rv.addWidget(pick)
        rv.addStretch()
        grid.addWidget(self.right, 0, 2)

        # bottom row
        sc = Card("Quick Shortcuts")
        self.sc_msg = label("", "muted")
        self.shortcuts = ShortcutBar(worker, dash, self.sc_msg.setText)
        sc.add(self.shortcuts); sc.add(self.sc_msg)
        grid.addWidget(sc, 1, 0, 1, 2)
        voice = Card("Voice Assistant")
        vr = QHBoxLayout()
        self.wave_l, self.wave_r = Waveform(worker, 16), Waveform(worker, 16)
        self.mic = QPushButton(); self.mic.setFixedSize(60, 60); self.mic.setIcon(mic_icon(30)); self.mic.setIconSize(QSize(30, 30))
        self.mic.setCursor(Qt.PointingHandCursor); self.mic.clicked.connect(dash.toggle_pause)
        self.mic.setToolTip("Click to pause or resume listening")
        vr.addWidget(self.wave_l); vr.addWidget(self.mic); vr.addWidget(self.wave_r)
        voice.box.addLayout(vr)
        self.voice_state = label("Starting up...", "muted"); self.voice_state.setAlignment(Qt.AlignCenter)
        voice.add(self.voice_state)
        grid.addWidget(voice, 1, 2)
        grid.setColumnStretch(1, 1); grid.setColumnMinimumWidth(0, 290); grid.setColumnMinimumWidth(2, 330)
        grid.setRowStretch(0, 1)

        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.refresh)
        psutil.cpu_percent(None)
        self.apply_look()

    # ---- wiring from the dashboard
    def apply_look(self):
        cfg = settings.load()
        self.avatar.set_params(avatar.current_params(cfg))
        name = cfg.get("avatar", {}).get("preset", "Aria")
        self.name_label.setText(name)
        for n, b in self.pick_buttons.items():
            b.setChecked(n == name)
        self.mic.setStyleSheet(f"QPushButton{{border:none;border-radius:30px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                               f"stop:0 {theme.BLUE},stop:1 {theme.PURPLE})}}")
        self._avatar_visible = settings.ui()["show_avatar"]
        self.relayout()

    def on_status(self, state):
        self.avatar.set_state(state)
        text = theme.STATE_TEXT.get(state, state)
        self.chip.setText(text)
        self.voice_state.setText(text)

    def relayout(self):
        w = self.width()
        self.right.setVisible(w >= 1180)
        self.avatar_card.setVisible(self._avatar_visible and w >= 900)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()

    def on_show(self):
        self.refresh()
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.worker.submit(text)

    def refresh(self):
        import os

        now = datetime.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
        pending = sum(1 for i in reminders.snapshot() if not i["done"])
        extra = f"<br><span style='color:{theme.MUTED}'>You have {pending} open item{'s' if pending != 1 else ''} on your list.</span>" if pending else ""
        self.greet_text.setText(f"<span style='font-size:22px'>Good {part}!</span><br>"
                                f"<span style='font-size:22px'>I'm <span style='color:{theme.BLUE}'>NOVA</span>.</span><br>"
                                f"How can I assist you today?{extra}")
        cpu = psutil.cpu_percent(None)
        self.g_cpu.show_value(cpu)
        self.g_ram.show_value(psutil.virtual_memory().percent)
        try:
            du = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        except OSError:
            du = psutil.disk_usage("/")
        self.g_disk.show_value(du.percent)
        self.spark.push(cpu, theme.BLUE)
        self._n += 1
        if self._n % 3 == 1:
            run_async(system_tools.gpu_percent, lambda v: self.g_gpu.show_value(None if isinstance(v, Exception) else v))


class AskPage(Page):
    def __init__(self, worker):
        super().__init__("Ask NOVA", "Voice and typed requests show up here. Say \"Nova\" and a command, or type below.")
        self.worker = worker
        self.root.addWidget(ChatView(worker), 1)
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Ask NOVA or give it a command...")
        self.input.returnPressed.connect(self.send)
        row.addWidget(self.input, 1)
        row.addWidget(button("Send", self.send, primary=True))
        self.root.addLayout(row)

    def send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.worker.submit(text)
