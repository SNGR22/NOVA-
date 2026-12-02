"""Settings, organised into tabs. Everything saves to config.json and applies straight away."""
import sys
import webbrowser

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QSlider, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

import ai
import avatar
import settings
import theme
import updater
from pages import Page, button
from version import VERSION
from widgets import Card, label, run_async


def _tab(*cards):
    inner = QWidget()
    col = QVBoxLayout(inner)
    col.setContentsMargins(0, 12, 8, 0); col.setSpacing(14)
    for c in cards:
        col.addWidget(c)
    col.addStretch()
    scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(inner)
    return scroll


def _key(mapping, value):
    return next((k for k, v in mapping.items() if v.lower() == str(value).lower()), next(iter(mapping)))


class SettingsPage(Page):
    changed = Signal()

    def __init__(self, worker):
        super().__init__("Settings", "Changes apply as soon as you save them.")
        self.worker = worker
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        self._build_general(); self._build_appearance(); self._build_avatar(); self._build_voice()
        self._build_personality(); self._build_ai(); self._build_updates()
        worker.voices_ready.connect(self.fill_voices)

    def _save_row(self, handler, extra=None):
        row = QHBoxLayout()
        row.addWidget(button("Save", handler, primary=True))
        if extra:
            row.addWidget(extra)
        msg = label("", "muted")
        row.addWidget(msg); row.addStretch()
        box = QWidget(); box.setLayout(row)
        box.msg = msg
        return box

    # ---------------------------------------------------------------- General
    def _build_general(self):
        c = Card("General")
        f = QFormLayout(); f.setSpacing(10)
        self.lang = QLineEdit(); self.lang.setPlaceholderText("en-US")
        f.addRow("Speech language", self.lang)
        c.box.addLayout(f)
        self.speak = c.add(QCheckBox("Speak replies out loud"))
        self.floating = c.add(QCheckBox("Show the floating orb"))
        self.minimized = c.add(QCheckBox("Start hidden in the system tray"))
        self.autostart = c.add(QCheckBox("Start NOVA with Windows"))
        if not getattr(sys, "frozen", False):
            self.autostart.setEnabled(False); self.autostart.setToolTip("Available in the downloadable app")
        self.gen_save = self._save_row(self.save_general, button("Advanced (routines, folders)...", settings.open_config))
        c.add(self.gen_save)
        self.tabs.addTab(_tab(c), "General")

    def save_general(self):
        settings.save({"language": self.lang.text().strip() or "en-US",
                       "ui": {"speak": self.speak.isChecked(), "floating": self.floating.isChecked(),
                              "start_minimized": self.minimized.isChecked()}})
        if self.autostart.isEnabled():
            settings.set_autostart(self.autostart.isChecked())
        self.gen_save.msg.setText("Saved.")
        self.changed.emit()

    # ---------------------------------------------------------------- Appearance
    def _build_appearance(self):
        c = Card("Appearance")
        f = QFormLayout(); f.setSpacing(10)
        self.theme_box = QComboBox(); self.theme_box.addItems(list(theme.THEMES))
        self.accent = None
        self.accent_btn = button("Choose accent colour...", self.pick_accent)
        reset = button("Use theme colour", self.reset_accent)
        row = QHBoxLayout(); row.addWidget(self.accent_btn); row.addWidget(reset); row.addStretch()
        f.addRow("Theme", self.theme_box); f.addRow("Accent", row)
        c.box.addLayout(f)
        self.animations = c.add(QCheckBox("Animations (blinking, pulsing, waveform)"))
        self.show_avatar = c.add(QCheckBox("Show the avatar on the Home page"))
        self.app_save = self._save_row(self.save_appearance)
        c.add(self.app_save)
        self.tabs.addTab(_tab(c), "Appearance")

    def pick_accent(self):
        col = QColorDialog.getColor(QColor(self.accent or theme.BLUE), self, "Accent colour")
        if col.isValid():
            self.accent = col.name()
            self.accent_btn.setText(f"Accent: {self.accent}")

    def reset_accent(self):
        self.accent = None
        self.accent_btn.setText("Choose accent colour...")

    def save_appearance(self):
        settings.save({"ui": {"theme": self.theme_box.currentText(), "accent": self.accent,
                              "animations": self.animations.isChecked(), "show_avatar": self.show_avatar.isChecked()}})
        self.app_save.msg.setText("Saved.")
        self.changed.emit()

    # ---------------------------------------------------------------- Avatar
    def _build_avatar(self):
        c = Card("Your assistant")
        row = QHBoxLayout(); row.setSpacing(18)
        self.preview = avatar.AvatarWidget(avatar.current_params())
        self.preview.setMinimumSize(250, 330)
        row.addWidget(self.preview)
        f = QFormLayout(); f.setSpacing(10)
        self.a_preset = QComboBox(); self.a_preset.addItems(list(avatar.PRESETS))
        self.a_build = QComboBox(); self.a_build.addItems(list(avatar.BUILDS))
        self.a_skin = QComboBox(); self.a_skin.addItems(list(avatar.SKIN_TONES))
        self.a_hairstyle = QComboBox(); self.a_hairstyle.addItems(avatar.HAIR_STYLES)
        self.a_hair = QComboBox(); self.a_hair.addItems(list(avatar.HAIR_COLORS))
        self.a_eyes = QComboBox(); self.a_eyes.addItems(list(avatar.EYE_COLORS))
        self.a_outfit = QComboBox(); self.a_outfit.addItems(list(avatar.OUTFIT_COLORS))
        self.a_outstyle = QComboBox(); self.a_outstyle.addItems(avatar.OUTFIT_STYLES)
        self.a_glasses = QCheckBox("Glasses")
        for text, w in (("Character", self.a_preset), ("Build", self.a_build), ("Skin", self.a_skin), ("Hairstyle", self.a_hairstyle),
                        ("Hair colour", self.a_hair), ("Eye colour", self.a_eyes), ("Outfit colour", self.a_outfit),
                        ("Outfit style", self.a_outstyle)):
            f.addRow(text, w)
        f.addRow("", self.a_glasses)
        row.addLayout(f, 1)
        c.box.addLayout(row)
        self.a_preset.activated.connect(lambda _: self.load_preset(self.a_preset.currentText()))
        for w in (self.a_build, self.a_skin, self.a_hairstyle, self.a_hair, self.a_eyes, self.a_outfit, self.a_outstyle):
            w.activated.connect(lambda _: self.update_preview())
        self.a_glasses.toggled.connect(lambda _: self.update_preview())
        talk = button("Preview speaking", self.preview_talk)
        self.av_save = self._save_row(self.save_avatar, talk)
        c.add(self.av_save)
        self.tabs.addTab(_tab(c), "Avatar")

    def load_preset(self, name, prm=None):
        prm = prm or avatar.PRESETS[name]
        self.a_preset.setCurrentText(name)
        self.a_build.setCurrentText(_key(avatar.BUILDS, prm["build"]))
        self.a_skin.setCurrentText(_key(avatar.SKIN_TONES, prm["skin"]))
        self.a_hairstyle.setCurrentText(prm["hair_style"])
        self.a_hair.setCurrentText(_key(avatar.HAIR_COLORS, prm["hair"]))
        self.a_eyes.setCurrentText(_key(avatar.EYE_COLORS, prm["eyes"]))
        self.a_outfit.setCurrentText(_key(avatar.OUTFIT_COLORS, prm["outfit"]))
        self.a_outstyle.setCurrentText(prm["outfit_style"])
        self.a_glasses.setChecked(bool(prm.get("glasses")))
        self.update_preview()

    def chosen(self):
        return dict(build=avatar.BUILDS[self.a_build.currentText()], skin=avatar.SKIN_TONES[self.a_skin.currentText()],
                    hair=avatar.HAIR_COLORS[self.a_hair.currentText()], hair_style=self.a_hairstyle.currentText(),
                    eyes=avatar.EYE_COLORS[self.a_eyes.currentText()], outfit=avatar.OUTFIT_COLORS[self.a_outfit.currentText()],
                    outfit_style=self.a_outstyle.currentText(), glasses=self.a_glasses.isChecked())

    def update_preview(self):
        self.preview.set_params(self.chosen())

    def preview_talk(self):
        self.preview.set_state("speaking")
        QTimer.singleShot(3000, lambda: self.preview.set_state("idle"))

    def save_avatar(self):
        settings.save({"avatar": {"preset": self.a_preset.currentText(), "custom": self.chosen()}}, replace=("avatar",))
        self.av_save.msg.setText("Saved.")
        self.changed.emit()

    # ---------------------------------------------------------------- Voice
    def _build_voice(self):
        c = Card("Voice")
        f = QFormLayout(); f.setSpacing(10)
        self.voice = QComboBox()
        self.rate = QSlider(Qt.Horizontal); self.rate.setRange(100, 280); self.rate.setValue(190)
        self.rate_lbl = label("190 words/min", "muted")
        self.rate.valueChanged.connect(lambda v: self.rate_lbl.setText(f"{v} words/min"))
        rr = QHBoxLayout(); rr.addWidget(self.rate, 1); rr.addWidget(self.rate_lbl)
        f.addRow("Voice", self.voice); f.addRow("Speed", rr)
        c.box.addLayout(f)
        c.add(label("These are the voices installed in Windows. Add more in Windows Settings under Time & language, then Speech.", "muted", wrap=True))
        self.v_save = self._save_row(self.save_voice, button("Preview", self.preview_voice))
        c.add(self.v_save)
        self.tabs.addTab(_tab(c), "Voice")

    def fill_voices(self):
        saved = settings.load().get("voice", {})
        self.voice.clear()
        for vid, name in self.worker.voices:
            self.voice.addItem(name, vid)
        if not self.worker.voices:
            self.voice.addItem("Voices appear once NOVA has finished starting", None)
        i = self.voice.findData(saved.get("id"))
        if i >= 0:
            self.voice.setCurrentIndex(i)
        self.rate.setValue(int(saved.get("rate", 190)))

    def preview_voice(self):
        if self.voice.currentData():
            self.worker.preview_voice(self.voice.currentData(), self.rate.value())

    def save_voice(self):
        settings.save({"voice": {"id": self.voice.currentData(), "rate": self.rate.value()}})
        self.worker.apply_voice()
        self.v_save.msg.setText("Saved.")

    # ---------------------------------------------------------------- Personality
    def _build_personality(self):
        c = Card("Personality")
        f = QFormLayout(); f.setSpacing(10)
        self.style = QComboBox(); self.style.addItems(list(ai.PERSONALITIES))
        f.addRow("Style", self.style)
        c.box.addLayout(f)
        c.add(label("Anything else about how NOVA should talk to you:", "muted"))
        self.custom = c.add(QTextEdit()); self.custom.setFixedHeight(90)
        self.custom.setPlaceholderText("e.g. Keep answers short. Call me Sam.")
        c.add(label("This shapes NOVA's AI answers. Built-in replies like \"Opening Chrome\" stay the same.", "muted", wrap=True))
        self.p_save = self._save_row(self.save_personality)
        c.add(self.p_save)
        self.tabs.addTab(_tab(c), "Personality")

    def save_personality(self):
        settings.save({"personality": {"style": self.style.currentText(), "custom": self.custom.toPlainText().strip()}})
        self.p_save.msg.setText("Saved.")

    # ---------------------------------------------------------------- AI and Spotify
    def _build_ai(self):
        c = Card("AI assistant (answers questions and understands free-form requests)")
        f = QFormLayout(); f.setSpacing(10)
        self.provider = QComboBox(); self.provider.addItems(["anthropic", "openai"])
        self.key, self.model, self.base = QLineEdit(), QLineEdit(), QLineEdit()
        self.key.setEchoMode(QLineEdit.Password); self.key.setPlaceholderText("Paste your API key")
        self.model.setPlaceholderText("Leave blank for the default model")
        self.base.setPlaceholderText("Only for OpenAI-compatible services, e.g. https://api.openai.com/v1")
        f.addRow("Provider", self.provider); f.addRow("API key", self.key); f.addRow("Model", self.model); f.addRow("Base URL", self.base)
        c.box.addLayout(f)
        s = Card("Spotify (needs Premium and your own free developer app)")
        f = QFormLayout(); f.setSpacing(10)
        self.sp_id, self.sp_secret = QLineEdit(), QLineEdit()
        self.sp_secret.setEchoMode(QLineEdit.Password)
        f.addRow("Client ID", self.sp_id); f.addRow("Client secret", self.sp_secret)
        s.box.addLayout(f)
        self.ai_save = self._save_row(self.save_ai)
        s.add(self.ai_save)
        self.tabs.addTab(_tab(c, s), "AI & Spotify")

    def save_ai(self):
        settings.save({"ai": {"provider": self.provider.currentText(), "api_key": self.key.text().strip(),
                              "model": self.model.text().strip(), "base_url": self.base.text().strip()},
                       "spotify_client_id": self.sp_id.text().strip(), "spotify_client_secret": self.sp_secret.text().strip()})
        self.ai_save.msg.setText("Saved.")

    # ---------------------------------------------------------------- Updates
    def _build_updates(self):
        c = Card("Updates")
        c.add(label(f"NOVA version {VERSION}"))
        f = QFormLayout(); f.setSpacing(10)
        self.repo = QLineEdit(); self.repo.setPlaceholderText(updater.DEFAULT_REPO)
        self.prerel = QCheckBox("Include pre-releases")
        f.addRow("GitHub repository", self.repo)
        c.box.addLayout(f)
        c.add(self.prerel)
        self.up_msg = c.add(label("", "muted", wrap=True))
        row = QHBoxLayout()
        row.addWidget(button("Check for updates", self.check, primary=True))
        self.open_btn = button("Open release page", lambda: webbrowser.open(self.url))
        self.open_btn.hide(); self.url = ""
        row.addWidget(self.open_btn); row.addStretch()
        c.box.addLayout(row)
        c.add(label("NOVA checks GitHub for newer releases when it starts. Downloads are never installed automatically.", "muted", wrap=True))
        self.tabs.addTab(_tab(c), "Updates")

    def check(self):
        settings.save({"update_repo": self.repo.text().strip() or updater.DEFAULT_REPO, "include_prereleases": self.prerel.isChecked()})
        self.up_msg.setText("Checking...")
        run_async(lambda: updater.check(self.repo.text().strip() or None, self.prerel.isChecked()), self.checked)

    def checked(self, res):
        self.open_btn.hide()
        if isinstance(res, Exception):
            self.up_msg.setText(f"Couldn't check for updates: {res}")
        elif res:
            self.url = res["url"]
            self.up_msg.setText(f"Version {res['version']} is available. {res['notes']}")
            self.open_btn.show()
        else:
            self.up_msg.setText(f"You're up to date (version {VERSION}).")

    # ---------------------------------------------------------------- loading current values
    def on_show(self):
        cfg, ui = settings.load(), settings.ui()
        clean = lambda v: "" if str(v).startswith("PASTE") else v
        self.lang.setText(cfg.get("language", "en-US"))
        self.speak.setChecked(ui["speak"]); self.floating.setChecked(ui["floating"]); self.minimized.setChecked(ui["start_minimized"])
        self.autostart.setChecked(settings.autostart_enabled())
        self.theme_box.setCurrentText(ui["theme"]); self.accent = ui["accent"]
        self.accent_btn.setText(f"Accent: {self.accent}" if self.accent else "Choose accent colour...")
        self.animations.setChecked(ui["animations"]); self.show_avatar.setChecked(ui["show_avatar"])
        av = cfg.get("avatar", {})
        self.load_preset(av.get("preset", "Aria"), avatar.current_params(cfg))
        self.fill_voices()
        pers = cfg.get("personality", {})
        self.style.setCurrentText(pers.get("style", "Friendly")); self.custom.setPlainText(pers.get("custom", ""))
        a = cfg.get("ai", {})
        self.provider.setCurrentText(a.get("provider", "anthropic")); self.key.setText(clean(a.get("api_key", "")))
        self.model.setText("" if a.get("model") == "claude-haiku-5-5" else a.get("model", "")); self.base.setText(a.get("base_url", ""))
        self.sp_id.setText(clean(cfg.get("spotify_client_id", ""))); self.sp_secret.setText(clean(cfg.get("spotify_client_secret", "")))
        self.repo.setText(cfg.get("update_repo", "")); self.prerel.setChecked(cfg.get("include_prereleases", True))
