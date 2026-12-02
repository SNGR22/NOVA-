"""
NOVA's customisable character. The look is described by plain parameters (skin, hair, eyes, outfit...),
so new characters, hairstyles and outfits are just new entries or new drawing functions here.
It is drawn live with Qt, so it can blink, breathe, change expression and move its mouth while NOVA speaks.
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

import theme

SKIN_TONES = {"Porcelain": "#f6dccb", "Light": "#f0cfb6", "Warm": "#e3b896", "Tan": "#c99874", "Brown": "#a56e4c", "Deep": "#7a4b33", "Android": "#9aa7bd"}
HAIR_COLORS = {"Black": "#17171c", "Brown": "#3a241b", "Chestnut": "#6b3f2a", "Blonde": "#d9b36a", "Red": "#a3402a",
               "Silver": "#c7d0e4", "Blue": "#3f6bd9", "Purple": "#7a4bd1", "Pink": "#e06ea8"}
EYE_COLORS = {"Brown": "#5a3a22", "Hazel": "#8a6a2f", "Green": "#3f8f5a", "Blue": "#4c8dff", "Grey": "#8a97a8", "Cyan": "#22d3ee", "Violet": "#9b6bff"}
OUTFIT_COLORS = {"Midnight": "#241c40", "Violet": "#4b3a8c", "Navy": "#1d2b4a", "Charcoal": "#26282e", "Forest": "#1f4a3a", "Crimson": "#6a1f35", "Snow": "#d8dde8"}
HAIR_STYLES = ["long", "bob", "short", "ponytail", "bun", "none"]
OUTFIT_STYLES = ["jacket", "tee", "hoodie"]
BUILDS = {"Feminine": "f", "Masculine": "m", "Neutral": "n"}

PRESETS = {
    "Aria": dict(build="f", skin="#f0cfb6", hair="#2a1a16", hair_style="long", eyes="#5a3a22", outfit="#241c40", outfit_style="jacket", glasses=False),
    "Luna": dict(build="f", skin="#f6dccb", hair="#c7d0e4", hair_style="bob", eyes="#4c8dff", outfit="#4b3a8c", outfit_style="jacket", glasses=False),
    "Kai": dict(build="m", skin="#c99874", hair="#17171c", hair_style="short", eyes="#3a2a20", outfit="#1d2b4a", outfit_style="tee", glasses=False),
    "Echo": dict(build="n", skin="#9aa7bd", hair="#1b1d26", hair_style="none", eyes="#22d3ee", outfit="#14141f", outfit_style="hoodie", glasses=False),
}


def _c(x):
    return QColor(x)


def _shade(color, f):
    c = QColor(color)
    return c.darker(int(100 * f)) if f > 1 else c.lighter(int(100 / f))


class Anim:
    """What the face is doing right now (all 0..1 unless noted)."""
    def __init__(self):
        self.t = 0.0
        self.blink = 0.0       # 1 = eyes closed
        self.mouth = 0.0       # mouth openness
        self.smile = 0.3
        self.brow = 0.0        # raise (+) / lower (-)
        self.look = (0.0, 0.0)  # where the eyes point
        self.aura = None       # state colour
        self.thinking = False


def draw(p, prm, a, w, h, crop=None):
    """Draw the character into a w x h area. crop=(x, y, width) zooms to part of the 1000x1250 canvas."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    cx, cy, cw = crop or (0, 0, 1000)
    s = w / cw
    p.scale(s, s)
    p.translate(-cx, -cy)
    breath = math.sin(a.t * 1.3) * 4
    sway = math.sin(a.t * 0.7) * 1.2
    f = prm["build"] == "f"
    m = prm["build"] == "m"
    skin, hair = _c(prm["skin"]), _c(prm["hair"])
    NO = Qt.NoPen

    # soft glow behind the character
    if a.aura:
        g = QRadialGradient(QPointF(500, 560), 520)
        c0 = QColor(a.aura); c0.setAlpha(70 + int(25 * math.sin(a.t * 2)))
        c1 = QColor(a.aura); c1.setAlpha(0)
        g.setColorAt(0, c0); g.setColorAt(1, c1)
        p.setPen(NO); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(500, 560), 520, 560)

    def hair_back():
        st = prm["hair_style"]
        p.setPen(NO)
        g = QLinearGradient(0, 250, 0, 950); g.setColorAt(0, hair.lighter(120)); g.setColorAt(1, hair.darker(115))
        p.setBrush(QBrush(g))
        path = QPainterPath()
        if st == "long":
            path.moveTo(500, 238); path.cubicTo(250, 232, 235, 520, 262, 700)
            path.cubicTo(272, 860, 235, 960, 300, 1030); path.lineTo(700, 1030)
            path.cubicTo(765, 960, 728, 860, 738, 700); path.cubicTo(765, 520, 750, 232, 500, 238)
        elif st == "bob":
            path.moveTo(500, 238); path.cubicTo(262, 236, 252, 520, 272, 700)
            path.cubicTo(280, 760, 330, 770, 360, 735); path.lineTo(640, 735)
            path.cubicTo(670, 770, 720, 760, 728, 700); path.cubicTo(748, 520, 738, 236, 500, 238)
        elif st == "ponytail":
            path.moveTo(650, 300); path.cubicTo(790, 300, 880, 440, 840, 640)
            path.cubicTo(820, 740, 770, 770, 730, 720); path.cubicTo(790, 600, 740, 470, 640, 400)
            path.closeSubpath()
        elif st == "bun":
            path.addEllipse(QPointF(500, 205), 78, 70)
        elif st == "short":
            path.moveTo(500, 240); path.cubicTo(300, 236, 310, 430, 322, 470); path.lineTo(678, 470)
            path.cubicTo(690, 430, 700, 236, 500, 240)
        if not path.isEmpty():
            p.drawPath(path)

    def torso():
        p.save()
        p.translate(0, breath)
        col = _c(prm["outfit"]); st = prm["outfit_style"]
        if st == "hoodie":  # hood sitting behind the neck
            hood = QPainterPath(); hood.moveTo(330, 800); hood.cubicTo(330, 690, 670, 690, 670, 800); hood.closeSubpath()
            p.setPen(NO); p.setBrush(_shade(col, 1.5)); p.drawPath(hood)
        body = QPainterPath()
        body.moveTo(95, 1260); body.cubicTo(95, 990, 220, 835, 400, 792); body.lineTo(600, 792)
        body.cubicTo(780, 835, 905, 990, 905, 1260); body.closeSubpath()
        g = QLinearGradient(0, 790, 0, 1250); g.setColorAt(0, col.lighter(125)); g.setColorAt(1, col.darker(130))
        p.setPen(NO); p.setBrush(QBrush(g)); p.drawPath(body)
        neck = _shade(skin, 1.08)
        if st == "jacket":
            inner = _c("#14141d" if QColor(prm["outfit"]).lightness() < 150 else "#eef0f6")
            tee = QPainterPath(); tee.moveTo(425, 792); tee.lineTo(500, 1000); tee.lineTo(575, 792); tee.closeSubpath()
            p.setBrush(inner); p.drawPath(tee)
            v = QPainterPath(); v.moveTo(440, 792); v.lineTo(500, 905); v.lineTo(560, 792); v.closeSubpath()
            p.setBrush(neck); p.drawPath(v)
            p.setPen(QPen(col.lighter(165), 4)); p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(405, 800), QPointF(470, 1020)); p.drawLine(QPointF(595, 800), QPointF(530, 1020))
        else:
            n = QPainterPath(); n.moveTo(425, 792); n.quadTo(500, 905, 575, 792); n.closeSubpath()
            p.setPen(NO); p.setBrush(neck); p.drawPath(n)
            p.setPen(QPen(col.lighter(150), 5)); p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(420, 740, 160, 150), 195 * 16, 150 * 16)
            if st == "hoodie":
                p.setPen(QPen(_c("#d9deea"), 4)); p.drawLine(QPointF(455, 860), QPointF(450, 960)); p.drawLine(QPointF(545, 860), QPointF(550, 960))
        p.restore()

    def head():
        p.save()
        p.translate(500, 700); p.rotate(sway); p.translate(-500, -700)
        p.translate(0, breath * 0.6)
        p.setPen(NO)
        # neck
        g = QLinearGradient(0, 640, 0, 800); g.setColorAt(0, _shade(skin, 1.22)); g.setColorAt(1, _shade(skin, 1.06))
        p.setBrush(QBrush(g))
        neck = QPainterPath(); neck.moveTo(438, 600); neck.lineTo(562, 600); neck.lineTo(578, 800); neck.lineTo(422, 800); neck.closeSubpath()
        p.drawPath(neck)
        # ears
        p.setBrush(_shade(skin, 1.05))
        p.drawEllipse(QPointF(334, 495), 26, 42); p.drawEllipse(QPointF(666, 495), 26, 42)
        # head shape
        jaw = 640 if f else 690 if m else 660
        face = QPainterPath()
        face.moveTo(500, 262)
        face.cubicTo(598, 262, 668, 350, 668, 470)
        face.cubicTo(668, 560, 610, jaw + 10, 500, jaw + 36)
        face.cubicTo(390, jaw + 10, 332, 560, 332, 470)
        face.cubicTo(332, 350, 402, 262, 500, 262)
        g = QLinearGradient(0, 270, 0, 700); g.setColorAt(0, skin.lighter(106)); g.setColorAt(1, _shade(skin, 1.08))
        p.setBrush(QBrush(g)); p.drawPath(face)
        # cheeks
        if f or prm["build"] == "n":
            bl = QColor(255, 120, 120, 38 if prm["skin"] != "#9aa7bd" else 0); p.setBrush(bl)
            p.drawEllipse(QPointF(400, 545), 40, 24); p.drawEllipse(QPointF(600, 545), 40, 24)
        # eyes
        ex, ey = 70, 478
        look = a.look
        for side in (-1, 1):
            x = 500 + side * ex
            open_ = max(0.0, 1.0 - a.blink)
            rx, ry = 36, 23 * open_ * (1.0 + 0.1 * a.brow)
            if ry > 1.5:
                p.setPen(NO); p.setBrush(QColor("#f5f6fa")); p.drawEllipse(QPointF(x, ey), rx, ry)
                p.save()
                clip = QPainterPath(); clip.addEllipse(QPointF(x, ey), rx, ry); p.setClipPath(clip)
                ir = QRadialGradient(QPointF(x + look[0], ey + look[1] - 4), 22)
                ir.setColorAt(0, _c(prm["eyes"]).lighter(150)); ir.setColorAt(1, _c(prm["eyes"]).darker(135))
                p.setBrush(QBrush(ir)); p.drawEllipse(QPointF(x + look[0], ey + look[1]), 20, 20)
                p.setBrush(QColor("#0c0c12")); p.drawEllipse(QPointF(x + look[0], ey + look[1]), 9, 9)
                p.setBrush(QColor(255, 255, 255, 230)); p.drawEllipse(QPointF(x + look[0] - 7, ey + look[1] - 8), 5, 5)
                p.restore()
            lid = _shade(skin, 1.7)
            p.setPen(QPen(lid, 5 if f else 4, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(x - rx, ey - max(ry, 2), rx * 2, max(ry, 2) * 2), 0 if ry < 1.5 else 20 * 16, 180 * 16 if ry >= 1.5 else -180 * 16)
            if f and ry > 6:  # lashes
                p.setPen(QPen(lid, 4, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(x + side * rx, ey - 4), QPointF(x + side * (rx + 12), ey - 12))
            # eyebrows
            by = ey - 56 - 10 * a.brow + (4 if side == 1 and a.thinking else 0)
            bt = 9 if m else 6
            p.setPen(QPen(hair if prm["hair_style"] != "none" else _shade(skin, 1.6), bt, Qt.SolidLine, Qt.RoundCap))
            br = QPainterPath(); br.moveTo(x - side * 36, by + 8); br.quadTo(x, by - (6 if f else 2), x + side * 36, by + 4)
            p.drawPath(br)
        # nose
        p.setPen(QPen(_shade(skin, 1.22), 5, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
        nose = QPainterPath(); nose.moveTo(500, 505); nose.quadTo(488, 548, 506, 556); p.drawPath(nose)
        # mouth
        my, mw = 603, 46 + 16 * a.smile
        o = a.mouth * 34
        lip = _shade(skin, 1.55) if prm["skin"] != "#9aa7bd" else QColor("#5d6a84")
        if f:
            lip = QColor("#b4545f" if QColor(prm["skin"]).lightness() > 150 else "#8f3b45")
        p.setPen(NO)
        if o > 2:
            inside = QPainterPath(); inside.moveTo(500 - mw, my); inside.quadTo(500, my + o * 1.9 + a.smile * 10, 500 + mw, my)
            inside.quadTo(500, my - 5, 500 - mw, my); p.setBrush(QColor("#3b1217")); p.drawPath(inside)
            teeth = QPainterPath(); teeth.moveTo(500 - mw * 0.7, my + 2); teeth.quadTo(500, my - 3, 500 + mw * 0.7, my + 2)
            teeth.quadTo(500, my + 12 + o * 0.25, 500 - mw * 0.7, my + 2); p.setBrush(QColor("#f4f1ee")); p.drawPath(teeth)
        p.setPen(QPen(lip, 7 if f else 5, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
        line = QPainterPath(); line.moveTo(500 - mw, my - a.smile * 6)
        line.quadTo(500, my + a.smile * 22 + o * 1.9, 500 + mw, my - a.smile * 6)
        p.drawPath(line)
        if o <= 2 and f:
            up = QPainterPath(); up.moveTo(500 - mw * 0.8, my - 2); up.quadTo(500, my - 12, 500 + mw * 0.8, my - 2)
            p.setPen(QPen(lip, 3)); p.drawPath(up)
        # glasses
        if prm.get("glasses"):
            p.setPen(QPen(QColor(theme.BLUE), 5)); p.setBrush(QColor(255, 255, 255, 18))
            for side in (-1, 1):
                p.drawRoundedRect(QRectF(500 + side * 70 - 52, ey - 36, 104, 76), 26, 26)
            p.drawLine(QPointF(448, ey - 4), QPointF(552, ey - 4))
        # hair in front of the face
        st = prm["hair_style"]
        if st != "none":
            p.setPen(NO)
            g = QLinearGradient(0, 240, 0, 520); g.setColorAt(0, hair.lighter(130)); g.setColorAt(1, hair.darker(110))
            p.setBrush(QBrush(g))
            fr = QPainterPath()
            if st in ("long", "bob", "ponytail", "bun"):
                fr.moveTo(500, 238); fr.cubicTo(330, 238, 316, 400, 322, 520); fr.cubicTo(345, 430, 400, 372, 470, 358)
                fr.cubicTo(540, 374, 618, 410, 678, 520); fr.cubicTo(684, 400, 670, 238, 500, 238)
            else:  # short
                fr.moveTo(500, 232); fr.cubicTo(318, 230, 312, 400, 326, 478); fr.cubicTo(360, 400, 420, 370, 520, 372)
                fr.cubicTo(600, 372, 650, 400, 674, 478); fr.cubicTo(690, 400, 680, 232, 500, 232)
            p.drawPath(fr)
        p.restore()

    hair_back()
    torso()
    head()
    if a.thinking:
        for i in range(3):
            on = int(a.t * 3) % 3 == i
            p.setPen(NO); p.setBrush(QColor(theme.AMBER if on else theme.MUTED))
            p.drawEllipse(QPointF(760 + i * 44, 300 - i * 22), 13 if on else 9, 13 if on else 9)
    p.restore()


class AvatarWidget(QWidget):
    """The live, animated character."""

    def __init__(self, params=None, crop=None, animated=True):
        super().__init__()
        self.prm, self.crop, self.animated = dict(params or PRESETS["Aria"]), crop, animated
        self.a, self.state = Anim(), "idle"
        self._next_blink, self._blink_t = time.time() + 2.5, None
        self._word_until, self._seen_words, self._env = 0.0, False, 0.0
        self._next_glance, self._glance = time.time() + 3, (0.0, 0.0)
        self.setMinimumSize(120, 150)
        if animated:
            self.timer = QTimer(self, interval=33)
            self.timer.timeout.connect(self.tick)
            self.timer.start()

    def set_params(self, prm):
        self.prm = dict(prm)
        self.update()

    def set_state(self, state):
        self.state = state
        self.a.aura = theme.STATE_COLORS.get(state) if state in ("listening", "thinking", "speaking") else None
        self.a.thinking = state == "thinking"
        self.update()

    def word(self, length):
        """Called for every spoken word, so the mouth moves in time with the speech."""
        self._seen_words = True
        self._word_until = time.time() + min(0.6, 0.055 * max(length, 2))

    def tick(self):
        if not self.isVisible() or not theme.ANIMATE:
            return
        a, now = self.a, time.time()
        a.t += 0.033
        # blinking
        if self._blink_t is None and now > self._next_blink:
            self._blink_t = now
        if self._blink_t is not None:
            k = (now - self._blink_t) / 0.18
            a.blink = math.sin(min(k, 1) * math.pi) if k < 1 else 0.0
            if k >= 1:
                self._blink_t, self._next_blink = None, now + random.uniform(2.5, 6)
        # expression for each state
        target = {"listening": (0.2, 0.9), "thinking": (0.0, 0.2), "speaking": (0.45, 0.3)}.get(self.state, (0.35, 0.0))
        a.smile += (target[0] - a.smile) * 0.12
        a.brow += (target[1] - a.brow) * 0.12
        # eyes: small glances while idle, look up and away while thinking
        if now > self._next_glance:
            self._glance, self._next_glance = (random.uniform(-6, 6), random.uniform(-3, 3)), now + random.uniform(2, 5)
        goal = (14, -10) if self.state == "thinking" else self._glance
        a.look = (a.look[0] + (goal[0] - a.look[0]) * 0.15, a.look[1] + (goal[1] - a.look[1]) * 0.15)
        # mouth: follows spoken words when the speech engine reports them, otherwise a gentle talking motion
        if self.state == "speaking":
            if self._seen_words:
                want = (0.35 + 0.65 * abs(math.sin(a.t * 14))) if now < self._word_until else 0.0
            else:
                want = max(0.0, math.sin(a.t * 11)) * (0.4 + 0.6 * abs(math.sin(a.t * 2.3)))
        else:
            want = 0.0
        self._env += (want - self._env) * 0.45
        a.mouth = self._env
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self.crop:
            draw(p, self.prm, self.a, w, h, self.crop)
        else:  # fit head and shoulders, anchored to the bottom of the panel
            s = min(w / 900, h / 1120)
            p.translate((w - 900 * s) / 2, h - 1120 * s)
            p.scale(s, s)
            p.translate(-50, -130)
            draw(p, self.prm, self.a, 1000, 1250)


def thumbnail(params, size=92):
    """A small static face for the avatar picker."""
    from PySide6.QtGui import QPixmap

    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    draw(p, params, Anim(), size, size, crop=(220, 215, 560))
    p.end()
    return pm


def current_params(cfg=None):
    """The user's chosen character: a preset plus any customisations, from config.json."""
    import settings

    cfg = (cfg if cfg is not None else settings.load()).get("avatar", {})
    prm = dict(PRESETS.get(cfg.get("preset"), PRESETS["Aria"]))
    prm.update(cfg.get("custom", {}))
    return prm
