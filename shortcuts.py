"""Quick shortcuts: apps, folders, websites and NOVA commands. Add, rename, rearrange, remove, or give them a key."""
import os
import shutil
import sys
import webbrowser

from PySide6.QtCore import QFileInfo, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QKeySequenceEdit, QMenu, QPushButton, QToolButton, QWidget)

import settings

DEFAULTS = [
    {"name": "VS Code", "type": "app", "target": "visual studio code", "hotkey": ""},
    {"name": "Chrome", "type": "app", "target": "chrome", "hotkey": ""},
    {"name": "Discord", "type": "app", "target": "discord", "hotkey": ""},
    {"name": "Spotify", "type": "app", "target": "spotify", "hotkey": ""},
    {"name": "Calculator", "type": "app", "target": "calculator", "hotkey": ""},
    {"name": "Notepad", "type": "app", "target": "notepad", "hotkey": ""},
    {"name": "Files", "type": "app", "target": "file explorer", "hotkey": ""},
    {"name": "Recycle Bin", "type": "folder", "target": "shell:RecycleBinFolder", "hotkey": ""},
]
KINDS = [("Application", "app"), ("Folder", "folder"), ("Website", "url"), ("NOVA command", "command")]
BADGES = ["#5b8cff", "#8b5cf6", "#22c55e", "#f59e0b", "#ec4899", "#06b6d4", "#ef4444", "#64748b"]


def load():
    return [dict(s) for s in (settings.load().get("shortcuts") or DEFAULTS)]


def _badge(name, size=40):
    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(BADGES[sum(map(ord, name)) % len(BADGES)]))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 10, 10)
    p.setPen(QColor("white"))
    f = QFont(); f.setBold(True); f.setPixelSize(int(size * 0.45)); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, (name[:1] or "?").upper())
    p.end()
    return QIcon(pm)


def icon_for(sc):
    """The real Windows icon for apps and folders where possible, otherwise a coloured letter badge."""
    if sys.platform != "win32":
        return _badge(sc["name"])
    from PySide6.QtWidgets import QFileIconProvider

    prov, target, ico = QFileIconProvider(), sc["target"], QIcon()
    if sc["type"] == "app":
        import skills

        apps = skills._app_index()
        key = next((k for k in apps if target.lower() == k or target.lower() in k), None)
        exe = skills.BUILTIN_APPS.get(target.lower())
        path = str(apps[key]) if key else (shutil.which(exe) if exe and exe.endswith(".exe") else target)
        if path and os.path.exists(path):
            ico = prov.icon(QFileInfo(path))
    elif sc["type"] == "folder" and os.path.isdir(os.path.expanduser(target)):
        ico = prov.icon(QFileIconProvider.Folder)
    return ico if not ico.isNull() else _badge(sc["name"])


class ShortcutDialog(QDialog):
    def __init__(self, parent, sc=None):
        super().__init__(parent)
        self.setWindowTitle("Shortcut")
        self.setMinimumWidth(460)
        sc = sc or {"name": "", "type": "app", "target": "", "hotkey": ""}
        form = QFormLayout(self)
        self.name = QLineEdit(sc["name"])
        self.kind = QComboBox()
        for text, key in KINDS:
            self.kind.addItem(text, key)
        self.kind.setCurrentIndex(max(0, [k for _, k in KINDS].index(sc["type"])))
        self.target = QLineEdit(sc["target"])
        self.target.setPlaceholderText("App name, folder path, web address or command")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse)
        row = QHBoxLayout(); row.addWidget(self.target, 1); row.addWidget(browse)
        self.hotkey = QKeySequenceEdit(QKeySequence(sc.get("hotkey", "")))
        form.addRow("Name", self.name); form.addRow("Type", self.kind); form.addRow("Target", row)
        form.addRow("Keyboard shortcut", self.hotkey)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def browse(self):
        if self.kind.currentData() == "folder":
            path = QFileDialog.getExistingDirectory(self, "Choose a folder")
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Choose a file or program")
        if path:
            self.target.setText(path)
            if not self.name.text():
                self.name.setText(os.path.splitext(os.path.basename(path))[0])

    def result_item(self):
        return {"name": self.name.text().strip() or self.target.text().strip(), "type": self.kind.currentData(),
                "target": self.target.text().strip(), "hotkey": self.hotkey.keySequence().toString()}


class ShortcutBar(QWidget):
    def __init__(self, worker, window, on_message=lambda text: None):
        super().__init__()
        self.worker, self.window, self.say = worker, window, on_message
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(4)
        self._keys = []
        self.refresh()

    def save(self, items):
        settings.save({"shortcuts": items})
        self.refresh()

    def refresh(self):
        while self.row.count():
            item = self.row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for s in self._keys:
            s.setEnabled(False); s.deleteLater()
        self._keys = []
        for i, sc in enumerate(load()):
            b = QToolButton()
            b.setObjectName("shortcut")
            b.setText(sc["name"]); b.setIcon(icon_for(sc)); b.setIconSize(QSize(34, 34))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{sc['name']}  ({sc['hotkey']})" if sc.get("hotkey") else sc["name"])
            b.setMinimumWidth(70)
            b.clicked.connect(lambda _=False, s=sc: self.launch(s))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, i=i, b=b: self.menu(i, b.mapToGlobal(pos)))
            self.row.addWidget(b)
            if sc.get("hotkey"):
                key = QShortcut(QKeySequence(sc["hotkey"]), self.window)
                key.setContext(Qt.ApplicationShortcut)
                key.activated.connect(lambda s=sc: self.launch(s))
                self._keys.append(key)
        add = QToolButton(); add.setObjectName("shortcut"); add.setText("Add"); add.setIcon(_badge("+"))
        add.setIconSize(QSize(34, 34)); add.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); add.setMinimumWidth(70)
        add.setCursor(Qt.PointingHandCursor); add.clicked.connect(self.add)
        self.row.addWidget(add)
        self.row.addStretch()

    def add(self):
        dlg = ShortcutDialog(self.window)
        if dlg.exec():
            self.save(load() + [dlg.result_item()])

    def menu(self, i, pos):
        items = load()
        m = QMenu(self)
        m.addAction("Edit...", lambda: self.edit(i))
        left = m.addAction("Move left", lambda: self.move(i, -1)); left.setEnabled(i > 0)
        right = m.addAction("Move right", lambda: self.move(i, 1)); right.setEnabled(i < len(items) - 1)
        m.addSeparator()
        m.addAction("Remove", lambda: self.save([s for j, s in enumerate(items) if j != i]))
        m.exec(pos)

    def edit(self, i):
        items = load()
        dlg = ShortcutDialog(self.window, items[i])
        if dlg.exec():
            items[i] = dlg.result_item()
            self.save(items)

    def move(self, i, d):
        items = load()
        items[i], items[i + d] = items[i + d], items[i]
        self.save(items)

    def launch(self, sc):
        kind, target = sc["type"], sc["target"]
        try:
            if kind == "app":
                self.say(f"Opening {sc['name']}...")
                self.worker.submit(f"open {target}", False, "shortcut", False)
            elif kind == "folder":
                os.startfile(os.path.expanduser(target)); self.say(f"Opened {sc['name']}.")
            elif kind == "url":
                webbrowser.open(target if "://" in target else "https://" + target); self.say(f"Opened {sc['name']}.")
            else:
                self.worker.submit(target, True, None, True)
        except OSError as e:
            self.say(f"Couldn't open {sc['name']}: {e}")
