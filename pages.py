"""The dashboard's pages. Anything that changes your PC goes through the worker; pages only display."""
import getpass
import html
import os
import re
from collections import deque
from datetime import datetime

import psutil
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSlider, QTableWidget,
                               QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget, QHeaderView, QFormLayout)

import files
import memory
import reminders
import settings
import system_tools
import theme
from widgets import Card, StatCard, ago, human_size, label, run_async


class Page(QWidget):
    def __init__(self, title, subtitle=""):
        super().__init__()
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(30, 26, 30, 26)
        self.root.setSpacing(16)
        if title:
            self.root.addWidget(label(title, "h1"))
        if subtitle:
            self.root.addWidget(label(subtitle, "muted", wrap=True))

    def on_show(self):
        pass


def button(text, handler, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(handler)
    return b


# ================================================================= Home
class HomePage(Page):
    QUICK = [("PC health check", "check my pc"), ("Take screenshot", "take a screenshot"),
             ("Find duplicates", "find duplicate files"), ("Storage report", "what is using my storage"),
             ("Dark mode", "turn on dark mode"), ("Light mode", "turn on light mode")]
    TIPS = ["Nova, open Chrome", "Nova, play Blinding Lights on Spotify", "Nova, remind me to call Sam at 5 pm",
            "Nova, find my latest invoice", "Nova, why is my computer slow?", "Nova, prepare my workspace for programming",
            "Nova, summarize my latest PDF", "Nova, what's on my screen?"]

    def __init__(self, worker):
        super().__init__(None)
        self.worker = worker
        self.activity = deque(maxlen=6)
        self.greet, self.sub = label("", "h1"), label("", "muted")  # a live greeting instead of a fixed title
        self.root.addWidget(self.greet)
        self.root.addWidget(self.sub)

        stats = QHBoxLayout(); stats.setSpacing(14)
        self.cpu, self.ram, self.disk = StatCard("CPU"), StatCard("Memory"), StatCard("Disk")
        self.bat = StatCard("Battery", spark=False)
        for c in (self.cpu, self.ram, self.disk, self.bat):
            stats.addWidget(c)
        self.root.addLayout(stats)

        mid = QHBoxLayout(); mid.setSpacing(14)
        quick = Card("Quick actions")
        grid = QGridLayout(); grid.setSpacing(8)
        for i, (text, cmd) in enumerate(self.QUICK):
            grid.addWidget(button(text, lambda _=False, c=cmd: self.run_quick(c)), i // 3, i % 3)
        quick.box.addLayout(grid)
        self.routine_row = QHBoxLayout(); self.routine_row.setSpacing(8)
        quick.box.addLayout(self.routine_row)
        self.answer = quick.add(label("", "muted", wrap=True))
        mid.addWidget(quick, 3)
        nxt = Card("Up next")
        self.upnext = nxt.add(label("", wrap=True))
        self.upnext.setTextFormat(Qt.RichText)
        nxt.box.addStretch()
        mid.addWidget(nxt, 2)
        self.root.addLayout(mid)

        low = QHBoxLayout(); low.setSpacing(14)
        act = Card("Recent activity")
        self.feed = act.add(label("", wrap=True)); self.feed.setTextFormat(Qt.RichText)
        act.box.addStretch()
        tips = Card("Try saying")
        tips.add(label("<br>".join(f"&bull; {html.escape(t)}" for t in self.TIPS), "muted", wrap=True)).setTextFormat(Qt.RichText)
        tips.box.addStretch()
        low.addWidget(act, 3); low.addWidget(tips, 2)
        self.root.addLayout(low, 1)

        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.refresh)
        psutil.cpu_percent(None)
        worker.log.connect(self.on_log)
        worker.result.connect(self.on_result)

    def on_show(self):
        self.refresh()
        self.rebuild_routines()
        self.timer.start()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def run_quick(self, command):
        self.answer.setText("Working on it...")
        self.worker.submit(command, speak=False, tag="home", show=False)

    def on_result(self, tag, text):
        if tag == "home":
            self.answer.setText(text)

    def on_log(self, who, text):
        self.activity.append((who, text))
        self.feed.setText("<br>".join(
            f"<span style='color:{theme.MUTED}'>{w}</span>&nbsp; {html.escape(t[:140])}" for w, t in self.activity))

    def rebuild_routines(self):
        while self.routine_row.count():
            self.routine_row.takeAt(0).widget().deleteLater()
        for name in list(settings.load().get("routines", {}))[:3]:
            self.routine_row.addWidget(button(f"Start {name}", lambda _=False, n=name: self.run_quick(f"start {n} mode"), primary=True))
        self.routine_row.addStretch()

    def refresh(self):
        now = datetime.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
        self.greet.setText(f"Good {part}, {getpass.getuser().capitalize()}")
        self.sub.setText(now.strftime("%A, %B %d  -  %I:%M %p").replace(" 0", " "))
        cpu = psutil.cpu_percent(None)
        self.cpu.show_stat(cpu, f"{cpu:.0f}%", f"{psutil.cpu_count()} cores")
        vm = psutil.virtual_memory()
        self.ram.show_stat(vm.percent, f"{vm.percent:.0f}%", f"{human_size(vm.used)} of {human_size(vm.total)}")
        try:
            du = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        except OSError:
            du = psutil.disk_usage("/")
        self.disk.show_stat(du.percent, f"{du.percent:.0f}%", f"{human_size(du.free)} free")
        bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if bat:
            self.bat.show_stat(bat.percent, f"{bat.percent:.0f}%", "Charging" if bat.power_plugged else "On battery")
        else:
            self.bat.show_stat(0, "Plugged in", "No battery detected")
        pending = [i for i in reminders.snapshot() if not i["done"]]
        pending.sort(key=lambda i: (i["due"] is None, i["due"] or ""))
        if pending:
            lines = []
            for i in pending[:5]:
                when = reminders._when(datetime.fromisoformat(i["due"]), now) if i["due"] else "task"
                lines.append(f"<b>{html.escape(i['text'])}</b><br><span style='color:{theme.MUTED}'>{when}</span>")
            self.upnext.setText("<br><br>".join(lines))
        else:
            self.upnext.setText(f"<span style='color:{theme.MUTED}'>Nothing pending. Say &quot;Nova, remind me to...&quot;</span>")


# ================================================================= Ask NOVA
class AskPage(Page):
    def __init__(self, worker):
        super().__init__("Ask NOVA", "Voice and typed requests show up here. Say \"Nova\" and a command, or type below.")
        self.worker = worker
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        holder = QWidget(); self.col = QVBoxLayout(holder)
        self.col.setContentsMargins(0, 0, 8, 0); self.col.setSpacing(10); self.col.addStretch()
        self.scroll.setWidget(holder)
        self.root.addWidget(self.scroll, 1)
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Ask NOVA or give it a command...")
        self.input.returnPressed.connect(self.send)
        row.addWidget(self.input, 1)
        row.addWidget(button("Send", self.send, primary=True))
        self.root.addLayout(row)
        worker.log.connect(self.add_message)
        self.add_message("NOVA", "Hi! Ask me anything, or tell me what to do on your PC.")

    def add_message(self, who, text):
        bubble = label(text, wrap=True)
        bubble.setProperty("who", "you" if who == "You" else "nova")
        bubble.setMaximumWidth(620)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row = QHBoxLayout()
        if who == "You":
            row.addStretch()
        row.addWidget(bubble)
        if who != "You":
            row.addStretch()
        self.col.insertLayout(self.col.count() - 1, row)
        QTimer.singleShot(30, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.worker.submit(text)


# ================================================================= My PC
class PCPage(Page):
    def __init__(self, worker):
        super().__init__("My PC", "Check on your computer and adjust the basics.")
        self.worker = worker
        row = QHBoxLayout()
        for text, fn in (("Health check", system_tools.health_report), ("Storage report", system_tools.storage_report),
                         ("Find duplicates", system_tools.find_duplicates)):
            row.addWidget(button(text, lambda _=False, f=fn, t=text: self.run(t, f)))
        row.addStretch()
        self.root.addLayout(row)
        mid = QHBoxLayout(); mid.setSpacing(14)
        out = Card("Results")
        self.out = out.add(QTextEdit()); self.out.setReadOnly(True)
        self.out.setPlaceholderText("Run a check to see results here.")
        mid.addWidget(out, 3)
        ctl = Card("Controls")
        form = QFormLayout(); form.setSpacing(12)
        self.vol, self.bri = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        for s in (self.vol, self.bri):
            s.setRange(0, 100)
        self.vol_t, self.bri_t = QTimer(self, singleShot=True, interval=300), QTimer(self, singleShot=True, interval=300)
        self.vol_t.timeout.connect(lambda: self.send("volume", self.vol.value()))
        self.bri_t.timeout.connect(lambda: self.send("brightness", self.bri.value()))
        self.vol.valueChanged.connect(lambda _: self.vol_t.start())
        self.bri.valueChanged.connect(lambda _: self.bri_t.start())
        form.addRow("Volume", self.vol); form.addRow("Brightness", self.bri)
        ctl.box.addLayout(form)
        ctl.add(button("Mute / unmute", lambda: self.worker.submit("mute", False, None, False)))
        self.dark = ctl.add(QCheckBox("Dark mode"))
        self.dark.clicked.connect(lambda on: self.worker.submit("turn on dark mode" if on else "turn on light mode", False, None, False))
        ctl.box.addStretch()
        mid.addWidget(ctl, 2)
        self.root.addLayout(mid, 1)
        procs = Card("Top apps by memory")
        self.table = procs.add(QTableWidget(0, 2))
        self.table.setHorizontalHeaderLabels(["App", "Memory"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setFixedHeight(190)
        self.root.addWidget(procs)
        self.timer = QTimer(self, interval=3000)
        self.timer.timeout.connect(self.refresh_table)
        worker.result.connect(self.on_result)

    def send(self, word, value):
        self.worker.submit(f"set {word} to {value}", False, None, False)

    def on_show(self):
        self.refresh_table(); self.timer.start()
        self.worker.submit("volume", False, "pc_vol", False)
        self.worker.submit("brightness", False, "pc_bri", False)

    def hideEvent(self, e):
        self.timer.stop(); super().hideEvent(e)

    def on_result(self, tag, text):
        m = re.search(r"(\d+) percent", text)
        slider = {"pc_vol": self.vol, "pc_bri": self.bri}.get(tag)
        if not slider:
            return
        slider.blockSignals(True)
        slider.setEnabled(bool(m))
        slider.setToolTip("" if m else "Not available on this PC")
        if m:
            slider.setValue(int(m.group(1)))
        slider.blockSignals(False)

    def run(self, title, fn):
        self.out.append(f"<b>{title}</b>  <span style='color:{theme.MUTED}'>running...</span>")
        run_async(fn, lambda res, t=title: self.out.append(
            f"<b>{t}</b><br>{html.escape(str(res))}<br>"))

    def refresh_table(self):
        mem = {}
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                name = (p.info["name"] or "?").removesuffix(".exe")
                mem[name] = mem.get(name, 0) + p.info["memory_info"].rss
            except (psutil.Error, AttributeError):
                pass
        top = sorted(mem.items(), key=lambda x: -x[1])[:6]
        self.table.setRowCount(len(top))
        for r, (name, rss) in enumerate(top):
            self.table.setItem(r, 0, QTableWidgetItem(name))
            self.table.setItem(r, 1, QTableWidgetItem(human_size(rss)))


# ================================================================= My Files
class FilesPage(Page):
    def __init__(self, worker):
        super().__init__("My Files", "Search by name, type or date: \"invoice last week\", \"latest pdf in downloads\". File contents are never read.")
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Search your files...")
        self.input.returnPressed.connect(self.search)
        row.addWidget(self.input, 1)
        row.addWidget(button("Search", self.search, primary=True))
        self.root.addLayout(row)
        self.status = label("", "muted")
        self.root.addWidget(self.status)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda it: os.startfile(it.data(Qt.UserRole)))
        self.root.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        row2.addWidget(button("Open", self.open_selected))
        row2.addWidget(button("Show in folder", self.reveal_selected))
        row2.addStretch()
        self.root.addLayout(row2)
        self._first = True

    def on_show(self):
        if self._first:
            self._first = False
            self.search()

    def search(self):
        q = self.input.text().strip()
        self.status.setText("Searching..." if q else "Your most recent files")
        run_async(lambda: files.search(files.parse(q or "latest"), limit=40), self.show_results)

    def show_results(self, res):
        self.list.clear()
        if isinstance(res, Exception):
            self.status.setText(f"Search failed: {res}")
            return
        hits, total = res
        self.status.setText(f"{total} match{'es' if total != 1 else ''}" if self.input.text().strip() else "Your most recent files")
        for e in hits:
            item = QListWidgetItem(f"{e.name}\n{e.folder}  -  {ago(e.mtime)}  -  {human_size(e.size)}")
            item.setData(Qt.UserRole, e.path)
            self.list.addItem(item)

    def _path(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def open_selected(self):
        if self._path():
            os.startfile(self._path())

    def reveal_selected(self):
        if self._path():
            files._reveal(self._path())


# ================================================================= Reminders
class RemindersPage(Page):
    def __init__(self, worker):
        super().__init__("Reminders & tasks", "Tick an item to mark it done. Add things like \"call Sam at 5 pm\" or \"buy milk\".")
        self.worker = worker
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Add a reminder or task...")
        self.input.returnPressed.connect(self.add)
        row.addWidget(self.input, 1)
        row.addWidget(button("Add", self.add, primary=True))
        self.root.addLayout(row)
        self.list = QListWidget()
        self.list.itemChanged.connect(self.toggled)
        self.root.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        row2.addWidget(button("Delete selected", self.delete))
        row2.addWidget(button("Clear completed", lambda: self.cmd("clear my completed tasks")))
        row2.addStretch()
        self.root.addLayout(row2)
        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.refresh)

    def on_show(self):
        self.refresh(); self.timer.start()

    def hideEvent(self, e):
        self.timer.stop(); super().hideEvent(e)

    def cmd(self, text):
        self.worker.submit(text, False, None, False)
        QTimer.singleShot(400, self.refresh)

    def add(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.cmd("remind me " + text)

    def toggled(self, item):
        if item.checkState() == Qt.Checked:
            self.cmd(f"mark {item.data(Qt.UserRole)} as done")

    def delete(self):
        item = self.list.currentItem()
        if item:
            self.cmd(f"delete the reminder {item.data(Qt.UserRole)}")

    def refresh(self):
        if self.input.hasFocus() and self.input.text():
            pass  # don't disturb typing; the list below still refreshes
        now = datetime.now()
        items = sorted(reminders.snapshot(), key=lambda i: (i["done"], i["due"] is None, i["due"] or ""))
        self.list.blockSignals(True)
        self.list.clear()
        for i in items:
            when = f"   -   {reminders._when(datetime.fromisoformat(i['due']), now)}" if i["due"] and not i["done"] else ""
            it = QListWidgetItem(i["text"] + when)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if i["done"] else Qt.Unchecked)
            it.setData(Qt.UserRole, i["text"])
            if i["done"]:
                f = it.font(); f.setStrikeOut(True); it.setFont(f)
            self.list.addItem(it)
        self.list.blockSignals(False)


# ================================================================= Memory
class MemoryPage(Page):
    def __init__(self, worker):
        super().__init__("Memory", "NOVA only remembers what you tell it to. These facts are included in requests to your AI provider so it can personalise answers.")
        self.worker = worker
        row = QHBoxLayout()
        self.input = QLineEdit(); self.input.setPlaceholderText("Remember that...  (e.g. my project is the APU assignment)")
        self.input.returnPressed.connect(self.add)
        row.addWidget(self.input, 1)
        row.addWidget(button("Remember", self.add, primary=True))
        self.root.addLayout(row)
        self.list = QListWidget()
        self.root.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        row2.addWidget(button("Forget selected", self.forget))
        row2.addWidget(button("Forget everything", self.forget_all))
        row2.addStretch()
        self.root.addLayout(row2)

    def on_show(self):
        self.refresh()

    def cmd(self, text):
        self.worker.submit(text, False, None, False)
        QTimer.singleShot(400, self.refresh)

    def add(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.cmd("remember that " + text)

    def forget(self):
        item = self.list.currentItem()
        if item:
            self.cmd("forget " + item.text())

    def forget_all(self):
        if memory.snapshot() and QMessageBox.question(self, "Forget everything", "Delete everything NOVA remembers?") == QMessageBox.Yes:
            self.cmd("forget everything")

    def refresh(self):
        self.list.clear()
        self.list.addItems(memory.snapshot())


# ================================================================= Settings
class SettingsPage(Page):
    saved = Signal()

    def __init__(self, worker):
        super().__init__("Settings", "Everything here is optional. Changes apply as soon as you save.")
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        holder = QWidget(); col = QVBoxLayout(holder); col.setContentsMargins(0, 0, 8, 0); col.setSpacing(14)
        scroll.setWidget(holder)
        self.root.addWidget(scroll, 1)

        ai = Card("AI assistant (answers questions and understands free-form requests)")
        f = QFormLayout(); f.setSpacing(10)
        self.provider = QComboBox(); self.provider.addItems(["anthropic", "openai"])
        self.key, self.model, self.base = QLineEdit(), QLineEdit(), QLineEdit()
        self.key.setEchoMode(QLineEdit.Password); self.key.setPlaceholderText("Paste your API key")
        self.model.setPlaceholderText("Leave blank for the default model")
        self.base.setPlaceholderText("Only for OpenAI-compatible services, e.g. https://api.openai.com/v1")
        f.addRow("Provider", self.provider); f.addRow("API key", self.key); f.addRow("Model", self.model); f.addRow("Base URL", self.base)
        ai.box.addLayout(f)
        col.addWidget(ai)

        sp = Card("Spotify (needs Premium and your own free developer app)")
        f = QFormLayout(); f.setSpacing(10)
        self.sp_id, self.sp_secret = QLineEdit(), QLineEdit()
        self.sp_secret.setEchoMode(QLineEdit.Password)
        f.addRow("Client ID", self.sp_id); f.addRow("Client secret", self.sp_secret)
        sp.box.addLayout(f)
        col.addWidget(sp)

        gen = Card("General")
        f = QFormLayout(); f.setSpacing(10)
        self.lang = QLineEdit(); self.lang.setPlaceholderText("en-US")
        f.addRow("Speech language", self.lang)
        gen.box.addLayout(f)
        self.speak = gen.add(QCheckBox("Speak replies out loud"))
        self.floating = gen.add(QCheckBox("Show the floating orb"))
        self.minimized = gen.add(QCheckBox("Start hidden in the system tray"))
        self.autostart = gen.add(QCheckBox("Start NOVA with Windows"))
        if not getattr(__import__("sys"), "frozen", False):
            self.autostart.setEnabled(False)
            self.autostart.setToolTip("Available in the downloadable app")
        col.addWidget(gen)
        col.addStretch()

        row = QHBoxLayout()
        row.addWidget(button("Save", self.save, primary=True))
        row.addWidget(button("Advanced (routines, folders)...", settings.open_config))
        self.msg = label("", "muted")
        row.addWidget(self.msg); row.addStretch()
        self.root.addLayout(row)

    def on_show(self):
        cfg, ui = settings.load(), settings.ui()
        ai = cfg.get("ai", {})
        clean = lambda v: "" if str(v).startswith("PASTE") else v
        self.provider.setCurrentText(ai.get("provider", "anthropic"))
        self.key.setText(clean(ai.get("api_key", "")))
        self.model.setText(ai.get("model", "") if ai.get("model") != "claude-haiku-5-5" else "")
        self.base.setText(ai.get("base_url", ""))
        self.sp_id.setText(clean(cfg.get("spotify_client_id", "")))
        self.sp_secret.setText(clean(cfg.get("spotify_client_secret", "")))
        self.lang.setText(cfg.get("language", "en-US"))
        self.speak.setChecked(ui["speak"]); self.floating.setChecked(ui["floating"]); self.minimized.setChecked(ui["start_minimized"])
        self.autostart.setChecked(settings.autostart_enabled())
        self.msg.setText("")

    def save(self):
        settings.save({
            "language": self.lang.text().strip() or "en-US",
            "ai": {"provider": self.provider.currentText(), "api_key": self.key.text().strip(),
                   "model": self.model.text().strip(), "base_url": self.base.text().strip()},
            "spotify_client_id": self.sp_id.text().strip(), "spotify_client_secret": self.sp_secret.text().strip(),
            "ui": {"speak": self.speak.isChecked(), "floating": self.floating.isChecked(),
                   "start_minimized": self.minimized.isChecked()},
        })
        if self.autostart.isEnabled():
            settings.set_autostart(self.autostart.isChecked())
        self.msg.setText("Saved.")
        self.saved.emit()
