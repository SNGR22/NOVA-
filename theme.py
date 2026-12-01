"""NOVA's look: dark, glassy, blue-to-purple accent."""
BG, PANEL, PANEL2, BORDER = "#0a0d13", "#111623", "#171d2d", "#212a3d"
TEXT, MUTED = "#e8ebf3", "#8791a8"
BLUE, PURPLE, GREEN, AMBER, RED = "#4c8dff", "#8b5cf6", "#34d399", "#fbbf24", "#f87171"
STATE_COLORS = {"loading": MUTED, "listening": BLUE, "thinking": AMBER, "speaking": GREEN, "paused": "#5b6478"}
STATE_TEXT = {"loading": "Starting up...", "listening": "Listening for 'Nova'", "thinking": "Thinking...",
              "speaking": "Speaking...", "paused": "Listening paused"}

_QSS = """
* { font-family: "Segoe UI", "Inter", "Open Sans", sans-serif; font-size: 13px; color: @TEXT; }
#root, #pages { background: @BG; }
#sidebar { background: #0d111a; border-right: 1px solid @BORDER; }
QFrame#card { background: @PANEL; border: 1px solid @BORDER; border-radius: 14px; }
QLabel { background: transparent; }
QLabel#h1 { font-size: 26px; font-weight: 600; }
QLabel#h2 { font-size: 14px; font-weight: 600; }
QLabel#big { font-size: 26px; font-weight: 600; }
QLabel#muted { color: @MUTED; }
QLabel[who="you"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 @BLUE, stop:1 @PURPLE);
                    border-radius: 14px; padding: 10px 14px; }
QLabel[who="nova"] { background: @PANEL2; border: 1px solid @BORDER; border-radius: 14px; padding: 10px 14px; }
QPushButton { background: @PANEL2; border: 1px solid @BORDER; border-radius: 10px; padding: 8px 14px; }
QPushButton:hover { border-color: @BLUE; }
QPushButton:pressed { background: @BORDER; }
QPushButton:disabled { color: #566077; }
QPushButton#primary { border: none; color: white; font-weight: 600;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 @BLUE, stop:1 @PURPLE); }
QPushButton#primary:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #6aa0ff, stop:1 #9d78f8); }
QPushButton#nav { text-align: left; padding: 11px 16px; border: none; border-radius: 10px;
                  background: transparent; color: @MUTED; font-size: 14px; }
QPushButton#nav:hover { background: #141a28; color: @TEXT; }
QPushButton#nav:checked { background: @PANEL2; color: @TEXT; border-left: 3px solid @BLUE; }
QLineEdit, QTextEdit, QListWidget, QTableWidget, QComboBox {
    background: @PANEL2; border: 1px solid @BORDER; border-radius: 10px; padding: 7px 10px; selection-background-color: @BLUE; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border-color: @BLUE; }
QListWidget::item { padding: 7px 6px; border-radius: 6px; }
QListWidget::item:selected { background: #1f2a44; }
QHeaderView::section { background: @PANEL; color: @MUTED; border: none; padding: 6px; }
QTableWidget { gridline-color: @BORDER; }
QComboBox QAbstractItemView { background: @PANEL2; border: 1px solid @BORDER; selection-background-color: @BLUE; }
QProgressBar { background: @PANEL2; border: none; border-radius: 3px; }
QProgressBar::chunk { border-radius: 3px; background: @BLUE; }
QSlider::groove:horizontal { height: 6px; background: @PANEL2; border-radius: 3px; }
QSlider::sub-page:horizontal { background: @BLUE; border-radius: 3px; }
QSlider::handle:horizontal { width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; background: white; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid @BORDER; background: @PANEL2; }
QCheckBox::indicator:checked { background: @BLUE; border-color: @BLUE; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2a3550; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QMenu { background: @PANEL; border: 1px solid @BORDER; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected { background: #1f2a44; }
QFrame#panel { background: rgba(17, 22, 35, 245); border: 1px solid @BORDER; border-radius: 16px; }
QToolTip { background: @PANEL2; color: @TEXT; border: 1px solid @BORDER; padding: 4px; }
"""
QSS = _QSS
for _k, _v in {"@BG": BG, "@PANEL2": PANEL2, "@PANEL": PANEL, "@BORDER": BORDER, "@TEXT": TEXT, "@MUTED": MUTED,
               "@BLUE": BLUE, "@PURPLE": PURPLE}.items():
    QSS = QSS.replace(_k, _v)
