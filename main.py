import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd
from scipy import signal
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QIcon
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QLineEdit, QComboBox, QFileDialog,
    QSlider, QFrame, QGridLayout, QMessageBox, QDial)

RATE = 44100
MAX_SECONDS = 900
BG = "#0b101b"
PANEL = "#151e2d"
TEXT = "#e5edf7"
MUTED = "#91a4be"
CYAN = "#24e0da"
PINK = "#fb5da8"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def executable(name):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for p in (root / "bin" / (name + ".exe"), root / (name + ".exe")):
        if p.is_file():
            return str(p)
    if name == "ffmpeg":
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    return shutil.which(name)


def decode(path):
    cmd = [executable("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path),
           "-t", str(MAX_SECONDS + 1), "-vn", "-f", "f32le", "-acodec",
           "pcm_f32le", "-ac", "2", "-ar", str(RATE), "pipe:1"]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=CREATE_NO_WINDOW, check=True)
    data = np.frombuffer(result.stdout, dtype="<f4").reshape(-1, 2).copy()
    if not len(data) or len(data) > RATE * MAX_SECONDS:
        raise ValueError("Пустой трек или длительность более 15 минут.")
    np.nan_to_num(data, copy=False)
    np.clip(data, -1, 1, out=data)
    return data


def analyze(data):
    mono = data.mean(axis=1)
    edges = np.linspace(0, len(mono), 401, dtype=int)
    peaks = np.array([np.max(np.abs(mono[a:b])) if b > a else 0
                      for a, b in zip(edges[:-1], edges[1:])])
    hop = 512
    n = len(mono) // hop
    bpm = 0.0
    if n > 100:
        energy = np.sqrt(np.mean(mono[:n * hop].reshape(n, hop) ** 2, axis=1))
        onset = np.maximum(0, np.diff(energy))
        corr = signal.correlate(onset, onset, method="fft", mode="full")[len(onset)-1:]
        lo, hi = int(60 * RATE / hop / 180), int(60 * RATE / hop / 75)
        if len(corr) > hi and np.max(corr[lo:hi]) > 1e-8:
            lag = lo + int(np.argmax(corr[lo:hi]))
            bpm = round(60 * RATE / hop / lag, 1)
    return peaks, bpm


class Deck:
    def __init__(self):
        self.data = np.empty((0, 2), dtype=np.float32)
        self.pos = 0.0
        self.playing = False
        self.rate = 1.0
        self.volume = 0.8
        self.eq = [0.0, 0.0, 0.0]
        self.gain = 0.0
        self.held = False
        self.scrub = 0.0
        self.scrub_until = 0.0
        self.loop = False
        self.loop_start = self.loop_end = 0.0
        self.cues = [None] * 4
        self.low_zi = np.zeros((1, 2))
        self.high_zi = np.zeros((1, 2))
        self.bpm = 0.0
        self.peaks = np.zeros(400)
        self.title = "Нет трека"

    def reset_filter(self):
        self.low_zi.fill(0)
        self.high_zi.fill(0)

    def render(self, frames, target):
        out = np.zeros((frames, 2), dtype=np.float32)
        if not len(self.data):
            return out
        rate = (self.scrub if time.monotonic() < self.scrub_until else 0) if self.held else (self.rate if self.playing else 0)
        if rate:
            positions = self.pos + np.arange(frames) * rate
            if self.loop and not self.held and self.loop_end > self.loop_start:
                positions = self.loop_start + (positions - self.loop_start) % (self.loop_end - self.loop_start)
            valid = (positions >= 0) & (positions < len(self.data) - 1)
            p = np.clip(positions, 0, len(self.data) - 1)
            i = p.astype(np.int64)
            frac = (p - i)[:, None]
            out[:] = self.data[i] * (1-frac) + self.data[np.minimum(i+1, len(self.data)-1)] * frac
            out[~valid] = 0
            if not self.held:
                self.pos += frames * rate
            if self.loop and not self.held and self.loop_end > self.loop_start:
                self.pos = self.loop_start + (self.pos-self.loop_start) % (self.loop_end-self.loop_start)
            elif self.pos >= len(self.data)-1 or self.pos < 0:
                self.pos = min(max(self.pos, 0), len(self.data)-1)
                self.playing = False
        # Two one-pole crossovers split the signal into three complementary bands.
        low, self.low_zi = signal.lfilter([LOW_A], [1, -(1-LOW_A)], out, axis=0, zi=self.low_zi)
        upper, self.high_zi = signal.lfilter([HIGH_A], [1, -(1-HIGH_A)], out, axis=0, zi=self.high_zi)
        gains = np.power(10.0, np.array(self.eq) / 20)
        out = low*gains[0] + (upper-low)*gains[1] + (out-upper)*gains[2]
        ramp = np.linspace(self.gain, target, frames, dtype=np.float32)
        self.gain = target
        return (out * ramp[:, None]).astype(np.float32)


LOW_A = 1 - math.exp(-2 * math.pi * 250 / RATE)
HIGH_A = 1 - math.exp(-2 * math.pi * 2500 / RATE)


class Engine:
    def __init__(self):
        self.decks = [Deck(), Deck()]
        self.lock = threading.RLock()
        self.cross = 0.5
        self.master = 0.75
        self.stream = None
        self.error = ""
        self.xruns = 0

    def callback(self, out, frames, timing, status):
        if status:
            self.xruns += 1
        with self.lock:
            # Equal-power crossfade.
            a = self.decks[0].render(frames, self.decks[0].volume * math.cos(self.cross*math.pi/2))
            b = self.decks[1].render(frames, self.decks[1].volume * math.sin(self.cross*math.pi/2))
            out[:] = np.clip((a+b)*self.master, -1, 1)

    def start(self):
        try:
            self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="float32",
                                          blocksize=512, callback=self.callback)
            self.stream.start()
        except Exception as e:
            self.error = str(e)

    def close(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()


class Bridge(QObject):
    loaded = pyqtSignal(int, object, object, float, str)
    failed = pyqtSignal(str)
    status = pyqtSignal(str)


def clock_text(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds//60:02}:{seconds%60:02}"


class Platter(QWidget):
    scratched = pyqtSignal(float, bool)
    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.angle = 0
        self.peaks = np.zeros(400)
        self.progress = 0
        self.drag = None
        self.setMinimumSize(180, 180)

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        return QSize(240, 240)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = self.pointer_angle(e.position())
            self.scratched.emit(0, True)

    def pointer_angle(self, p):
        return math.atan2(p.y()-self.height()/2, p.x()-self.width()/2)

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            angle = self.pointer_angle(e.position())
            delta = (angle-self.drag+math.pi) % (2*math.pi)-math.pi
            self.drag = angle
            self.angle += math.degrees(delta)
            self.scratched.emit(delta, True)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            self.scratched.emit(0, False)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2, self.height()/2)
        r = min(self.width(), self.height())/2 - 9
        p.setPen(QPen(self.color, 2))
        p.setBrush(QColor("#0a111c"))
        p.drawEllipse(QPointF(0, 0), r, r)
        p.save()
        p.rotate(self.angle)
        for i in range(13):
            rr = r*(0.36+i*0.047)
            p.setPen(QPen(QColor("#263446" if i%2 else "#304155"), 1))
            p.drawEllipse(QPointF(0, 0), rr, rr)
        for i in range(56):
            p.rotate(360/56)
            p.setPen(QPen(QColor("#233447"), 1))
            p.drawLine(QPointF(0, -r*.91), QPointF(0, -r*.96))
        p.setPen(QPen(self.color, 4))
        p.drawLine(QPointF(0, -r*.72), QPointF(0, -r*.87))
        p.restore()
        p.setPen(QPen(self.color, 2))
        p.setBrush(QColor("#192b3b"))
        p.drawEllipse(QPointF(0, 0), r*.29, r*.29)
        p.setPen(QPen(QColor("#9db2c9"), 1))
        p.drawEllipse(QPointF(0, 0), 4, 4)
        p.setPen(QPen(self.color, 3))
        p.drawArc(QRectF(-r-5, -r-5, 2*r+10, 2*r+10), 90*16, -int(self.progress*360*16))


class Waveform(QWidget):
    seek = pyqtSignal(float)
    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.peaks = np.zeros(400)
        self.progress = 0
        self.setMinimumHeight(52)
        self.setMaximumHeight(70)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        self.seek.emit(max(0, min(1, e.position().x()/max(1, self.width()))))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b1420"))
        w, h = self.width(), self.height()
        step = w / len(self.peaks)
        for i, v in enumerate(self.peaks):
            c = self.color if i/len(self.peaks) <= self.progress else QColor("#496077")
            p.setPen(QPen(c, max(1, step*.8)))
            length = max(1, min(1, float(v)*2.1)*h*.43)
            p.drawLine(QPointF(i*step, h/2-length), QPointF(i*step, h/2+length))
        p.setPen(QPen(QColor("white"), 2))
        p.drawLine(QPointF(self.progress*w, 0), QPointF(self.progress*w, h))


class Knob(QDial):
    def __init__(self, lo, hi, value, color):
        super().__init__()
        self.color = QColor(color)
        self.setRange(lo, hi)
        self.setValue(value)
        self.setNotchesVisible(False)
        self.setFixedSize(52, 52)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(26, 26)
        f = (self.value()-self.minimum()) / max(1, self.maximum()-self.minimum())
        rect = QRectF(-21, -21, 42, 42)
        p.setPen(QPen(QColor("#34455b"), 3))
        p.drawArc(rect, 225*16, -270*16)
        p.setPen(QPen(self.color, 3))
        p.drawArc(rect, 225*16, -int(270*f*16))
        p.setBrush(QColor("#202e40"))
        p.setPen(QPen(QColor("#42536a"), 1))
        p.drawEllipse(QPointF(0, 0), 16, 16)
        p.rotate(-135 + 270*f)
        p.setPen(QPen(self.color, 3))
        p.drawLine(QPointF(0, -7), QPointF(0, -14))


def button(text, fn):
    b = QPushButton(text)
    b.clicked.connect(fn)
    return b


class DeckPanel(QFrame):
    def __init__(self, window, index, color):
        super().__init__()
        self.window, self.index, self.color = window, index, color
        self.setObjectName("deck")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        head = QHBoxLayout()
        label = QLabel("DECK " + "AB"[index])
        label.setStyleSheet(f"color:{color};font-size:19px;font-weight:800;")
        head.addWidget(label)
        head.addStretch()
        head.addWidget(button("Открыть файл", lambda: window.open_file(index)))
        layout.addLayout(head)
        self.title = QLabel("Нет трека")
        self.title.setStyleSheet("font-size:15px;font-weight:600;")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.wave = Waveform(color)
        self.wave.seek.connect(lambda f: window.seek(index, f))
        layout.addWidget(self.wave)
        center = QHBoxLayout()
        self.platter = Platter(color)
        self.platter.scratched.connect(lambda d, held: window.scratch(index, d, held))
        center.addWidget(self.platter, 1)
        controls = QVBoxLayout()
        self.time = QLabel("00:00 / 00:00")
        self.time.setStyleSheet("font-size:14px;font-weight:600;")
        controls.addWidget(self.time)
        self.bpm = QLabel("BPM —")
        controls.addWidget(self.bpm)
        controls.addWidget(button("TAP BPM", lambda: window.tap(index)))
        controls.addWidget(button("SYNC", lambda: window.sync(index)))
        self.loop = button("LOOP 4", lambda: window.toggle_loop(index))
        controls.addWidget(self.loop)
        center.addLayout(controls)
        layout.addLayout(center)
        transport = QHBoxLayout()
        self.play = button("▶  PLAY", lambda: window.play(index))
        self.play.setObjectName("play")
        transport.addWidget(self.play)
        transport.addWidget(button("■", lambda: window.stop(index)))
        self.cue_buttons = []
        for n in range(4):
            b = button(f"C{n+1}", lambda checked=False, k=n: window.cue(index, k))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _, k=n: window.clear_cue(index, k))
            self.cue_buttons.append(b)
            transport.addWidget(b)
        layout.addLayout(transport)
        knobs = QHBoxLayout()
        self.knobs = []
        for name, lo, hi, value in (("VOL", 0, 100, 80), ("PITCH", -16, 16, 0),
                                     ("LOW", -24, 12, 0), ("MID", -24, 12, 0),
                                     ("HIGH", -24, 12, 0)):
            box = QVBoxLayout()
            box.setSpacing(1)
            box.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            knob = Knob(lo, hi, value, color)
            val = QLabel(str(value))
            val.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title = QLabel(name)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.addWidget(title)
            box.addWidget(knob)
            box.addWidget(val)
            knobs.addLayout(box)
            self.knobs.append(knob)
            knob.valueChanged.connect(lambda v, n=name, l=val: window.knob(index, n, v, l))
        layout.addLayout(knobs)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DJ PROSTITUTKI • Studio")
        self.resize(1120, 820)
        self.setMinimumSize(900, 690)
        self.engine = Engine()
        self.bridge = Bridge()
        self.bridge.loaded.connect(self.loaded)
        self.bridge.failed.connect(self.failed)
        self.bridge.status.connect(self.status)
        self.pending = set()
        self.taps = [[], []]
        self.fade = None
        self.last = time.monotonic()
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        header = QHBoxLayout()
        brand = QLabel("DJ PROSTITUTKI")
        brand.setStyleSheet("font-size:26px;font-weight:900;color:#24e0da;letter-spacing:2px;")
        header.addWidget(brand)
        header.addStretch()
        header.addWidget(QLabel("NATIVE MIXING STUDIO"))
        layout.addLayout(header)
        search = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Название песни или исполнитель")
        self.query.returnPressed.connect(self.search)
        search.addWidget(self.query, 1)
        self.destination = QComboBox()
        self.destination.addItems(["Свободная дека", "Deck A", "Deck B"])
        search.addWidget(self.destination)
        search.addWidget(button("Поиск и запуск", self.search))
        layout.addLayout(search)
        decks = QHBoxLayout()
        self.panels = [DeckPanel(self, i, c) for i, c in enumerate([CYAN, PINK])]
        for panel in self.panels:
            decks.addWidget(panel, 1)
        layout.addLayout(decks, 1)
        mixer = QFrame()
        mixer.setObjectName("deck")
        mix = QVBoxLayout(mixer)
        row = QHBoxLayout()
        row.addWidget(QLabel("A"))
        self.cross = QSlider(Qt.Orientation.Horizontal)
        self.cross.setRange(0, 1000)
        self.cross.setValue(500)
        self.cross.valueChanged.connect(self.cross_changed)
        row.addWidget(self.cross, 1)
        row.addWidget(QLabel("B"))
        row.addWidget(QLabel("MASTER"))
        master = QSlider(Qt.Orientation.Horizontal)
        master.setRange(0, 100)
        master.setValue(75)
        master.setMaximumWidth(130)
        master.valueChanged.connect(self.master_changed)
        row.addWidget(master)
        mix.addLayout(row)
        actions = QHBoxLayout()
        actions.addWidget(QLabel("Переход"))
        self.preset = QComboBox()
        self.preset.addItems(["Мягкий · 8 сек", "Быстрый · 3 сек", "Длинный · 16 сек"])
        actions.addWidget(self.preset)
        actions.addWidget(button("A → B", lambda: self.start_fade(1)))
        actions.addWidget(button("B → A", lambda: self.start_fade(0)))
        actions.addStretch()
        actions.addWidget(QLabel("Кроссфейдер"))
        mix.addLayout(actions)
        layout.addWidget(mixer)
        self.info = QLabel("Готово · Правый клик по C1–C4 удаляет метку")
        layout.addWidget(self.info)
        self.setStyleSheet(STYLE)
        self.engine.start()
        if self.engine.error:
            self.status("Ошибка аудиоустройства: " + self.engine.error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

    def status(self, s):
        self.info.setText(s)

    def failed(self, s):
        self.pending.clear()
        self.status("Ошибка: " + s)
        QMessageBox.warning(self, "DJ PROSTITUTKI", s)

    def open_file(self, i):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть аудио", "",
            "Аудио (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.aiff *.opus);;Все файлы (*)")
        if path:
            self.job(i, path, False)

    def search(self):
        q = self.query.text().strip()
        if not q:
            return
        choice = self.destination.currentIndex()
        with self.engine.lock:
            free = [i for i, d in enumerate(self.engine.decks) if not len(d.data) and i not in self.pending]
        if choice == 0 and not free:
            self.status("Обе деки заняты. Выберите деку для замены.")
            return
        self.job(free[0] if choice == 0 else choice-1, q, True)

    def job(self, i, source, online):
        if i in self.pending:
            self.status("Эта дека уже загружается.")
            return
        self.pending.add(i)
        self.status(f"Deck {'AB'[i]} · загрузка…")
        def worker():
            try:
                if online:
                    import yt_dlp
                    with tempfile.TemporaryDirectory(prefix="dj_pro_") as folder:
                        opts = {"format": "bestaudio/best", "noplaylist": True,
                                "outtmpl": str(Path(folder) / "track.%(ext)s"),
                                "quiet": True, "no_warnings": True, "socket_timeout": 20,
                                "max_filesize": 200_000_000,
                                "match_filter": yt_dlp.utils.match_filter_func(f"!is_live & duration <= {MAX_SECONDS}")}
                        deno = executable("deno")
                        if deno:
                            opts["js_runtimes"] = {"deno": {"path": deno}}
                        with yt_dlp.YoutubeDL(opts) as ydl:
                            meta = ydl.extract_info("ytsearch1:" + source, download=True)
                            entries = meta.get("entries", [])
                            item = next((x for x in entries if x), None)
                            if not item:
                                raise ValueError("Ничего не найдено или трек недоступен.")
                            path = ydl.prepare_filename(item)
                            title = item.get("title") or source
                        data = decode(path)
                        # Save the downloaded audio as WAV in the temporary directory.
                        with wave.open(str(Path(folder) / "audio.wav"), "wb") as w:
                            w.setnchannels(2)
                            w.setsampwidth(2)
                            w.setframerate(RATE)
                            w.writeframes((data * 32767).astype("<i2").tobytes())
                else:
                    data = decode(source)
                    title = Path(source).stem
                peaks, bpm = analyze(data)
                self.bridge.loaded.emit(i, data, peaks, bpm, title)
            except Exception as e:
                self.bridge.failed.emit(str(e))
        threading.Thread(target=worker, daemon=True).start()

    def loaded(self, i, data, peaks, bpm, title):
        self.pending.discard(i)
        with self.engine.lock:
            d = self.engine.decks[i]
            d.data, d.peaks, d.bpm, d.title = data, peaks, bpm, title
            d.pos, d.playing, d.held, d.loop = 0, True, False, False
            d.cues = [None]*4
            d.reset_filter()
        p = self.panels[i]
        p.title.setText(title)
        p.wave.peaks = peaks
        p.platter.peaks = peaks
        p.bpm.setText(f"BPM ≈ {bpm:.1f}" if bpm else "BPM —")
        p.loop.setText("LOOP 4")
        for b in p.cue_buttons:
            b.setText("C" + str(p.cue_buttons.index(b)+1))
        self.status(f"Deck {'AB'[i]} · {title}")

    def play(self, i):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            if d.pos >= len(d.data)-1:
                d.pos = 0
            d.playing = not d.playing

    def stop(self, i):
        with self.engine.lock:
            d = self.engine.decks[i]
            d.playing = False
            d.pos = 0
            d.loop = False
        self.panels[i].loop.setText("LOOP 4")

    def seek(self, i, f):
        with self.engine.lock:
            d = self.engine.decks[i]
            d.pos = f * max(0, len(d.data)-1)
            d.loop = False
        self.panels[i].loop.setText("LOOP 4")

    def scratch(self, i, delta, held):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            d.held = held
            if held and delta:
                d.pos = np.clip(d.pos + delta / (2*math.pi) * RATE * 1.8, 0, len(d.data)-1)
                d.scrub = math.copysign(min(3, max(.3, abs(delta)*5)), delta)
                d.scrub_until = time.monotonic() + .06
            if not held:
                d.scrub = 0

    def knob(self, i, name, value, label):
        label.setText(f"{value:+d}" if name != "VOL" else f"{value}%")
        with self.engine.lock:
            d = self.engine.decks[i]
            if name == "VOL":
                d.volume = value / 100
            elif name == "PITCH":
                d.rate = 1 + value / 100
            else:
                d.eq[["LOW", "MID", "HIGH"].index(name)] = value
        if name == "PITCH":
            self.update_bpm(i)

    def update_bpm(self, i):
        with self.engine.lock:
            d = self.engine.decks[i]
            bpm = d.bpm * d.rate
        self.panels[i].bpm.setText(f"BPM ≈ {bpm:.1f}" if bpm else "BPM —")

    def cue(self, i, k):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            if d.cues[k] is None:
                d.cues[k] = d.pos
            else:
                d.pos = d.cues[k]
                d.playing = True
                d.loop = False
        self.panels[i].cue_buttons[k].setText(f"●{k+1}")
        if not d.loop:
            self.panels[i].loop.setText("LOOP 4")

    def clear_cue(self, i, k):
        with self.engine.lock:
            self.engine.decks[i].cues[k] = None
        self.panels[i].cue_buttons[k].setText(f"C{k+1}")

    def toggle_loop(self, i):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            if d.loop:
                d.loop = False
            else:
                length = RATE * 240 / (d.bpm or 120)
                d.loop_start = d.pos
                d.loop_end = min(len(d.data)-1, d.pos + length)
                d.loop = d.loop_end > d.loop_start
            active = d.loop
        self.panels[i].loop.setText("LOOP ON" if active else "LOOP 4")

    def tap(self, i):
        now = time.monotonic()
        taps = self.taps[i]
        if taps and now-taps[-1] > 2:
            taps.clear()
        taps.append(now)
        del taps[:-8]
        if len(taps) >= 2:
            bpm = 60 / ((taps[-1]-taps[0])/(len(taps)-1))
            if 40 <= bpm <= 240:
                with self.engine.lock:
                    self.engine.decks[i].bpm = bpm
                self.update_bpm(i)

    def sync(self, i):
        with self.engine.lock:
            d, other = self.engine.decks[i], self.engine.decks[1-i]
            if not d.bpm or not other.bpm:
                self.status("Для SYNC нужны BPM обеих дек.")
                return
            pitch = round((other.bpm*other.rate/d.bpm-1)*100)
        if not -16 <= pitch <= 16:
            self.status("Разница BPM превышает диапазон Pitch ±16%.")
            return
        self.panels[i].knobs[1].setValue(pitch)
        self.update_bpm(i)
        self.status("BPM выровнен. Положение долей можно настроить пластинкой.")

    def cross_changed(self, value):
        self.fade = None
        with self.engine.lock:
            self.engine.cross = value / 1000

    def master_changed(self, value):
        with self.engine.lock:
            self.engine.master = value / 100

    def start_fade(self, target):
        with self.engine.lock:
            d = self.engine.decks[target]
            if not len(d.data):
                self.status("Сначала загрузите трек на целевую деку.")
                return
            if d.pos >= len(d.data)-1:
                d.pos = 0
            d.playing = True
        self.fade = (time.monotonic(), self.cross.value(), target*1000,
                     [8, 3, 16][self.preset.currentIndex()])

    def tick(self):
        now = time.monotonic()
        dt = min(.1, now-self.last)
        self.last = now
        if self.fade:
            start, a, b, duration = self.fade
            f = min(1, (now-start)/duration)
            smooth = f*f*(3-2*f)
            self.cross.blockSignals(True)
            self.cross.setValue(round(a+(b-a)*smooth))
            self.cross.blockSignals(False)
            with self.engine.lock:
                self.engine.cross = self.cross.value()/1000
            if f >= 1:
                self.fade = None
        with self.engine.lock:
            states = [(d.pos, len(d.data), d.playing, d.held, d.rate) for d in self.engine.decks]
        for p, (pos, length, playing, held, rate) in zip(self.panels, states):
            progress = max(0, min(1, pos/max(1, length-1)))
            p.wave.progress = p.platter.progress = progress
            if playing and not held:
                p.platter.angle = (p.platter.angle + dt*180*rate) % 360
            p.time.setText(f"{clock_text(pos/RATE)} / {clock_text(length/RATE)}")
            p.play.setText("Ⅱ  PAUSE" if playing else "▶  PLAY")
            p.wave.update()
            p.platter.update()

    def closeEvent(self, e):
        self.timer.stop()
        self.engine.close()
        e.accept()


STYLE = """
QWidget { background: #0b101b; color: #e5edf7; font-family: "Segoe UI"; font-size: 13px; }
QFrame#deck { background: #151e2d; border: 1px solid #29394e; border-radius: 14px; }
QFrame#deck QLabel, QFrame#deck QWidget { background: transparent; }
QPushButton, QComboBox, QLineEdit { background: #202e40; border: 1px solid #35475e;
 border-radius: 7px; padding: 7px 10px; selection-background-color: #168d91; }
QPushButton:hover, QComboBox:hover { background: #304158; border-color: #24e0da; }
QPushButton:pressed { background: #166c72; }
QPushButton#play { background: #137b80; border-color: #24e0da; font-weight: 700; }
QSlider::groove:horizontal { height: 6px; background: #304158; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #24bcb9; border-radius: 3px; }
QSlider::handle:horizontal { width: 18px; margin: -7px 0; background: #a4fffa; border-radius: 8px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #202e40; selection-background-color: #137b80; }
QMessageBox { background: #151e2d; }
"""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("DJ PROSTITUTKI")
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(root / "app.ico")))
    app.setFont(QFont("Segoe UI", 10))
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
