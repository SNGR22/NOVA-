"""The conversation view, shared by the Home page and the Ask NOVA page."""
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from widgets import label


class ChatView(QScrollArea):
    def __init__(self, worker):
        super().__init__()
        self.setWidgetResizable(True)
        holder = QWidget()
        self.col = QVBoxLayout(holder)
        self.col.setContentsMargins(0, 0, 8, 0)
        self.col.setSpacing(8)
        self.col.addStretch()
        self.setWidget(holder)
        for who, text, when in worker.history:
            self.add(who, text, when)
        if not worker.history:
            self.add("NOVA", "Hi! Ask me anything, or tell me what to do on your PC.", datetime.now().strftime("%I:%M %p").lstrip("0"))
        worker.log.connect(lambda who, text: self.add(who, text, datetime.now().strftime("%I:%M %p").lstrip("0")))

    def add(self, who, text, when=""):
        mine = who == "You"
        bubble = label(text, wrap=True)
        bubble.setProperty("who", "you" if mine else "nova")
        bubble.setMaximumWidth(560)
        bubble.setMinimumWidth(min(560, bubble.fontMetrics().horizontalAdvance(text) + 40))
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        stamp = label(when, "muted")
        stamp.setStyleSheet("font-size: 11px;")
        box = QVBoxLayout()
        box.setSpacing(2)
        box.addWidget(bubble, 0, Qt.AlignRight if mine else Qt.AlignLeft)
        box.addWidget(stamp, 0, Qt.AlignRight if mine else Qt.AlignLeft)
        row = QHBoxLayout()
        if mine:
            row.addStretch()
        row.addLayout(box)
        if not mine:
            row.addStretch()
        self.col.insertLayout(self.col.count() - 1, row)
        QTimer.singleShot(30, lambda: self.verticalScrollBar().setValue(self.verticalScrollBar().maximum()))
