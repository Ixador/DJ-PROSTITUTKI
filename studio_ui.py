import math
import time
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QLinearGradient
from PyQt6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QButtonGroup, QGridLayout, QComboBox)
from dj_widgets import Platter, Knob, PerformancePad, button, clock_text
from audio_engine import RATE

A_COLOR = "#dedfe3"
B_COLOR = "#9ca4b1"


class Overview(QWidget):
    seek = pyqtSignal(int, float)
    def __init__(self):
        super().__init__()
        self.peaks = [np.zeros(400), np.zeros(400)]
        self.progress = [0, 0]
        self.grids = [(0, 0, 0), (0, 0, 0)]
        self.setMinimumHeight(78)
        self.setMaximumHeight(125)
        self.setToolTip("Нажмите на верхнюю или нижнюю волну для перемотки")

    def mousePressEvent(self, e):
        self.seek.emit(int(e.position().y() >= self.height()/2),
                       max(0, min(1, e.position().x()/max(1, self.width()))))

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101214"))
        w, h = self.width(), self.height()
        for deck, color in enumerate((A_COLOR, B_COLOR)):
            cy = h*(.25+.5*deck)
            p.setPen(QPen(QColor("#272a2e"), 1))
            p.drawLine(QPointF(0, cy), QPointF(w, cy))
            length, bpm, origin = self.grids[deck]
            if length and bpm:
                beat = RATE*60/bpm
                first = origin % beat
                stride = max(1, math.ceil(length/beat/max(1, w/5)))
                p.setPen(QPen(QColor("#394047"), 1))
                for pos in np.arange(first, length, beat*stride):
                    x = pos/length*w
                    p.drawLine(QPointF(x, cy-h*.19), QPointF(x, cy+h*.19))
            step = w/len(self.peaks[deck])
            for n, value in enumerate(self.peaks[deck]):
                size = min(h*.22, max(.5, float(value)*h*.55))
                c = QColor(color if n/len(self.peaks[deck]) <= self.progress[deck] else "#515a62")
                p.setPen(QPen(c, max(1, step*.8)))
                p.drawLine(QPointF(n*step, cy-size), QPointF(n*step, cy+size))
            p.setPen(QPen(QColor(color), 2))
            x = self.progress[deck]*w
            p.drawLine(QPointF(x, cy-h*.23), QPointF(x, cy+h*.23))
        p.setPen(QPen(QColor("#687078"), 1))
        p.drawLine(QPointF(w/2, 0), QPointF(w/2, h))


class Vinyl(Platter):
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2-7, self.height()/2)
        r = min(self.width()-22, self.height())/2-8
        p.setPen(QPen(QColor("#42464b"), 2))
        p.setBrush(QColor("#151719"))
        p.drawEllipse(QPointF(0, 0), r+3, r+3)
        p.save()
        p.rotate(self.angle)
        for n in range(32):
            rr = r*(.35+n*.0195)
            p.setPen(QPen(QColor("#292c2f" if n%3 else "#36393c"), 1))
            p.drawEllipse(QPointF(0, 0), rr, rr)
        p.setPen(QPen(QColor("#81868a"), 1.5))
        for n in range(100):
            a = n*2*math.pi/100
            p.drawPoint(QPointF(math.cos(a)*r*.98, math.sin(a)*r*.98))
        p.setPen(QPen(self.color, 2))
        p.setBrush(QColor("#23292d"))
        p.drawEllipse(QPointF(0, 0), r*.31, r*.31)
        p.setPen(QPen(self.color, 3))
        p.drawLine(QPointF(0, -r*.17), QPointF(0, -r*.27))
        p.setBrush(QColor("#aeb6ba"))
        p.drawEllipse(QPointF(0, 0), 3, 3)
        p.restore()
        # Tonearm on the right of the platter
        p.setPen(QPen(QColor("#7e858a"), 4))
        p.drawLine(QPointF(r*.89, -r*.78), QPointF(r*1.04, -r*.23))
        p.drawLine(QPointF(r*1.04, -r*.23), QPointF(r*.91, r*.42))
        p.setPen(QPen(QColor("#a1a7aa"), 2))
        p.setBrush(QColor("#24282b"))
        p.drawEllipse(QPointF(r*.89, -r*.78), 7, 7)
        p.setBrush(QColor("#747b80"))
        p.drawRoundedRect(QRectF(r*.86, r*.36, 7, 14), 2, 2)


def vertical_slider(lo, hi, value):
    s = QSlider(Qt.Orientation.Vertical)
    s.setRange(lo, hi)
    s.setValue(value)
    return s


class DeckView(QFrame):
    dropped = pyqtSignal(str, int)
    def __init__(self, window, index, color):
        super().__init__()
        self.window, self.i, self.color = window, index, color
        self.setObjectName("deck")
        self.setAcceptDrops(True)
        self.mode = 0
        self.fx_active = None
        self.fx_saved = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(5)
        head = QHBoxLayout()
        badge = QLabel("АБ"[index])
        badge.setStyleSheet(f"background:{color};color:#101214;font-weight:800;padding:6px;")
        self.title = QLabel("Перетащите трек на деку")
        self.title.setStyleSheet("font-weight:600;")
        self.title.setMinimumWidth(80)
        self.tempo = QLabel("— уд/мин")
        self.elapsed = QLabel("00:00")
        head.addWidget(badge)
        head.addWidget(self.title, 1)
        head.addWidget(self.tempo)
        head.addWidget(self.elapsed)
        outer.addLayout(head)
        body = QHBoxLayout()
        body.setSpacing(5)
        padbox = QVBoxLayout()
        padbox.setSpacing(4)
        padbox.addWidget(QLabel("ПЭДЫ · РЕЖИМ"))
        modes = QGridLayout()
        self.mode_buttons = []
        self.group = QButtonGroup(self)
        for n, name in enumerate(("Битсетка", "Перемотки", "Скретч", "Сэмплер")):
            b = button(name, lambda checked=False, k=n: self.set_mode(k))
            b.setCheckable(True)
            self.group.addButton(b)
            modes.addWidget(b, n//2, n%2)
            self.mode_buttons.append(b)
        self.mode_buttons[0].setChecked(True)
        padbox.addLayout(modes)
        self.extra = QComboBox()
        self.extra.addItems(["Доп. режимы…", "Метки", "Петли", "Эффекты эквалайзера", "Ролл", "Слайсер"])
        self.extra.currentIndexChanged.connect(self.extra_mode)
        padbox.addWidget(self.extra)
        grid = QGridLayout()
        self.pads = []
        for n in range(4):
            b = PerformancePad(n)
            b.setObjectName("performancePad")
            b.pressed.connect(lambda k=n: window.pad_press(index, self.mode, k))
            b.released.connect(lambda k=n: window.pad_release(index, self.mode, k))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _, k=n: self.pad_menu(k))
            grid.addWidget(b, n//2, n%2)
            self.pads.append(b)
        padbox.addLayout(grid)
        self.set_mode(0)
        padbox.addStretch()
        padwidget = QWidget()
        padwidget.setLayout(padbox)
        self.vinyl = Vinyl(color)
        self.vinyl.scratched.connect(lambda delta, held: window.scratch(index, delta, held))
        pitchbox = QVBoxLayout()
        pitchbox.addWidget(QLabel("Темп"))
        self.pitch = vertical_slider(-16, 16, 0)
        self.pitch.valueChanged.connect(lambda v: window.pitch(index, v))
        pitchbox.addWidget(self.pitch, 1, Qt.AlignmentFlag.AlignHCenter)
        pitchwidget = QWidget()
        pitchwidget.setLayout(pitchbox)
        if index == 0:
            body.addWidget(padwidget, 2)
            body.addWidget(self.vinyl, 3)
            body.addWidget(pitchwidget)
        else:
            body.addWidget(pitchwidget)
            body.addWidget(self.vinyl, 3)
            body.addWidget(padwidget, 2)
        outer.addLayout(body, 1)
        transport = QHBoxLayout()
        transport.addWidget(button("Метка", lambda: window.main_cue(index)))
        self.play = button("▶ / Ⅱ", lambda: window.play(index))
        self.play.setStyleSheet(f"background:{color};color:#101214;font-weight:700;")
        transport.addWidget(self.play)
        transport.addWidget(button("Синхр.", lambda: window.sync(index)))
        transport.addWidget(button("■", lambda: window.stop(index)))
        outer.addLayout(transport)

    def set_mode(self, mode):
        self.mode = mode
        if mode < 4:
            self.mode_buttons[mode].setChecked(True)
            self.extra.blockSignals(True)
            self.extra.setCurrentIndex(0)
            self.extra.blockSignals(False)
        else:
            self.group.setExclusive(False)
            for b in self.mode_buttons:
                b.setChecked(False)
            self.group.setExclusive(True)
        labels = (("Тап темпа","Сетка здесь","−¼ доли","+¼ доли"),
                  ("−8 долей","−4 доли","+4 доли","+8 долей"),
                  ("Бэйби","Флэр","Джет","Спинбэк"),
                  ("Сэмпл 1","Сэмпл 2","Сэмпл 3","Сэмпл 4"),
                  ("Метка 1","Метка 2","Метка 3","Метка 4"),
                  ("1 доля","2 доли","4 доли","8 долей"),
                  ("Срез низ.","Срез верх.","Бас +","Сброс"),
                  ("¼ доли","½ доли","1 доля","2 доли"),
                  ("Срез −1","Срез 0","Срез +1","Срез +2"))
        for b, label in zip(self.pads, labels[mode]):
            b.setText(label)
            b.set_tint(("#89b9ec", "#b8a0ee", "#eea777", "#85c7b5", "#89b9ec",
                        "#85c7b5", "#ed9eaa", "#b8a0ee", "#e7c77f")[mode])
            b.set_latched(False)
            b.setToolTip("ПКМ — выбрать звуковой файл" if mode == 3 else "")

    def extra_mode(self, index):
        if index:
            self.set_mode(index+3)

    def pad_menu(self, k):
        if self.mode == 3:
            self.window.load_sample(self.i, k)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.dropped.emit(paths[0], self.i)
            e.acceptProposedAction()

    def update_state(self, d, dt):
        self.title.setText(d.title if len(d.data) else "Перетащите трек на деку")
        self.tempo.setText(f"{d.bpm*d.rate:.1f} уд/мин" if d.bpm else "— уд/мин")
        self.elapsed.setText(clock_text(d.pos/RATE))
        self.vinyl.progress = d.pos/max(1, len(d.data)-1)
        if d.playing and not d.held:
            self.vinyl.angle = (self.vinyl.angle + dt*180*d.rate) % 360
        self.vinyl.update()
        if self.mode == 4:
            for n, b in enumerate(self.pads):
                b.setText(("● " if d.cues[n] is not None else "") + f"Метка {n+1}")
                b.set_latched(d.cues[n] is not None)
        elif self.mode == 3:
            for n, b in enumerate(self.pads):
                b.setText(self.window.sample_names[self.i][n] or f"Сэмпл {n+1}")


class Mixer(QFrame):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("mixer")
        self.setFixedWidth(210)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 6, 5, 6)
        layout.setSpacing(3)
        layout.addWidget(QLabel("МИКШЕР"), 0, Qt.AlignmentFlag.AlignHCenter)
        grid = QGridLayout()
        grid.setSpacing(2)
        self.volumes = []
        self.trim_knobs = []
        self.eq_knobs = [[], []]
        for i, color in enumerate((A_COLOR, B_COLOR)):
            s = vertical_slider(0, 100, 80)
            s.valueChanged.connect(lambda v, k=i: window.volume(k, v))
            grid.addWidget(s, 1, 0 if i == 0 else 3, 4, 1, Qt.AlignmentFlag.AlignHCenter)
            self.volumes.append(s)
            grid.addWidget(QLabel("АБ"[i]), 0, i+1, Qt.AlignmentFlag.AlignHCenter)
            trim_box = QVBoxLayout()
            trim_box.setSpacing(0)
            trim = Knob(-12, 12, 0, color)
            trim.setToolTip("Усиление деки · 0 дБ")
            trim.valueChanged.connect(lambda v, k=i, knob=trim: window.trim(k, v, knob))
            trim_box.addWidget(trim, 0, Qt.AlignmentFlag.AlignHCenter)
            trim_box.addWidget(QLabel("Гейн · дБ"), 0, Qt.AlignmentFlag.AlignHCenter)
            grid.addLayout(trim_box, 1, i+1)
            self.trim_knobs.append(trim)
            for j, name in enumerate(("Верх", "Серед.", "Низ")):
                box = QVBoxLayout()
                box.setSpacing(0)
                knob = Knob(-24, 12, 0, color)
                knob.setFixedSize(44, 44)
                # Knob paints at 52 px, so retain its native dimensions.
                knob.setFixedSize(52, 52)
                knob.valueChanged.connect(lambda v, k=i, band=2-j: window.eq(k, band, v))
                self.eq_knobs[i].append(knob)
                box.addWidget(knob, 0, Qt.AlignmentFlag.AlignHCenter)
                box.addWidget(QLabel(name), 0, Qt.AlignmentFlag.AlignHCenter)
                grid.addLayout(box, j+2, i+1)
        layout.addLayout(grid, 1)
        self.cross = QSlider(Qt.Orientation.Horizontal)
        self.cross.setRange(0, 1000)
        self.cross.setValue(500)
        self.cross.valueChanged.connect(window.cross)
        layout.addWidget(QLabel("А  ↔  Б"), 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.cross)
        row = QHBoxLayout()
        row.addWidget(button("А → Б", lambda: window.manual_fade(1)))
        row.addWidget(button("Б → А", lambda: window.manual_fade(0)))
        layout.addLayout(row)
