#!/usr/bin/env python3
"""Lumen Shell - barre de menus, Dock, Centre de contrôle et Recherche de Lumen OS.

Un seul calque plein écran, transparent, avec masque d'entrée : les clics hors
des éléments du shell traversent vers les applications en dessous.
Usage : lumen-shell [--cmd spotlight|control|quit] [--wallpaper out.png] [--preview out.png]
"""
import sys, os, glob, math, json, subprocess, configparser
from PyQt6.QtCore import (Qt, QRectF, QRect, QPointF, QTimer, QDateTime, QLocale,
                          QVariantAnimation, QEasingCurve, QSize)
from PyQt6.QtGui import (QPainter, QColor, QPixmap, QImage, QFont, QLinearGradient,
                         QRadialGradient, QPainterPath, QPen, QBrush, QRegion, QGuiApplication)
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

HOME = os.path.expanduser("~")
CFG_PATH = os.path.join(HOME, ".config", "lumen", "settings.json")
WALL = os.path.join(HOME, ".cache", "lumen", "wall.png")
SOCK = "lumen-shell"
FONTS = ["Inter", "Noto Sans", "DejaVu Sans"]

# Vrais outils, noms Lumen.
NAMES = {
    "firefox-esr": "Lumen Web", "thunar": "Lumen Fichiers", "foot": "Lumen Terminal",
    "mousepad": "Lumen Notes", "pavucontrol": "Lumen Son",
    "nm-connection-editor": "Lumen Réseau", "ristretto": "Lumen Photos",
}
DOCK = [
    ("web", "Lumen Web", "firefox-esr", (52, 199, 255), (10, 107, 255)),
    ("files", "Lumen Fichiers", "thunar", (255, 211, 78), (255, 159, 10)),
    ("term", "Lumen Terminal", "foot", (70, 70, 82), (16, 16, 22)),
    ("gear", "Lumen Réglages", "nm-connection-editor", (168, 174, 188), (94, 99, 112)),
]


def sh(cmd, timeout=1.5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


def spawn(cmd):
    try:
        subprocess.Popen(cmd if isinstance(cmd, list) else ["sh", "-c", cmd],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def load_cfg():
    try:
        return json.load(open(CFG_PATH))
    except Exception:
        return {}


def save_cfg(d):
    try:
        os.makedirs(os.path.dirname(CFG_PATH), exist_ok=True)
        json.dump(d, open(CFG_PATH, "w"))
    except Exception:
        pass


def make_wallpaper(w, h):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor(14, 16, 48)); g.setColorAt(0.55, QColor(52, 24, 98)); g.setColorAt(1, QColor(12, 40, 84))
    p.fillRect(0, 0, w, h, g)
    for fx, fy, fr, col in [(0.18, 0.28, 0.55, (0, 200, 255, 190)), (0.78, 0.22, 0.5, (255, 60, 170, 170)),
                            (0.58, 0.85, 0.6, (255, 150, 60, 150)), (0.92, 0.8, 0.4, (90, 80, 255, 160))]:
        r = QRadialGradient(w * fx, h * fy, w * fr)
        r.setColorAt(0, QColor(*col)); r.setColorAt(1, QColor(col[0], col[1], col[2], 0))
        p.fillRect(0, 0, w, h, r)
    p.end()
    return img


def blurred(img):
    w, h = img.width(), img.height()
    s = img.scaled(max(2, w // 8), max(2, h // 8), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    s = s.scaled(max(2, w // 36), max(2, h // 36), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return QPixmap.fromImage(s.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))


def read_apps():
    apps = []
    for f in sorted(glob.glob("/usr/share/applications/*.desktop")):
        cp = configparser.RawConfigParser(strict=False)
        try:
            cp.read(f, encoding="utf-8")
            e = cp["Desktop Entry"]
            if e.get("NoDisplay", "false") == "true" or e.get("Type", "Application") != "Application":
                continue
            exe = " ".join(t for t in e.get("Exec", "").split() if not t.startswith("%"))
            stem = os.path.basename(f)[:-8]
            orig = e.get("Name", stem)
            apps.append((NAMES.get(stem, orig), orig, exe))
        except Exception:
            continue
    return apps


class Shell(QWidget):
    BAR_H = 32

    def __init__(self, preview=None):
        super().__init__()
        self.preview = preview
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Lumen Shell")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.cfg = load_cfg()
        self.dark = self.cfg.get("dark", True)
        self.wifi = True; self.bt = True
        self.bright = 0.7; self.vol = 0.5
        self.batt = None
        self.cc_open = False; self.cc_t = 0.0
        self.sp_open = False; self.sp_t = 0.0
        self.query = ""; self.sel = 0; self.apps = []
        self.mouse = QPointF(-999, -999)
        self.scales = [1.0] * len(DOCK)
        self.drag = None
        self.bg = None; self.wall = None
        self.hits = {}
        self.anim_cc = QVariantAnimation(self, duration=260, easingCurve=QEasingCurve.Type.OutCubic)
        self.anim_cc.valueChanged.connect(lambda v: (setattr(self, "cc_t", v), self.update(), self.fix_mask()))
        self.anim_sp = QVariantAnimation(self, duration=220, easingCurve=QEasingCurve.Type.OutCubic)
        self.anim_sp.valueChanged.connect(lambda v: (setattr(self, "sp_t", v), self.update(), self.fix_mask()))
        t = QTimer(self, interval=16); t.timeout.connect(self.tick); t.start()
        c = QTimer(self, interval=15000); c.timeout.connect(self.poll); c.start()
        self.poll()

    # ---------- état système ----------
    def poll(self):
        if self.preview:
            self.batt = 86; return
        b = glob.glob("/sys/class/power_supply/BAT*/capacity")
        try:
            self.batt = int(open(b[0]).read()) if b else None
        except Exception:
            self.batt = None
        self.wifi = "enabled" in sh(["nmcli", "-t", "-f", "WIFI", "g"])
        self.bt = "Soft blocked: no" in sh(["rfkill", "list", "bluetooth"])
        m = sh(["brightnessctl", "-m"])
        try:
            self.bright = int(m.split(",")[3].strip("%")) / 100
        except Exception:
            pass
        v = sh(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
        try:
            self.vol = min(1.0, float(v.split()[1]))
        except Exception:
            pass
        self.update()

    def tick(self):
        W, H = self.width(), self.height()
        changed = False
        for i, s in enumerate(self.scales):
            tgt = self.dock_target(i)
            n = s + (tgt - s) * 0.28
            if abs(n - s) > 0.001:
                changed = True
            self.scales[i] = n if abs(n - tgt) > 0.002 else tgt
        if changed or self.sp_open:
            self.update()

    # ---------- couleurs ----------
    def col(self, name):
        d = self.dark
        return {
            "text": QColor(255, 255, 255, 240) if d else QColor(20, 22, 30, 235),
            "sub": QColor(255, 255, 255, 150) if d else QColor(20, 22, 30, 140),
            "tint": QColor(22, 24, 40, 105) if d else QColor(255, 255, 255, 120),
            "tile": QColor(255, 255, 255, 30) if d else QColor(255, 255, 255, 150),
        }[name]

    ACCENT = (10, 132, 255)

    # ---------- primitives ----------
    def glass(self, p, r, rad, tint=None, shadow=True):
        r = QRectF(r)
        p.setPen(Qt.PenStyle.NoPen)
        if shadow:
            for i in range(12, 0, -1):
                p.setBrush(QColor(0, 0, 0, 4 if self.dark else 3))
                p.drawRoundedRect(r.adjusted(-i * 2, -i * 2 + 8, i * 2, i * 2 + 8), rad + i * 2, rad + i * 2)
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.save(); p.setClipPath(path)
        if self.bg:
            p.drawPixmap(r.toRect(), self.bg, r.toRect())
        p.fillPath(path, tint or self.col("tint"))
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(255, 255, 255, 62)); g.setColorAt(0.4, QColor(255, 255, 255, 6))
        g.setColorAt(1, QColor(255, 255, 255, 18))
        p.fillPath(path, g)
        sp = QRadialGradient(r.left() + r.width() * 0.2, r.top(), r.width() * 0.7)
        sp.setColorAt(0, QColor(255, 255, 255, 34)); sp.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, sp)
        p.restore()
        eg = QLinearGradient(r.topLeft(), r.bottomRight())
        eg.setColorAt(0, QColor(255, 255, 255, 150)); eg.setColorAt(0.5, QColor(255, 255, 255, 28))
        eg.setColorAt(1, QColor(255, 255, 255, 80))
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(eg), 1.2))
        p.drawRoundedRect(r.adjusted(0.6, 0.6, -0.6, -0.6), rad, rad)

    def text(self, p, r, s, size=13, weight=500, color="text", align=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft):
        f = QFont(); f.setFamilies(FONTS); f.setPixelSize(size); f.setWeight(QFont.Weight(weight))
        p.setFont(f); p.setPen(self.col(color) if isinstance(color, str) else color)
        p.drawText(QRectF(r), int(align), s)

    # ---------- glyphes (dessinés, pas d'emojis) ----------
    def pen(self, p, w, c=Qt.GlobalColor.white):
        pn = QPen(QColor(c) if not isinstance(c, QColor) else c, w)
        pn.setCapStyle(Qt.PenCapStyle.RoundCap); pn.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pn); p.setBrush(Qt.BrushStyle.NoBrush)

    def glyph(self, p, key, r, color=Qt.GlobalColor.white):
        p.save(); p.translate(r.topLeft()); p.scale(r.width(), r.height())
        w = 0.05
        self.pen(p, w, color)
        if key == "web":
            p.drawEllipse(QPointF(.5, .5), .27, .27)
            p.drawEllipse(QPointF(.5, .5), .11, .27)
            p.drawLine(QPointF(.23, .5), QPointF(.77, .5))
            p.drawLine(QPointF(.3, .36), QPointF(.7, .36)); p.drawLine(QPointF(.3, .64), QPointF(.7, .64))
        elif key == "files":
            path = QPainterPath()
            path.moveTo(.24, .36); path.lineTo(.24, .68); path.quadTo(.24, .72, .28, .72); path.lineTo(.72, .72)
            path.quadTo(.76, .72, .76, .68); path.lineTo(.76, .42); path.quadTo(.76, .38, .72, .38)
            path.lineTo(.5, .38); path.lineTo(.44, .31); path.lineTo(.28, .31); path.quadTo(.24, .31, .24, .35)
            p.drawPath(path)
        elif key == "term":
            p.drawPolyline([QPointF(.28, .36), QPointF(.43, .5), QPointF(.28, .64)])
            p.drawLine(QPointF(.5, .66), QPointF(.72, .66))
        elif key == "gear":
            p.drawEllipse(QPointF(.5, .5), .13, .13)
            for k in range(8):
                a = k * math.pi / 4
                p.drawLine(QPointF(.5 + math.cos(a) * .2, .5 + math.sin(a) * .2), QPointF(.5 + math.cos(a) * .27, .5 + math.sin(a) * .27))
        elif key == "wifi":
            for i, rr in enumerate((.38, .26, .14)):
                p.drawArc(QRectF(.5 - rr, .72 - rr, rr * 2, rr * 2), 45 * 16, 90 * 16)
            p.setBrush(QColor(color)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(QPointF(.5, .72), .05, .05)
        elif key == "bt":
            p.drawPolyline([QPointF(.3, .35), QPointF(.7, .66), QPointF(.5, .84), QPointF(.5, .16), QPointF(.7, .34), QPointF(.3, .65)])
        elif key == "moon":
            path = QPainterPath(); path.addEllipse(QPointF(.5, .5), .27, .27)
            cut = QPainterPath(); cut.addEllipse(QPointF(.62, .42), .24, .24)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(color)); p.drawPath(path.subtracted(cut))
        elif key == "shot":
            p.drawRoundedRect(QRectF(.2, .3, .6, .42), .06, .06); p.drawEllipse(QPointF(.5, .51), .11, .11)
        elif key == "sun":
            p.drawEllipse(QPointF(.5, .5), .13, .13)
            for k in range(8):
                a = k * math.pi / 4
                p.drawLine(QPointF(.5 + math.cos(a) * .22, .5 + math.sin(a) * .22), QPointF(.5 + math.cos(a) * .3, .5 + math.sin(a) * .3))
        elif key == "vol":
            p.drawPolyline([QPointF(.22, .42), QPointF(.34, .42), QPointF(.5, .28), QPointF(.5, .72), QPointF(.34, .58), QPointF(.22, .58), QPointF(.22, .42)])
            p.drawArc(QRectF(.42, .34, .32, .32), -50 * 16, 100 * 16)
        elif key == "power":
            p.drawArc(QRectF(.26, .28, .48, .48), 120 * 16, 300 * 16); p.drawLine(QPointF(.5, .2), QPointF(.5, .5))
        elif key == "restart":
            p.drawArc(QRectF(.26, .26, .48, .48), 40 * 16, 290 * 16); p.drawLine(QPointF(.66, .22), QPointF(.7, .34)); p.drawLine(QPointF(.7, .34), QPointF(.58, .36))
        elif key == "search":
            p.drawEllipse(QPointF(.44, .44), .2, .2); p.drawLine(QPointF(.59, .59), QPointF(.76, .76))
        p.restore()

    def app_icon(self, p, key, r, c1, c2):
        r = QRectF(r)
        rad = r.width() * 0.225
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 55)); p.drawRoundedRect(r.translated(0, r.height() * 0.05), rad, rad)
        g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(*c1)); g.setColorAt(1, QColor(*c2))
        p.fillPath(path, g)
        p.save(); p.setClipPath(path)
        h = QLinearGradient(r.topLeft(), QPointF(r.left(), r.center().y()))
        h.setColorAt(0, QColor(255, 255, 255, 90)); h.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(r, h); p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 70), 1)); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), rad, rad)
        self.glyph(p, key, r)

    # ---------- géométrie ----------
    def dock_geo(self):
        base, gap, pad = 56, 14, 16
        total = sum(base * s for s in self.scales) + gap * (len(DOCK) - 1) + pad * 2
        pill = QRectF((self.width() - total) / 2, self.height() - 14 - 76, total, 76)
        return pill, base, gap, pad

    def dock_center(self, i):
        pill, base, gap, pad = self.dock_geo()
        x = pill.left() + pad
        for j in range(i):
            x += base * self.scales[j] + gap
        return x + base * self.scales[i] / 2

    def static_center(self, i):
        base, gap, pad = 56, 14, 16
        total = len(DOCK) * base + gap * (len(DOCK) - 1) + pad * 2
        return (self.width() - total) / 2 + pad + base / 2 + i * (base + gap)

    def dock_target(self, i):
        if self.preview and self.mouse.x() < -900:
            return 1.0
        if self.mouse.y() < self.height() - 14 - 76 - 30 or self.mouse.y() > self.height():
            return 1.0
        dx = self.mouse.x() - self.static_center(i)
        return 1.0 + 0.62 * math.exp(-(dx / 95) ** 2)

    def cc_rect(self):
        w, h = 360, 452
        y = self.BAR_H + 8 - (1 - self.cc_t) * 14
        return QRectF(self.width() - w - 12, y, w, h)

    def sp_rect(self):
        h = 66 + (min(len(self.results()), 6) * 52 + 12 if self.results() else 0)
        w = 660
        return QRectF((self.width() - w) / 2, self.height() * 0.2 - (1 - self.sp_t) * 10, w, h)

    def results(self):
        q = self.query.strip().lower()
        if not q:
            return []
        out = [a for a in self.apps if q in a[0].lower() or q in a[1].lower()]
        out.sort(key=lambda a: (not a[0].lower().startswith(q), a[0].lower()))
        return out[:6]

    def fix_mask(self):
        if self.preview:
            return
        if self.sp_open or self.sp_t > 0.01:
            self.clearMask(); self.setMask(QRegion(0, 0, self.width(), self.height())); return
        reg = QRegion(0, 0, self.width(), self.BAR_H)
        pill = self.dock_geo()[0]
        reg = reg.united(QRegion(pill.adjusted(-60, -60, 60, 20).toRect()))
        if self.cc_t > 0.01:
            reg = reg.united(QRegion(self.cc_rect().toRect().adjusted(-24, -24, 24, 40)))
        self.setMask(reg)

    # ---------- dessin ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.bg is None or self.bg.size() != self.size():
            self.build_bg()
        if self.preview:
            p.drawPixmap(0, 0, self.wall)
        self.paint_bar(p); self.paint_dock(p)
        if self.cc_t > 0.01:
            self.paint_cc(p)
        if self.sp_t > 0.01:
            self.paint_sp(p)
        p.end()

    def build_bg(self):
        w, h = max(self.width(), 2), max(self.height(), 2)
        src = QImage(WALL) if os.path.exists(WALL) else QImage()
        if src.isNull():
            src = make_wallpaper(w, h)
        src = src.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        src = src.copy((src.width() - w) // 2, (src.height() - h) // 2, w, h)
        self.wall = QPixmap.fromImage(src); self.bg = blurred(src)

    def paint_bar(self, p):
        W = self.width(); H = self.BAR_H
        r = QRectF(0, 0, W, H)
        p.save(); p.setClipRect(r)
        self.glass(p, QRectF(-10, -30, W + 20, H + 30), 0, QColor(22, 24, 40, 90) if self.dark else QColor(255, 255, 255, 110), shadow=False)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 36), 1)); p.drawLine(0, H, W, H)
        # logo
        lg = QRadialGradient(24, 15, 10); lg.setColorAt(0, QColor(255, 255, 255)); lg.setColorAt(0.5, QColor(120, 220, 255)); lg.setColorAt(1, QColor(130, 90, 255))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(lg); p.drawEllipse(QPointF(24, H / 2), 7, 7)
        x = 44
        self.text(p, QRectF(x, 0, 80, H), "Lumen", 13, 700); x += 62
        for m in ("Fichier", "Édition", "Présentation", "Fenêtre", "Aide"):
            wd = p.fontMetrics().horizontalAdvance(m) + 22
            self.text(p, QRectF(x, 0, wd + 20, H), m, 13, 500, "sub" if False else "text"); x += wd
        # droite
        right = W - 14
        now = QLocale(QLocale.Language.French).toString(QDateTime.currentDateTime(), "ddd d MMM   HH:mm")
        tw = 150
        self.text(p, QRectF(right - tw, 0, tw, H), now, 13, 500, align=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        right -= tw + 10
        self.hits["cc_btn"] = QRectF(right - 30, 0, 36, H)
        # icône centre de contrôle (deux bascules)
        cx, cy = right - 12, H / 2
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(self.col("text"))
        p.setOpacity(1.0)
        for dy, kx in ((-4, 4), (4, -4)):
            p.setBrush(QColor(255, 255, 255, 70) if self.dark else QColor(0, 0, 0, 60)); p.drawRoundedRect(QRectF(cx - 9, cy + dy - 3, 18, 6), 3, 3)
            p.setBrush(self.col("text")); p.drawEllipse(QPointF(cx + kx, cy + dy), 3.4, 3.4)
        right -= 40
        if self.batt is not None:
            self.text(p, QRectF(right - 40, 0, 40, H), f"{self.batt}%", 12, 500, align=Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
            bx = right - 66
            p.setPen(QPen(self.col("text"), 1.2)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(QRectF(bx, H / 2 - 5, 20, 10), 3, 3)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(self.col("text")); p.drawRoundedRect(QRectF(bx + 2, H / 2 - 3, 16 * self.batt / 100, 6), 1.5, 1.5)
            p.drawRect(QRectF(bx + 21, H / 2 - 2, 1.6, 4))
            right = bx - 14
        self.glyph(p, "wifi", QRectF(right - 18, H / 2 - 9, 18, 18), self.col("text") if self.wifi else self.col("sub"))

    def paint_dock(self, p):
        pill, base, gap, pad = self.dock_geo()
        self.glass(p, pill, 28)
        bottom = pill.bottom() - 10
        hov = None
        for i, (key, name, cmd, c1, c2) in enumerate(DOCK):
            s = self.scales[i]; size = base * s
            cx = self.dock_center(i)
            # décalage pour garder l'espacement lors du zoom
            r = QRectF(cx - size / 2, bottom - size, size, size)
            self.app_icon(p, key, r, c1, c2)
            if s > 1.25 and (hov is None or s > self.scales[hov]):
                hov = i
        if hov is not None:
            key, name = DOCK[hov][0], DOCK[hov][1]
            f = QFont(); f.setFamilies(FONTS); f.setPixelSize(13); f.setWeight(QFont.Weight(600)); p.setFont(f)
            tw = p.fontMetrics().horizontalAdvance(name) + 26
            cx = self.dock_center(hov); top = bottom - base * self.scales[hov] - 44
            self.glass(p, QRectF(cx - tw / 2, top, tw, 30), 15, shadow=True)
            self.text(p, QRectF(cx - tw / 2, top, tw, 30), name, 13, 600, align=Qt.AlignmentFlag.AlignCenter)

    def tile(self, p, r, glyph, title, sub, active):
        r = QRectF(r)
        if active:
            g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(60, 160, 255, 235)); g.setColorAt(1, QColor(10, 100, 235, 235))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
        else:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(self.col("tile"))
        p.drawRoundedRect(r, 22, 22)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 22, 22)
        cr = QRectF(r.left() + 14, r.center().y() - 19, 38, 38)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 235) if active else QColor(255, 255, 255, 36)); p.drawEllipse(cr)
        self.glyph(p, glyph, cr.adjusted(5, 5, -5, -5), QColor(10, 110, 240) if active else self.col("text"))
        white = QColor(255, 255, 255, 245)
        self.text(p, QRectF(r.left() + 62, r.center().y() - 20, r.width() - 66, 20), title, 13, 700, white if active else "text")
        self.text(p, QRectF(r.left() + 62, r.center().y() + 1, r.width() - 66, 18), sub, 12, 500, QColor(255, 255, 255, 200) if active else "sub")

    def slider(self, p, r, glyph, val):
        r = QRectF(r)
        path = QPainterPath(); path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(path, self.col("tile"))
        p.save(); p.setClipPath(path)
        fw = max(r.height(), r.width() * val)
        g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor(255, 255, 255, 240)); g.setColorAt(1, QColor(225, 235, 255, 240))
        p.fillRect(QRectF(r.left(), r.top(), fw, r.height()), g); p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), r.height() / 2, r.height() / 2)
        self.glyph(p, glyph, QRectF(r.left() + 12, r.center().y() - 11, 22, 22), QColor(40, 44, 60) if val > 0.08 else self.col("text"))

    def cc_layout(self):
        r = self.cc_rect(); x, y = r.left() + 16, r.top() + 16; cw = (r.width() - 32 - 10) / 2
        L = {}
        L["wifi"] = QRectF(x, y, cw, 84); L["bt"] = QRectF(x + cw + 10, y, cw, 84)
        L["dark"] = QRectF(x, y + 94, cw, 84); L["shot"] = QRectF(x + cw + 10, y + 94, cw, 84)
        L["bright"] = QRectF(x, y + 196, r.width() - 32, 50); L["vol"] = QRectF(x, y + 256, r.width() - 32, 50)
        L["reboot"] = QRectF(x, y + 330, cw, 56); L["off"] = QRectF(x + cw + 10, y + 330, cw, 56)
        return L

    def paint_cc(self, p):
        p.setOpacity(self.cc_t)
        r = self.cc_rect()
        self.glass(p, r, 30)
        L = self.cc_layout()
        self.text(p, QRectF(r.left() + 20, r.bottom() - 52, 200, 28), "Lumen OS", 12, 600, "sub")
        self.tile(p, L["wifi"], "wifi", "Wi-Fi", "Activé" if self.wifi else "Désactivé", self.wifi)
        self.tile(p, L["bt"], "bt", "Bluetooth", "Activé" if self.bt else "Désactivé", self.bt)
        self.tile(p, L["dark"], "moon", "Mode sombre", "Activé" if self.dark else "Désactivé", self.dark)
        self.tile(p, L["shot"], "shot", "Capture", "Écran entier", False)
        self.slider(p, L["bright"], "sun", self.bright); self.slider(p, L["vol"], "vol", self.vol)
        for k, gl, label in (("reboot", "restart", "Redémarrer"), ("off", "power", "Éteindre")):
            q = L[k]; p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.setBrush(self.col("tile")); p.drawRoundedRect(q, 28, 28)
            self.glyph(p, gl, QRectF(q.left() + 16, q.center().y() - 11, 22, 22), self.col("text"))
            self.text(p, QRectF(q.left() + 46, q.top(), q.width() - 50, q.height()), label, 13, 600)
        p.setOpacity(1.0)

    def paint_sp(self, p):
        p.setOpacity(self.sp_t)
        r = self.sp_rect(); self.glass(p, r, 26)
        self.glyph(p, "search", QRectF(r.left() + 20, r.top() + 20, 26, 26), self.col("sub"))
        if self.query:
            self.text(p, QRectF(r.left() + 58, r.top(), r.width() - 80, 66), self.query, 24, 500)
        else:
            self.text(p, QRectF(r.left() + 58, r.top(), r.width() - 80, 66), "Lumen Recherche", 24, 400, "sub")
        res = self.results()
        for i, (name, orig, exe) in enumerate(res):
            rr = QRectF(r.left() + 10, r.top() + 66 + i * 52, r.width() - 20, 48)
            if i == self.sel:
                g = QLinearGradient(rr.topLeft(), rr.bottomRight()); g.setColorAt(0, QColor(60, 160, 255, 220)); g.setColorAt(1, QColor(10, 100, 235, 220))
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawRoundedRect(rr, 14, 14)
            ic = QRectF(rr.left() + 10, rr.top() + 7, 34, 34)
            h = (sum(map(ord, name)) * 37) % 360
            c1 = QColor.fromHsv(h, 150, 255); c2 = QColor.fromHsv((h + 40) % 360, 200, 210)
            g = QLinearGradient(ic.topLeft(), ic.bottomRight()); g.setColorAt(0, c1); g.setColorAt(1, c2)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawRoundedRect(ic, 8, 8)
            self.text(p, ic, name.replace("Lumen ", "")[:1].upper(), 17, 700, QColor(255, 255, 255), Qt.AlignmentFlag.AlignCenter)
            col = QColor(255, 255, 255) if i == self.sel else None
            self.text(p, QRectF(rr.left() + 56, rr.top(), rr.width() - 70, rr.height()), name, 15, 600, col or "text")
            if orig != name:
                self.text(p, QRectF(rr.left() + 56, rr.top(), rr.width() - 70, rr.height()), orig, 12, 500,
                          QColor(255, 255, 255, 170) if i == self.sel else "sub", Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        p.setOpacity(1.0)

    # ---------- interactions ----------
    def set_cc(self, on):
        self.cc_open = on
        if on:
            self.poll()
        self.anim_cc.stop(); self.anim_cc.setStartValue(self.cc_t); self.anim_cc.setEndValue(1.0 if on else 0.0); self.anim_cc.start()

    def set_sp(self, on, token=None):
        self.sp_open = on
        if on:
            self.query = ""; self.sel = 0; self.apps = read_apps()
            self.fix_mask()
            if token:
                os.environ["XDG_ACTIVATION_TOKEN"] = token
            self.activateWindow(); self.setFocus()
            if self.windowHandle():
                self.windowHandle().requestActivate()
        self.anim_sp.stop(); self.anim_sp.setStartValue(self.sp_t); self.anim_sp.setEndValue(1.0 if on else 0.0); self.anim_sp.start()

    def slide_set(self, key, x):
        r = self.cc_layout()[key]
        v = min(1.0, max(0.0, (x - r.left()) / r.width()))
        if key == "bright":
            self.bright = max(v, 0.05); spawn(["brightnessctl", "set", f"{int(self.bright * 100)}%"])
        else:
            self.vol = v; spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{int(v * 100)}%"])
        self.update()

    def mouseMoveEvent(self, e):
        self.mouse = e.position()
        if self.drag:
            self.slide_set(self.drag, e.position().x())
        self.update()

    def leaveEvent(self, e):
        self.mouse = QPointF(-999, -999)

    def mouseReleaseEvent(self, e):
        self.drag = None

    def mousePressEvent(self, e):
        pt = e.position()
        if self.sp_open:
            if not self.sp_rect().contains(pt):
                self.set_sp(False)
            else:
                r = self.sp_rect()
                i = int((pt.y() - r.top() - 66) // 52)
                if 0 <= i < len(self.results()):
                    self.launch(self.results()[i][2])
            return
        if self.hits.get("cc_btn") and self.hits["cc_btn"].contains(pt):
            self.set_cc(not self.cc_open); return
        if self.cc_open:
            L = self.cc_layout()
            if not self.cc_rect().contains(pt):
                self.set_cc(False)
            else:
                for k in ("bright", "vol"):
                    if L[k].contains(pt):
                        self.drag = k; self.slide_set(k, pt.x()); return
                if L["wifi"].contains(pt):
                    self.wifi = not self.wifi; spawn(["nmcli", "radio", "wifi", "on" if self.wifi else "off"])
                elif L["bt"].contains(pt):
                    self.bt = not self.bt; spawn(["rfkill", "unblock" if self.bt else "block", "bluetooth"])
                elif L["dark"].contains(pt):
                    self.dark = not self.dark; self.cfg["dark"] = self.dark; save_cfg(self.cfg)
                elif L["shot"].contains(pt):
                    self.set_cc(False); spawn("sleep 0.6; mkdir -p ~/Images; grim ~/Images/capture-$(date +%F_%H-%M-%S).png")
                elif L["reboot"].contains(pt):
                    spawn(["systemctl", "reboot"])
                elif L["off"].contains(pt):
                    spawn(["systemctl", "poweroff"])
                self.update(); return
        pill = self.dock_geo()[0]
        if pt.y() > pill.top() - 10:
            for i, (key, name, cmd, c1, c2) in enumerate(DOCK):
                if abs(pt.x() - self.dock_center(i)) < 34:
                    spawn(cmd); return

    def launch(self, exe):
        spawn(exe); self.set_sp(False)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.set_sp(False); self.set_cc(False); return
        if not self.sp_open:
            return
        res = self.results()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if res:
                self.launch(res[min(self.sel, len(res) - 1)][2])
        elif k == Qt.Key.Key_Down:
            self.sel = min(self.sel + 1, max(0, len(res) - 1))
        elif k == Qt.Key.Key_Up:
            self.sel = max(0, self.sel - 1)
        elif k == Qt.Key.Key_Backspace:
            self.query = self.query[:-1]; self.sel = 0
        elif e.text() and e.text().isprintable():
            self.query += e.text(); self.sel = 0
        self.update(); self.fix_mask()

    def resizeEvent(self, e):
        self.bg = None; self.fix_mask()


def send(cmd):
    s = QLocalSocket(); s.connectToServer(SOCK)
    if s.waitForConnected(800):
        s.write(f"{cmd}|{os.environ.get('XDG_ACTIVATION_TOKEN', '')}".encode()); s.waitForBytesWritten(800)
        return True
    return False


def main():
    a = sys.argv[1:]
    app = QApplication(sys.argv)
    app.setDesktopFileName("lumen-shell")
    if "--wallpaper" in a:
        out = a[a.index("--wallpaper") + 1]; os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        sc = app.primaryScreen().size() if app.primaryScreen() else QSize(1920, 1080)
        make_wallpaper(max(sc.width(), 1920), max(sc.height(), 1080)).save(out); return
    if "--cmd" in a:
        send(a[a.index("--cmd") + 1]); return
    if "--preview" in a:
        out = a[a.index("--preview") + 1]
        sh_ = Shell(preview=True); sh_.resize(1920, 1080)
        for flag in a:
            if flag == "--open-cc": sh_.cc_open = True; sh_.cc_t = 1.0
            if flag == "--open-sp":
                sh_.sp_open = True; sh_.sp_t = 1.0; sh_.apps = [("Lumen Web", "Firefox ESR", "x"), ("Lumen Fichiers", "Thunar", "x"), ("Lumen Terminal", "foot", "x"), ("Lumen Notes", "Mousepad", "x")]; sh_.query = "lumen"
            if flag == "--light": sh_.dark = False
            if flag == "--hover": sh_.mouse = QPointF(sh_.static_center(1) + 10, 1010)
        if "--hover" in a:
            sh_.scales = [sh_.dock_target(i) for i in range(len(DOCK))]
        sh_.grab().save(out); return
    if send("ping"):
        return
    w = Shell()
    srv = QLocalServer(); QLocalServer.removeServer(SOCK); srv.listen(SOCK)

    def on_conn():
        c = srv.nextPendingConnection(); c.waitForReadyRead(300)
        cmd, _, tok = bytes(c.readAll()).decode().partition("|")
        if cmd == "spotlight": w.set_sp(not w.sp_open, tok)
        elif cmd == "control": w.set_cc(not w.cc_open)
        elif cmd == "quit": app.quit()
    srv.newConnection.connect(on_conn)
    w.showFullScreen()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
