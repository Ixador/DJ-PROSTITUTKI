"""Editable native themes for the DJ studio."""
import json
import re
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QLinearGradient, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QSlider, QComboBox, QCheckBox, QScrollArea, QColorDialog, QFileDialog,
    QApplication, QButtonGroup, QFrame)
from glass_ui import GlassBackdrop, stylesheet, panel


THEMES = {
    "graphite": ("Графит", "#18191d", "#30333b", "#96a4ff", False),
    "paper": ("Бумага", "#eeece8", "#ffffff", "#326bff", True),
    "moss": ("Мох", "#10231b", "#243d30", "#83d6a5", False),
    "sand": ("Песок", "#f4e3cf", "#fff4e5", "#c45a39", True),
    "black": ("Пустота", "#08090b", "#17191d", "#e5e7ee", False),
    "dusk": ("Сумерки", "#211629", "#39283f", "#c49aff", False),
}
ACCENTS = ("#96a4ff", "#326bff", "#83d6a5", "#c45a39", "#e8ad29", "#ed78a0", "#e5e7ee")
DEFAULT = dict(theme="graphite", accent="#96a4ff", background="theme",
               color1="#18191d", color2="#30333b", image="", hue=0, saturation=0,
               depth=50, font="Segoe UI", size=13)


def normalize(config):
    out = DEFAULT.copy()
    if not isinstance(config, dict):
        return out
    for k in ("accent", "color1", "color2"):
        v = config.get(k)
        if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            out[k] = v
    if isinstance(config.get("theme"), str) and config["theme"] in THEMES:
        out["theme"] = config["theme"]
    if config.get("background") in ("theme", "solid", "gradient", "image"):
        out["background"] = config["background"]
    for k, lo, hi in (("hue", 0, 360), ("saturation", 0, 100),
                       ("depth", 0, 100), ("size", 11, 18)):
        try:
            out[k] = max(lo, min(hi, int(config.get(k, out[k]))))
        except (ValueError, TypeError, OverflowError):
            pass
    if config.get("font") in ("Segoe UI", "Arial", "Tahoma", "Consolas", "Verdana"):
        out["font"] = config["font"]
    if isinstance(config.get("image"), str):
        out["image"] = config["image"]
    return out


def theme_config(key, previous=None):
    _, a, b, accent, _ = THEMES[key]
    c = normalize(previous)
    c.update(theme=key, accent=accent, color1=a, color2=b, background="theme", hue=0, saturation=0)
    return c


def studio_style(config):
    c = normalize(config)
    s = stylesheet("graphite")
    # Apply the theme palette to the shared controls. The vinyl remains dark.
    if THEMES[c["theme"]][4]:
        colors = {
            "#e7e8eb":"#25262b", "#f3f4f6":"#202126", "#a6a8ad":"#60636b",
            "#e4e6e9":"#363943", "#17181b":"#ffffff", "#343639":"#e7e4df",
            "#1c1d20":"#f5f2ed", "#151619":"#faf8f4", "#292a2e":"#e8e5e0",
            "#525459":"#b9b7b2", "#77797d":"#a8a6a1", "#34363a":"#f9f7f3",
            "#232529":"#e9e6e1", "#505258":"#bcbab5", "#555960":"#c7c9d1",
            "#42454a":"#dedbd5", "#777a80":"#92908b", "#55585d":"#d4d1cb",
            "#505359":"#d5d8e6", "#999ca2":"#9b9eaa", "#25272a":"#e6e3de",
            "#383a3f":"#c9c6c0", "#b7b9bf":"#53565f", "#323438":"#dedbd5",
            "#55585c":"#d5d8e6", "#34363a":"#e9e6e1", "#777a80":"#92908b",
            "#303237":"#e6e3dd", "#55575d":"#bab8b3", "#e8e9eb":"#292a30",
            "#8e9299":"#a4a19b", "#18191c":"#faf8f4", "#202226":"#eeece7",
            "#414348":"#c4c1bb", "#50535a":"#d0d5e8", "#1b1d20":"#f5f2ed",
            "#62656b":"#aaa7a2", "#303237":"#e8e5df", "#b7b9bf":"#555861",
            "#1a1b1e":"#e2dfd9", "#505258":"#bcbab5", "#c7c9ce":"#a4a7b3",
            "#f1f2f4":"#faf9f7", "#191a1d":"#e6e3dd", "#494b50":"#bcbab5",
            "#414348":"#c4c1bb", "#696c72":"#aaa7a2", "#26282c":"#e5e2dc",
            "#282a2e":"#f5f2ed", "#5b5e64":"#bcbab5", "#4a4d52":"#dedbd5",
            "#222428":"#f5f2ed", "#292b2f":"#e9e6e1", "#484a50":"#bcbab5",
            "#202226":"#e9e6e1", "#5a5d63":"#aaa7a2", "#fff":"#25262b",
        }
        # Match whole color literals in one pass so replacements do not cascade.
        s = re.sub(r"#[0-9a-fA-F]{6}(?![0-9a-fA-F])|#fff\b",
                   lambda m: colors.get(m.group().lower(), m.group()), s)
        s = s.replace("rgba(68,70,74,225)", "#e7e4df").replace(
            "rgba(30,31,34,238)", "#f5f2ed").replace("rgba(19,20,23,242)", "#faf8f4").replace(
            "rgba(40,42,45,230)", "#e8e5e0")
    elif c["theme"] in ("moss", "dusk", "black"):
        tint = QColor(THEMES[c["theme"]][2])
        def surface(match):
            col = QColor(match.group())
            if max(col.red(), col.green(), col.blue()) > 115:
                return match.group()
            factor = .48 if c["theme"] == "black" else .28
            return QColor(*(round(x*(1-factor)+y*factor) for x, y in zip(
                (col.red(), col.green(), col.blue()), (tint.red(), tint.green(), tint.blue())))).name()
        s = re.sub(r"#[0-9a-fA-F]{6}(?![0-9a-fA-F])", surface, s)
    s = s.replace("#d9dce0", c["accent"])
    s = s.replace('font-family:"Segoe UI"; font-size:13px',
                  f'font-family:"{c["font"]}"; font-size:{c["size"]}px')
    surface = "#eeece8" if THEMES[c["theme"]][4] else THEMES[c["theme"]][1]
    return s + f"\nQScrollArea#appearanceScroll, QWidget#appearanceViewport, QWidget#appearanceBody {{ background:{surface}; border:0; }}"


class StudioBackdrop(GlassBackdrop):
    def __init__(self, config):
        super().__init__()
        self.config = normalize(config)

    def set_config(self, config):
        self.config = normalize(config)
        self.cache = None
        self.update()

    def draw_background(self):
        w, h = self.width(), self.height()
        if w < 1 or h < 1:
            return
        c = self.config
        self.cache = QPixmap(w, h)
        p = QPainter(self.cache)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        a, b = QColor(c["color1"]), QColor(c["color2"])
        if c["background"] == "theme":
            a, b = QColor(THEMES[c["theme"]][1]), QColor(THEMES[c["theme"]][2])
        def tint(col):
            if not c["saturation"]:
                return col
            return QColor.fromHsv(c["hue"] % 360, round(255*c["saturation"]/100), col.value())
        a, b = tint(a), tint(b)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, a)
        g.setColorAt(1, a if c["background"] == "solid" else b)
        p.fillRect(self.rect(), g)
        if c["background"] == "image" and c["image"]:
            pix = QPixmap(c["image"])
            if not pix.isNull():
                pix = pix.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                 Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap((w-pix.width())//2, (h-pix.height())//2, pix)
        depth = c["depth"]/100
        if depth:
            light = QColor("#ffffff") if not THEMES[c["theme"]][4] else QColor("#ffffff")
            for points in (((-.1,.02),(.25,-.32),(.35,.58),(.58,.92),(.68,1.08),(.21,1.03),(-.12,.91)),
                           ((.39,-.22),(.64,-.32),(.69,.39),(.89,.45),(1.01,.50),(1.02,.10),(1.11,-.13))):
                path = QPainterPath(QPointF(w*points[0][0], h*points[0][1]))
                for i in (1, 4):
                    path.cubicTo(*(QPointF(w*x, h*y) for x, y in points[i:i+3]))
                for width, alpha in ((45, 5), (24, 8), (10, 14), (3, 18)):
                    light.setAlpha(round(alpha*depth))
                    p.setPen(QPen(light, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawPath(path)
        p.end()


class ThemePreview(QWidget):
    def __init__(self, config, key=None):
        super().__init__()
        self.config, self.key, self.selected = normalize(config), key, False
        self.setMinimumHeight(100 if key else 130)

    def set_config(self, config, selected=False):
        self.config, self.selected = normalize(config), selected
        self.update()

    def paintEvent(self, event):
        c = self.config
        _, a, b, _, light = THEMES[c["theme"]]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(a))
        p.setPen(QPen(QColor(c["accent"] if self.selected else "#646770"), 2 if self.selected else 1))
        p.drawRoundedRect(rect, 12, 12)
        area = rect.adjusted(9, 9, -9, -28 if self.key else -10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(b))
        p.drawRoundedRect(area, 7, 7)
        sidebar = QRectF(area.x()+5, area.y()+5, area.width()*.22, area.height()-10)
        p.setBrush(QColor(a))
        p.drawRoundedRect(sidebar, 5, 5)
        x = sidebar.right()+8
        p.setBrush(QColor(c["accent"]))
        p.drawRoundedRect(QRectF(x, area.y()+12, max(8, area.width()*.38), 5), 2, 2)
        for n in range(3):
            p.setBrush(QColor(a))
            p.drawRoundedRect(QRectF(x, area.y()+24+n*8, max(8, area.width()*(.65-n*.09)), 4), 2, 2)
        p.setBrush(QColor(c["accent"]))
        p.drawEllipse(QPointF(area.right()-10, area.bottom()-9), 4, 4)
        if self.key:
            p.setPen(QColor("#25262b" if light else "#f0f1f5"))
            p.drawText(rect.adjusted(10, 0, -8, -4), Qt.AlignmentFlag.AlignBottom,
                       THEMES[self.key][0] + ("  •" if self.selected else ""))


class ThemeCard(QPushButton):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setAccessibleName(THEMES[key][0])
        self.setMinimumHeight(105)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview = ThemePreview(theme_config(key), key)
        self.preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.preview)

    def select(self, selected):
        self.preview.set_config(theme_config(self.key), selected)


class AppearanceEditor(QWidget):
    changed = pyqtSignal(object)
    motion_changed = pyqtSignal(bool)

    def __init__(self, config, motion):
        super().__init__()
        self.config = normalize(config)
        self.loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.changed.emit(self.config.copy()))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("appearanceScroll")
        scroll.viewport().setObjectName("appearanceViewport")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("appearanceBody")
        scroll.setWidget(body)
        body.setAutoFillBackground(False)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(4, 4, 14, 16)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Предпросмотр"))
        self.preview = ThemePreview(self.config)
        layout.addWidget(self.preview)
        layout.addWidget(QLabel("ТЕМЫ"))
        grid = QGridLayout()
        self.cards = {}
        for i, key in enumerate(THEMES):
            card = ThemeCard(key)
            card.clicked.connect(lambda checked=False, k=key: self.choose_theme(k))
            self.cards[key] = card
            grid.addWidget(card, i//3, i%3)
        layout.addLayout(grid)
        layout.addWidget(QLabel("ЦВЕТ И ФОН"))
        frame = panel()
        form = QVBoxLayout(frame)
        form.setContentsMargins(16, 16, 16, 16)
        self.swatches = []
        row = QHBoxLayout()
        row.addWidget(QLabel("Акцент"))
        row.addStretch()
        for color in ACCENTS:
            b = QPushButton()
            b.setFixedSize(28, 28)
            b.setToolTip(color)
            b.setStyleSheet(f"background:{color};border:1px solid #999ca4;border-radius:13px;padding:0;")
            b.clicked.connect(lambda checked=False, v=color: self.change("accent", v))
            self.swatches.append(b)
            row.addWidget(b)
        row.addWidget(self.color_button("Свой…", "accent"))
        form.addLayout(row)
        self.sliders = {}
        for key, label in (("hue", "Оттенок фона"), ("saturation", "Насыщенность"), ("depth", "Объём")):
            self.add_slider(form, key, label, 0, 360 if key == "hue" else 100)
        row = QHBoxLayout()
        row.addWidget(QLabel("Фон"))
        self.bg = QComboBox()
        for name, value in (("Как в теме", "theme"), ("Цвет", "solid"),
                            ("Градиент", "gradient"), ("Картинка", "image")):
            self.bg.addItem(name, value)
        self.bg.currentIndexChanged.connect(self.background_changed)
        row.addWidget(self.bg)
        row.addWidget(self.color_button("Цвет 1", "color1"))
        row.addWidget(self.color_button("Цвет 2", "color2"))
        image = QPushButton("Выбрать картинку")
        image.clicked.connect(self.choose_image)
        row.addWidget(image)
        row.addStretch()
        form.addLayout(row)
        layout.addWidget(frame)
        layout.addWidget(QLabel("ТЕКСТ И ПЕРЕХОДЫ"))
        frame = panel()
        form = QVBoxLayout(frame)
        form.setContentsMargins(16, 16, 16, 16)
        row = QHBoxLayout()
        row.addWidget(QLabel("Шрифт"))
        self.font = QComboBox()
        self.font.addItems(["Segoe UI", "Arial", "Tahoma", "Consolas", "Verdana"])
        self.font.currentTextChanged.connect(lambda value: self.change("font", value))
        row.addWidget(self.font)
        row.addStretch()
        form.addLayout(row)
        self.add_slider(form, "size", "Размер текста", 11, 18)
        self.motion = QCheckBox("Плавные переходы")
        self.motion.setChecked(motion)
        self.motion.toggled.connect(self.motion_changed)
        form.addWidget(self.motion)
        layout.addWidget(frame)
        row = QHBoxLayout()
        for label, fn in (("Скопировать тему", self.copy_theme), ("Вставить тему", self.paste_theme),
                          ("Сбросить", self.reset)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        layout.addLayout(row)
        self.message = QLabel("")
        layout.addWidget(self.message)
        layout.addStretch()
        self.refresh()

    def color_button(self, label, key):
        b = QPushButton(label)
        def pick():
            color = QColorDialog.getColor(QColor(self.config[key]), self, label)
            if color.isValid():
                self.change(key, color.name())
        b.clicked.connect(pick)
        return b

    def add_slider(self, form, key, label, lo, hi):
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addStretch()
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setMaximumWidth(260)
        slider.valueChanged.connect(lambda v, k=key: self.change(k, v))
        self.sliders[key] = slider
        row.addWidget(slider)
        form.addLayout(row)

    def refresh(self):
        self.loading = True
        for key, card in self.cards.items():
            card.select(key == self.config["theme"])
        for key, slider in self.sliders.items():
            slider.setValue(self.config[key])
        self.bg.setCurrentIndex(self.bg.findData(self.config["background"]))
        self.font.setCurrentText(self.config["font"])
        self.preview.set_config(self.config)
        self.loading = False

    def change(self, key, value):
        if self.loading:
            return
        self.config[key] = value
        self.preview.set_config(self.config)
        self.timer.start(100)

    def choose_theme(self, key):
        self.config = theme_config(key, self.config)
        self.refresh()
        self.timer.start(100)

    def background_changed(self, index):
        self.change("background", self.bg.itemData(index))

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Фоновая картинка", "", "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path and not QPixmap(path).isNull():
            self.config["image"] = path
            self.config["background"] = "image"
            self.refresh()
            self.timer.start(100)

    def copy_theme(self):
        QApplication.clipboard().setText(json.dumps(self.config, ensure_ascii=False))
        self.message.setText("Тема скопирована.")

    def paste_theme(self):
        try:
            value = json.loads(QApplication.clipboard().text())
            if not isinstance(value, dict) or "theme" not in value:
                raise ValueError()
            self.config = normalize(value)
            self.refresh()
            self.timer.start(100)
            self.message.setText("Тема применена.")
        except (ValueError, TypeError):
            self.message.setText("В буфере нет подходящей темы.")

    def reset(self):
        self.config = DEFAULT.copy()
        self.refresh()
        self.timer.start(100)
        self.message.setText("Настройки оформления сброшены.")
