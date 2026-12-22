import math
import random
from PyQt6.QtCore import Qt, QObject, QPropertyAnimation, QEasingCurve, pyqtSignal, QRectF, QPointF, QSize
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QLinearGradient, QRadialGradient, QPen, QPixmap, QIcon
from PyQt6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QButtonGroup, QStackedWidget, QGraphicsOpacityEffect, QCheckBox)

PRESETS = {
    "graphite": ("Графит", "#d9dce0", (24, 25, 27), (84, 86, 90)),
    "silver": ("Серебро", "#f0f1f3", (32, 33, 35), (109, 112, 117)),
    "cold": ("Холодный", "#b8c5e1", (23, 27, 35), (73, 83, 106)),
}


class GlassBackdrop(QWidget):
    def __init__(self, preset="graphite"):
        super().__init__()
        self.setObjectName("glassRoot")
        self.preset = preset if preset in PRESETS else "graphite"
        self.cache = None

    def set_preset(self, preset):
        if preset in PRESETS:
            self.preset = preset
            self.cache = None
            self.update()

    def resizeEvent(self, event):
        self.cache = None
        super().resizeEvent(event)

    def draw_background(self):
        w, h = self.width(), self.height()
        if w < 1 or h < 1:
            return
        self.cache = QPixmap(w, h)
        p = QPainter(self.cache)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _, _, base, light = PRESETS[self.preset]
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor(*base))
        g.setColorAt(.5, QColor(9, 10, 12))
        g.setColorAt(1, QColor(*base))
        p.fillRect(self.rect(), g)
        for x, y, r, alpha in ((.23, .04, .62, 140), (.86, .65, .60, 105), (.05, .91, .42, 75)):
            glow = QRadialGradient(QPointF(w*x, h*y), max(w, h)*r)
            glow.setColorAt(0, QColor(*light, alpha))
            glow.setColorAt(1, QColor(*light, 0))
            p.fillRect(self.rect(), glow)
        curves = (
            ((-.12, .02), (.25, -.32), (.35, .58), (.58, .92), (.68, 1.08), (.21, 1.03), (-.12, .91)),
            ((.39, -.22), (.64, -.32), (.69, .39), (.89, .45), (1.01, .50), (1.02, .10), (1.11, -.13)),
        )
        for points in curves:
            path = QPainterPath(QPointF(w*points[0][0], h*points[0][1]))
            for i in (1, 4):
                path.cubicTo(*(QPointF(w*x, h*y) for x, y in points[i:i+3]))
            for width, alpha in ((62, 5), (42, 7), (27, 10), (16, 15), (9, 21), (4, 25), (1, 20)):
                p.setPen(QPen(QColor(*light, alpha), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(path)
        rng = random.Random(18)
        p.setPen(QPen(QColor(220, 225, 232, 9), 1))
        for _ in range(min(8500, w*h//130)):
            p.drawPoint(rng.randrange(w), rng.randrange(h))
        p.end()

    def paintEvent(self, event):
        if self.cache is None or self.cache.size() != self.size():
            self.draw_background()
        if self.cache:
            p = QPainter(self)
            p.drawPixmap(0, 0, self.cache)


def stylesheet(preset="graphite"):
    accent = PRESETS.get(preset, PRESETS["graphite"])[1]
    return """
QWidget { color:#e7e8eb; font-family:"Segoe UI"; font-size:13px; }
QWidget#glassRoot { background:transparent; }
QFrame#sidePanel, QFrame#glassPanel, QFrame#deck, QFrame#mixer {
 background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(68,70,74,225),stop:.18 rgba(30,31,34,238),stop:.72 rgba(19,20,23,242),stop:1 rgba(40,42,45,230));
 border:1px solid #525459; border-top:1px solid #77797d; border-radius:18px;
}
QFrame#sidePanel { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #343639,stop:.35 #1c1d20,stop:.8 #151619,stop:1 #292a2e); }
QFrame#deck QWidget, QFrame#mixer QWidget { background:transparent; }
QLabel#pageTitle { font-size:27px; font-weight:700; color:#f3f4f6; }
QLabel#muted, QLabel#sideCaption { color:#a6a8ad; }
QLabel#sideCaption { font-size:11px; }
QLabel#brandMark { background:#e4e6e9; color:#17181b; border-radius:10px; font-weight:800; font-size:15px; }
QPushButton, QComboBox, QLineEdit, QDoubleSpinBox, QSpinBox {
 background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #34363a,stop:1 #232529);
 border:1px solid #505258; border-radius:10px; padding:7px 11px; selection-background-color: #555960;
}
QPushButton:hover, QComboBox:hover { background:#42454a; border-color:#777a80; }
QPushButton:pressed { background:#55585d; }
QPushButton:checked { background:#505359; border-color:#999ca2; color:#fff; }
QPushButton:disabled { color:#777a80; background:#25272a; border-color:#383a3f; }
QPushButton#sideButton { text-align:left; padding:11px 12px; border:1px solid transparent; background:transparent; color:#b7b9bf; border-radius:11px; }
QPushButton#sideButton:hover { background:#323438; color:#fff; }
QPushButton#sideButton:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #55585c,stop:1 #34363a); border:1px solid #777a80; color:#fff; }
QPushButton#primary, QPushButton#performancePad:pressed { background:ACCENT; color:#17181b; font-weight:700; border:1px solid #f1f2f4; }
QFrame#deck QPushButton#performancePad { background:#303237; border:1px solid #55575d; border-radius:9px; color:#e8e9eb; font-weight:600; padding:5px; }
QFrame#deck QPushButton#performancePad:hover { background:#42454a; border-color:#8e9299; }
QFrame#deck QPushButton#performancePad:pressed { background:ACCENT; color:#17181b; }
QListWidget, QTreeView, QTableView, QPlainTextEdit { background:#18191c; alternate-background-color:#202226;
 border:1px solid #414348; border-radius:10px; selection-background-color:#50535a; selection-color:white; }
QListWidget#autoQueue { background:#1b1d20; border:1px dashed #62656b; border-radius:12px; padding:5px; }
QListWidget::item { padding:5px; }
QHeaderView::section { background:#303237; color:#b7b9bf; padding:6px; border:1px solid #414348; }
QSlider::groove:horizontal { height:5px; background:#1a1b1e; border:1px solid #505258; border-radius:3px; }
QSlider::sub-page:horizontal { background:ACCENT; border-radius:3px; }
QSlider::handle:horizontal { width:13px; margin:-6px 0; background:#c7c9ce; border:1px solid #f1f2f4; border-radius:5px; }
QSlider::groove:vertical { width:5px; background:#1a1b1e; border:1px solid #505258; border-radius:3px; }
QSlider::handle:vertical { height:13px; margin:0 -6px; background:#c7c9ce; border:1px solid #f1f2f4; border-radius:5px; }
QProgressBar { background:#191a1d; border:1px solid #494b50; border-radius:5px; min-height:9px; text-align:center; }
QProgressBar::chunk { background:ACCENT; border-radius:4px; }
QSplitter::handle { background:#414348; border-radius:2px; }
QCheckBox { spacing:9px; }
QCheckBox::indicator { width:17px; height:17px; border:1px solid #696c72; border-radius:5px; background:#26282c; }
QCheckBox::indicator:checked { background:ACCENT; border-color:#f0f1f3; }
QMenu { background:#282a2e; border:1px solid #5b5e64; padding:5px; }
QMenu::item { padding:7px 15px; border-radius:5px; }
QMenu::item:selected { background:#4a4d52; }
QTabWidget::pane { border:1px solid #494b50; border-radius:10px; background:#222428; }
QTabBar::tab { background:#292b2f; border:1px solid #484a50; padding:8px 13px; border-radius:8px; }
QTabBar::tab:selected { background:#505359; }
QScrollBar:vertical { background:#202226; width:9px; border-radius:4px; }
QScrollBar::handle:vertical { background:#5a5d63; min-height:25px; border-radius:4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
""".replace("ACCENT", accent)


def panel():
    frame = QFrame()
    frame.setObjectName("glassPanel")
    return frame


def navigation_icon(symbol):
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#cdd0d6"), 1.6, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if symbol == "◉":
        p.drawEllipse(3, 3, 18, 18)
        p.drawEllipse(9, 9, 6, 6)
    elif symbol == "≋":
        for y in (7, 12, 17):
            path = QPainterPath(QPointF(3, y))
            path.cubicTo(8, y-5, 15, y+5, 21, y)
            p.drawPath(path)
    elif symbol == "↓":
        p.drawLine(12, 3, 12, 16)
        p.drawLine(7, 11, 12, 16)
        p.drawLine(12, 16, 17, 11)
        p.drawLine(4, 20, 20, 20)
    elif symbol == "⌕":
        p.drawEllipse(3, 3, 13, 13)
        p.drawLine(14, 14, 21, 21)
    elif symbol == "◈":
        path = QPainterPath(QPointF(12, 2))
        for x, y in ((22, 12), (12, 22), (2, 12), (12, 2)):
            path.lineTo(x, y)
        p.drawPath(path)
        p.drawEllipse(9, 9, 6, 6)
    else:
        p.drawEllipse(5, 5, 14, 14)
        p.drawEllipse(9, 9, 6, 6)
        for x1, y1, x2, y2 in ((12, 2, 12, 5), (12, 19, 12, 22),
                               (2, 12, 5, 12), (19, 12, 22, 12)):
            p.drawLine(x1, y1, x2, y2)
    p.end()
    return QIcon(pixmap)


class Sidebar(QFrame):
    selected = pyqtSignal(int)

    def __init__(self, brand, subtitle, entries):
        super().__init__()
        self.setObjectName("sidePanel")
        self.setFixedWidth(190)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 15, 11, 13)
        layout.setSpacing(6)
        head = QHBoxLayout()
        mark = QLabel(brand[:2].upper())
        mark.setObjectName("brandMark")
        mark.setFixedSize(38, 38)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(mark)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        name = QLabel(brand)
        name.setStyleSheet("font-weight:700;font-size:14px;")
        titles.addWidget(name)
        sub = QLabel(subtitle)
        sub.setObjectName("sideCaption")
        titles.addWidget(sub)
        head.addLayout(titles, 1)
        layout.addLayout(head)
        layout.addSpacing(19)
        self.group = QButtonGroup(self)
        self.buttons = []
        for i, (symbol, text) in enumerate(entries):
            b = QPushButton(text)
            b.setIcon(navigation_icon(symbol))
            b.setIconSize(QSize(19, 19))
            b.setObjectName("sideButton")
            b.setCheckable(True)
            self.group.addButton(b, i)
            b.clicked.connect(lambda checked=False, k=i: self.selected.emit(k))
            self.buttons.append(b)
            layout.addWidget(b)
        self.buttons[0].setChecked(True)
        layout.addStretch()
        foot = QLabel("Локальная студия\nWindows")
        foot.setObjectName("sideCaption")
        foot.setWordWrap(True)
        layout.addWidget(foot)

    def select(self, index):
        self.buttons[index].setChecked(True)


class FadeStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.animation = None
        self.effect_page = None

    def go(self, index, animated=True):
        if self.currentIndex() == index:
            return
        if self.animation:
            self.animation.stop()
            self.animation.deleteLater()
            self.animation = None
        if self.effect_page:
            self.effect_page.setGraphicsEffect(None)
            self.effect_page = None
        self.setCurrentIndex(index)
        if not animated:
            return
        page = self.currentWidget()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        self.effect_page = page
        self.animation = QPropertyAnimation(effect, b"opacity", self)
        self.animation.setDuration(240)
        self.animation.setStartValue(.45)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(self.finish)
        self.animation.start()

    def finish(self):
        if self.effect_page:
            self.effect_page.setGraphicsEffect(None)
            self.effect_page = None
        if self.animation:
            self.animation.deleteLater()
            self.animation = None


class AppearancePage(QWidget):
    preset_changed = pyqtSignal(str)
    motion_changed = pyqtSignal(bool)

    def __init__(self, preset, motion):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        title = QLabel("Цветовая тема")
        title.setStyleSheet("font-size:20px;font-weight:700;")
        layout.addWidget(title)
        desc = QLabel("Выбери оттенок фона и элементов. Изменения применяются сразу.")
        desc.setObjectName("muted")
        layout.addWidget(desc)
        frame = panel()
        row = QHBoxLayout(frame)
        row.setContentsMargins(18, 18, 18, 18)
        self.group = QButtonGroup(self)
        for key, (name, accent, base, light) in PRESETS.items():
            b = QPushButton(name)
            b.setCheckable(True)
            b.setMinimumHeight(56)
            b.setStyleSheet(f"border-bottom:3px solid {accent};")
            b.setChecked(key == preset)
            self.group.addButton(b)
            b.clicked.connect(lambda checked=False, k=key: self.preset_changed.emit(k))
            row.addWidget(b)
            b.setProperty("preset", key)
        layout.addWidget(frame)
        motion_panel = panel()
        motion_layout = QVBoxLayout(motion_panel)
        motion_layout.setContentsMargins(18, 16, 18, 16)
        self.motion = QCheckBox("Плавные переходы между разделами")
        self.motion.setChecked(motion)
        self.motion.toggled.connect(self.motion_changed)
        motion_layout.addWidget(self.motion)
        help_text = QLabel("Отключи анимацию, если предпочитаешь мгновенное переключение.")
        help_text.setObjectName("muted")
        motion_layout.addWidget(help_text)
        layout.addWidget(motion_panel)
        layout.addStretch()

    def select_preset(self, preset):
        for b in self.group.buttons():
            if b.property("preset") == preset:
                b.setChecked(True)
