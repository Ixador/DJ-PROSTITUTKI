import math
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QObject, QTimer, pyqtSignal, QSettings
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QSlider, QSplitter, QStackedWidget,
    QProgressBar, QButtonGroup, QFileDialog, QMenu)

from audio_engine import Engine, RATE, MAX_SECONDS, decode, analyze, executable
from dj_widgets import button, clock_text
from studio_ui import DeckView, Mixer, Overview, A_COLOR, B_COLOR
from library_ui import Library, EXTENSIONS
from downloads_ui import Downloads, readable_error
from transitions import ModeButton, TransitionStack
from auto_queue import AutoQueueView
from studio_tools import StudioTools
from tutorial import Tutorial


class Workers(QObject):
    done = pyqtSignal(str, object, object, float, str, str)

    def load(self, token, source, online=False):
        def run():
            try:
                if online:
                    import yt_dlp
                    with tempfile.TemporaryDirectory(prefix="dj_studio_") as folder:
                        opts = {"format": "bestaudio/best", "noplaylist": True,
                            "outtmpl": str(Path(folder)/"track.%(ext)s"), "quiet": True, "noprogress": True,
                            "no_warnings": True, "socket_timeout": 20, "max_filesize": 200_000_000,
                            "match_filter": yt_dlp.utils.match_filter_func(f"!is_live & duration <= {MAX_SECONDS}")}
                        deno = executable("deno")
                        if deno:
                            opts["js_runtimes"] = {"deno": {"path": deno}}
                        with yt_dlp.YoutubeDL(opts) as ydl:
                            result = ydl.extract_info("ytsearch1:" + source, download=True)
                            entries = result.get("entries") if isinstance(result, dict) else None
                            item = next((x for x in (entries or []) if isinstance(x, dict)), None)
                            if item is None:
                                raise ValueError("Трек не найден или недоступен.")
                            downloads = item.get("requested_downloads") or []
                            first = downloads[0] if downloads and isinstance(downloads[0], dict) else {}
                            filename = first.get("filepath") or item.get("filepath") or ydl.prepare_filename(item)
                            if not filename or not Path(filename).is_file():
                                raise ValueError("Аудиофайл не получен. Попробуйте другой запрос.")
                            data = decode(filename)
                            title = item.get("title") or source
                else:
                    data = decode(source)
                    title = Path(source).stem
                peaks, bpm = analyze(data)
                self.done.emit(token, data, peaks, bpm, title, "")
            except Exception as e:
                self.done.emit(token, None, None, 0, "", readable_error(e))
        threading.Thread(target=run, daemon=True).start()


class AutoPage(QWidget):
    start = pyqtSignal()
    stop = pyqtSignal()
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 16, 25, 16)
        layout.addWidget(QLabel("АВТОМАТИЧЕСКОЕ СВЕДЕНИЕ"))
        self.current = QLabel("Выберите порядок треков в очереди")
        self.current.setStyleSheet("font-size:22px;font-weight:600;color:#e5e8eb;")
        layout.addWidget(self.current)
        self.next = QLabel("Перетащите песни из библиотеки в очередь.")
        layout.addWidget(self.next)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        layout.addWidget(QLabel("ОЧЕРЕДЬ · Перетаскивайте строки для смены порядка"))
        self.queue_view = AutoQueueView()
        layout.addWidget(self.queue_view, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Длительность перехода"))
        self.duration = QComboBox()
        for sec in (5, 10, 15, 20, 30):
            self.duration.addItem(f"{sec} сек", sec)
        self.duration.setCurrentIndex(2)
        row.addWidget(self.duration)
        row.addWidget(button("▶ Запустить очередь", self.start.emit))
        row.addWidget(button("■ Стоп", self.stop.emit))
        row.addStretch()
        layout.addLayout(row)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DJ PROSTITUTKI • Студия")
        self.resize(1380, 850)
        self.setMinimumSize(1060, 720)
        self.engine = Engine()
        self.workers = Workers()
        self.workers.done.connect(self.loaded)
        self.manual_tokens = [0, 0]
        self.main_cues = [0.0, 0.0]
        self.fx_saved = [None, None]
        self.sample_names = [[""]*4 for _ in range(2)]
        self.sample_tokens = [[0]*4 for _ in range(2)]
        self.tap_times = [[], []]
        self.session = 0
        self.auto_running = False
        self.auto_paths = []
        self.auto_index = -1
        self.auto_deck = 0
        self.auto_ready = None
        self.auto_loading = False
        self.auto_fading = False
        self.last = time.monotonic()
        self.mode = 0
        self.quantize = True
        self.tools = None
        self.tutorial = None
        self.settings = QSettings("DJ PROSTITUTKI", "Studio")
        self.motion_enabled = self.settings.value("effects/animation", True, type=bool)
        self.sound_enabled = self.settings.value("effects/sound", True, type=bool)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(8, 6, 8, 5)
        layout.setSpacing(6)
        bar = QHBoxLayout()
        brand = QLabel("DJ PROSTITUTKI")
        brand.setStyleSheet("background:#dd3944;color:white;font-size:16px;font-weight:900;padding:5px 9px;")
        bar.addWidget(brand)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = []
        for i, text in enumerate(("Пульт диджея", "Автомикс", "Загрузка")):
            b = ModeButton(text, i)
            b.clicked.connect(lambda checked=False, k=i: self.switch(k))
            b.setCheckable(True)
            self.mode_group.addButton(b)
            self.mode_buttons.append(b)
            bar.addWidget(b)
            if i == 0:
                b.setChecked(True)
        effects = QPushButton("Эффекты ▾")
        menu = QMenu(effects)
        motion = menu.addAction("Анимация переходов")
        motion.setCheckable(True)
        motion.setChecked(self.motion_enabled)
        motion.toggled.connect(self.set_motion)
        sound = menu.addAction("Звук переключения")
        sound.setCheckable(True)
        sound.setChecked(self.sound_enabled)
        sound.toggled.connect(self.set_sound)
        effects.setMenu(menu)
        bar.addWidget(effects)
        tools_button = QPushButton("Инструменты ▾")
        tools_menu = QMenu(tools_button)
        for index, label in enumerate(("Эффекты", "Стемы", "Запись и уровни", "Аудиоустройство", "Сетка и BPM")):
            action = tools_menu.addAction(label)
            action.triggered.connect(lambda checked=False, k=index: self.open_tools(k))
        tools_button.setMenu(tools_menu)
        bar.addWidget(tools_button)
        bar.addWidget(button("Обучение", self.open_tutorial))
        bar.addStretch()
        self.online_query = QLineEdit()
        self.online_query.setPlaceholderText("Поиск на YouTube")
        self.online_query.setMaximumWidth(250)
        self.online_query.returnPressed.connect(self.online)
        bar.addWidget(self.online_query)
        self.online_deck = QComboBox()
        self.online_deck.addItems(["Дека А", "Дека Б"])
        bar.addWidget(self.online_deck)
        bar.addWidget(button("Найти и загрузить", self.online))
        bar.addWidget(QLabel("Общая громкость"))
        master = QSlider(Qt.Orientation.Horizontal)
        master.setRange(0, 100)
        master.setValue(75)
        master.setFixedWidth(100)
        master.valueChanged.connect(self.master)
        bar.addWidget(master)
        layout.addLayout(bar)

        split = QSplitter(Qt.Orientation.Vertical)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(5)
        self.stack = TransitionStack()
        dj = QWidget()
        dl = QVBoxLayout(dj)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(5)
        self.overview = Overview()
        self.overview.seek.connect(self.seek)
        dl.addWidget(self.overview)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.decks = [DeckView(self, i, c) for i, c in enumerate((A_COLOR, B_COLOR))]
        self.mixer = Mixer(self)
        row.addWidget(self.decks[0], 1)
        row.addWidget(self.mixer)
        row.addWidget(self.decks[1], 1)
        dl.addLayout(row, 1)
        for d in self.decks:
            d.dropped.connect(self.load_manual)
        self.stack.addWidget(dj)
        self.auto_page = AutoPage()
        self.auto_page.start.connect(self.start_auto)
        self.auto_page.stop.connect(self.stop_auto)
        self.stack.addWidget(self.auto_page)
        self.downloads = Downloads()
        self.downloads.load.connect(self.load_manual)
        self.stack.addWidget(self.downloads)
        self.stack.setMinimumHeight(345)
        tl.addWidget(self.stack, 1)
        split.addWidget(top)
        self.library = Library()
        self.library.load.connect(self.load_manual)
        self.auto_page.queue_view.bind(self.library.queue)
        split.addWidget(self.library)
        split.setSizes([435, 330])
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.info = QLabel("Готово · Выберите папку с музыкой")
        layout.addWidget(self.info)
        self.setStyleSheet(STYLE)
        self.engine.start()
        if self.engine.error:
            self.status("Ошибка аудиоустройства: " + self.engine.error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)
        self.shortcuts = []
        for key, action in (("F5", lambda: self.play(0)), ("F9", lambda: self.play(1)),
                            ("F6", lambda: self.main_cue(0)), ("F10", lambda: self.main_cue(1)),
                            ("F7", lambda: self.sync(0)), ("F11", lambda: self.sync(1)),
                            ("Ctrl+1", lambda: self.switch(0)), ("Ctrl+2", lambda: self.switch(1)),
                            ("Ctrl+3", lambda: self.switch(2))):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)

    def open_tools(self, index=0):
        if self.tools is None:
            self.tools = StudioTools(self)
        self.tools.open_tab(index)

    def open_tutorial(self):
        if self.tutorial is None:
            self.tutorial = Tutorial(self)
        self.tutorial.show()
        self.tutorial.raise_()
        self.tutorial.activateWindow()

    def snap(self, d, pos):
        if not self.quantize or not d.bpm:
            return pos
        beat = RATE*60/d.bpm
        return max(0, min(len(d.data)-1, d.grid_origin + round((pos-d.grid_origin)/beat)*beat))

    def status(self, text):
        self.info.setText(text)

    def set_motion(self, enabled):
        self.motion_enabled = enabled
        self.settings.setValue("effects/animation", enabled)
        if not enabled:
            self.stack.finish_transition()
            for b in self.mode_buttons:
                b.clear_pulse()

    def set_sound(self, enabled):
        self.sound_enabled = enabled
        self.settings.setValue("effects/sound", enabled)
        if not enabled:
            self.engine.stop_ui_chime()

    def switch(self, mode):
        if mode == self.mode:
            return
        if self.auto_running:
            self.stop_auto()
        self.mode = mode
        self.mode_buttons[mode].setChecked(True)
        self.stack.transition_to(mode, self.motion_enabled)
        if self.motion_enabled:
            self.mode_buttons[mode].pulse()
        if self.sound_enabled:
            self.engine.play_ui_chime(mode)

    def load_manual(self, path, i):
        if self.auto_running:
            self.stop_auto()
        if self.mode != 0:
            self.mode_group.buttons()[0].setChecked(True)
            self.switch(0)
        if Path(path).suffix.lower() not in EXTENSIONS:
            self.status("Неподдерживаемый формат.")
            return
        self.manual_tokens[i] += 1
        self.status(f"Дека {'АБ'[i]} · загрузка…")
        self.workers.load(f"manual:{i}:{self.manual_tokens[i]}", path)

    def online(self):
        query = self.online_query.text().strip()
        if not query:
            return
        if self.auto_running:
            self.stop_auto()
        if self.mode:
            self.mode_group.buttons()[0].setChecked(True)
            self.switch(0)
        i = self.online_deck.currentIndex()
        self.manual_tokens[i] += 1
        self.status("Поиск и загрузка…")
        self.workers.load(f"manual:{i}:{self.manual_tokens[i]}", query, True)

    def loaded(self, token, data, peaks, bpm, title, error):
        parts = token.split(":")
        if parts[0] == "sample":
            i, k, serial = map(int, parts[1:])
            if serial != self.sample_tokens[i][k]:
                return
            if error or len(data) > RATE*30:
                self.status("Ошибка сэмпла · " + (error or "Максимальная длительность 30 секунд."))
                return
            with self.engine.lock:
                self.engine.decks[i].samples[k] = data
                self.engine.decks[i].sample_pos[k] = None
            self.sample_names[i][k] = title[:18]
            self.status("Сэмпл загружен · " + title)
            return
        if parts[0] == "manual":
            i, serial = map(int, parts[1:])
            if serial != self.manual_tokens[i]:
                return
            if error:
                self.status("Ошибка загрузки · " + error)
                return
            with self.engine.lock:
                self.engine.install(i, data, peaks, bpm, title, True)
                self.engine.decks[i].rate = 1 + self.decks[i].pitch.value()/100
            self.main_cues[i] = 0
            self.overview.peaks[i] = peaks
            self.status(f"Дека {'АБ'[i]} · {title}")
            return
        _, session, index, deck = parts
        session, index, deck = int(session), int(index), int(deck)
        if session != self.session or not self.auto_running:
            return
        self.auto_loading = False
        if error:
            self.status("Пропущен трек · " + error)
            self.request_auto(index+1, deck)
            return
        with self.engine.lock:
            self.engine.install(deck, data, peaks, bpm, title, self.auto_index < 0)
            self.engine.decks[deck].rate = 1
        self.overview.peaks[deck] = peaks
        if self.auto_index < 0:
            self.auto_index, self.auto_deck = index, deck
            self.auto_page.current.setText(title)
            self.request_auto(index+1, 1-deck)
        else:
            self.auto_ready = index
            self.auto_page.next.setText("Далее · " + title)

    def request_auto(self, index, deck):
        if index >= len(self.auto_paths):
            self.auto_loading = False
            self.auto_ready = None
            if self.auto_index < 0:
                self.stop_auto()
                self.status("Нет доступных треков.")
            else:
                self.auto_page.next.setText("Последний трек")
            return
        self.auto_loading = True
        self.workers.load(f"auto:{self.session}:{index}:{deck}", self.auto_paths[index])

    def start_auto(self):
        paths = self.library.queue.paths()
        if not paths:
            self.status("Добавьте треки в очередь.")
            return
        if self.engine.error:
            self.status("Нет аудиоустройства · " + self.engine.error)
            return
        self.manual_tokens = [v+1 for v in self.manual_tokens]
        self.session += 1
        self.auto_running = True
        self.auto_paths = paths
        self.auto_index = -1
        self.auto_deck = 0
        self.auto_ready = None
        self.auto_fading = False
        self.auto_loading = False
        self.auto_page.current.setText("Подготовка первого трека…")
        self.auto_page.next.setText("")
        with self.engine.lock:
            self.engine.fade = None
            self.engine.fade_done = False
            self.engine.cross = 0
            for d in self.engine.decks:
                d.playing = False
                d.held = False
                d.rate = 1
                d.volume = .8
                d.trim_db = 0
                d.eq = [0.0, 0.0, 0.0]
        for i in range(2):
            self.decks[i].pitch.setValue(0)
            self.mixer.volumes[i].setValue(80)
            self.mixer.trim_knobs[i].setValue(0)
            for knob in self.mixer.eq_knobs[i]:
                knob.setValue(0)
            self.fx_saved[i] = None
        self.request_auto(0, 0)
        self.status("Автомикс запущен.")

    def stop_auto(self):
        self.session += 1
        self.auto_running = False
        self.auto_fading = False
        self.auto_loading = False
        self.auto_ready = None
        with self.engine.lock:
            self.engine.fade = None
            self.engine.fade_done = False
            for d in self.engine.decks:
                d.playing = False
        self.auto_page.next.setText("Автомикс остановлен.")
        self.status("Автомикс остановлен.")

    def auto_tick(self):
        if not self.auto_running or self.auto_index < 0:
            return
        with self.engine.lock:
            done = self.engine.fade_done
            if done:
                self.engine.fade_done = False
        if self.auto_fading and done:
            self.auto_index = self.auto_ready
            self.auto_deck = 1-self.auto_deck
            self.auto_ready = None
            self.auto_fading = False
            self.request_auto(self.auto_index+1, 1-self.auto_deck)
        with self.engine.lock:
            d = self.engine.decks[self.auto_deck]
            remaining = max(0, (len(d.data)-d.pos)/RATE/d.rate)
            duration = len(d.data)/RATE
            playing = d.playing
            title = d.title
            other_duration = len(self.engine.decks[1-self.auto_deck].data)/RATE
        self.auto_page.current.setText(title)
        self.auto_page.progress.setValue(int(1000*(1-remaining/max(duration, .001))))
        if self.auto_fading:
            return
        if self.auto_ready is not None:
            fade = max(.01, min(self.auto_page.duration.currentData(), duration*.45, other_duration*.45))
            if remaining <= fade or not playing:
                self.engine.transition(1-self.auto_deck, max(.01, min(fade, remaining)))
                self.auto_fading = True
        elif not playing and not self.auto_loading:
            self.auto_running = False
            self.auto_page.next.setText("Очередь завершена.")
            self.status("Очередь завершена.")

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
            d.playing, d.loop, d.pos = False, False, 0

    def main_cue(self, i):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            if not d.playing:
                self.main_cues[i] = d.pos
            d.pos = self.main_cues[i]
            d.playing = False
            d.loop = False

    def seek(self, i, fraction):
        with self.engine.lock:
            d = self.engine.decks[i]
            d.pos = fraction * max(0, len(d.data)-1)
            d.loop = False

    def scratch(self, i, delta, held):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            d.held = held
            if held:
                d.effect = None
            if held and delta:
                d.pos = max(0, min(len(d.data)-1, d.pos + delta/(2*math.pi)*RATE*1.8))
                d.scrub = math.copysign(min(3, max(.3, abs(delta)*5)), delta)
                d.scrub_until = time.monotonic() + .06
            elif not held:
                d.scrub = 0

    def pitch(self, i, value):
        with self.engine.lock:
            self.engine.decks[i].rate = 1 + value/100

    def volume(self, i, value):
        with self.engine.lock:
            self.engine.decks[i].volume = value/100

    def trim(self, i, value, knob):
        with self.engine.lock:
            self.engine.decks[i].trim_db = value
        knob.setToolTip(f"Усиление деки · {value:+d} дБ")

    def eq(self, i, band, value):
        with self.engine.lock:
            self.engine.decks[i].eq[band] = value

    def master(self, value):
        with self.engine.lock:
            self.engine.master = value/100

    def cross(self, value):
        with self.engine.lock:
            self.engine.fade = None
            self.engine.fade_done = False
            self.engine.cross = value/1000

    def manual_fade(self, target):
        with self.engine.lock:
            if not len(self.engine.decks[target].data):
                self.status("Загрузите трек на целевую деку.")
                return
            d = self.engine.decks[target]
            if d.pos >= len(d.data)-1:
                d.pos = 0
            d.playing = True
        self.engine.transition(target, 8)

    def sync(self, i):
        with self.engine.lock:
            d, other = self.engine.decks[i], self.engine.decks[1-i]
            if not d.bpm or not other.bpm:
                self.status("Для синхронизации нужен темп обеих дек.")
                return
            pitch = round((other.bpm*other.rate/d.bpm-1)*100)
        if not -16 <= pitch <= 16:
            self.status("Разница темпа превышает ±16%.")
            return
        self.decks[i].pitch.setValue(pitch)
        with self.engine.lock:
            if self.quantize and len(d.data) and other.bpm:
                beat = RATE*60/d.bpm
                phase = (other.pos-other.grid_origin)/(RATE*60/other.bpm) % 1
                current = (d.pos-d.grid_origin)/beat
                d.pos = max(0, min(len(d.data)-1, d.grid_origin+(math.floor(current)+phase)*beat))
        self.status("Темп и доли выровнены.")

    def load_sample(self, i, k):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите сэмпл", "",
            "Аудио (*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus);;Все файлы (*)")
        if not path:
            return
        self.sample_tokens[i][k] += 1
        self.workers.load(f"sample:{i}:{k}:{self.sample_tokens[i][k]}", path)

    def pad_press(self, i, mode, k):
        with self.engine.lock:
            d = self.engine.decks[i]
            if mode == 3:
                if d.samples[k] is None:
                    self.status("ПКМ по сэмплу открывает выбор файла.")
                else:
                    d.sample_pos[k] = 0
                return
            if not len(d.data):
                return
            if mode == 0:
                beat = RATE*60/(d.bpm or 120)
                if k == 0:
                    now = time.monotonic()
                    taps = self.tap_times[i]
                    if taps and now-taps[-1] > 2:
                        taps.clear()
                    taps.append(now)
                    del taps[:-8]
                    if len(taps) >= 2:
                        bpm = 60*(len(taps)-1)/(taps[-1]-taps[0])
                        if 40 <= bpm <= 240:
                            d.bpm = bpm
                    self.status("Нажимайте «Тап темпа» в такт.")
                elif k == 1:
                    d.grid_origin = d.pos
                else:
                    d.grid_origin += (-.25 if k == 2 else .25)*beat
            elif mode == 2:
                d.effect = {"kind": ("baby", "flare", "jet", "spin")[k],
                            "origin": d.pos, "elapsed": 0}
                d.loop = False
            elif mode in (7, 8):
                beat = RATE*60/(d.bpm or 120)
                base = d.grid_origin + math.floor((d.pos-d.grid_origin)/beat)*beat
                if mode == 7:
                    start, length = max(0, base), (.25, .5, 1, 2)[k]*beat
                else:
                    start, length = max(0, base + (k-1)*beat), beat
                length = min(length, len(d.data)-start-1)
                if length > 0:
                    d.roll = {"start": start, "length": length, "origin": d.pos, "elapsed": 0}
                    d.effect = None
            else:
                self.pad(i, {1: 1, 4: 0, 5: 2, 6: 3}[mode], k)

    def pad_release(self, i, mode, k):
        if mode == 2 and k != 3:
            with self.engine.lock:
                self.engine.decks[i].effect = None
        if mode in (7, 8):
            with self.engine.lock:
                self.engine.decks[i].roll = None

    def pad(self, i, mode, k):
        with self.engine.lock:
            d = self.engine.decks[i]
            if not len(d.data):
                return
            beat = RATE*60/(d.bpm or 120)
            if mode == 0:
                if d.cues[k] is None:
                    d.cues[k] = self.snap(d, d.pos)
                else:
                    d.pos, d.playing, d.loop = d.cues[k], True, False
            elif mode == 1:
                d.pos = max(0, min(len(d.data)-1, d.pos + (-8, -4, 4, 8)[k]*beat))
                d.loop = False
            elif mode == 2:
                if d.loop:
                    d.loop = False
                else:
                    d.loop_start = self.snap(d, d.pos)
                    d.loop_end = min(len(d.data)-1, d.loop_start + (1, 2, 4, 8)[k]*beat)
                    d.pos = d.loop_start
                    d.loop = d.loop_end > d.loop_start
            else:
                if self.fx_saved[i] is None:
                    self.fx_saved[i] = list(d.eq)
                values = list(self.fx_saved[i]) if k == 3 else (
                    [-24, d.eq[1], d.eq[2]] if k == 0 else
                    [d.eq[0], d.eq[1], -24] if k == 1 else [12, d.eq[1], d.eq[2]])
                d.eq = values
                if k == 3:
                    self.fx_saved[i] = None
                for knob, value in zip(self.mixer.eq_knobs[i], reversed(values)):
                    knob.setValue(round(value))

    def tick(self):
        now = time.monotonic()
        dt = min(.1, now-self.last)
        self.last = now
        if self.auto_running:
            self.auto_tick()
        with self.engine.lock:
            for i, d in enumerate(self.engine.decks):
                self.overview.progress[i] = max(0, min(1, d.pos/max(1, len(d.data)-1)))
                self.overview.grids[i] = (len(d.data), d.bpm, d.grid_origin)
                if self.mode == 0:
                    self.decks[i].update_state(d, dt)
            cross = round(self.engine.cross*1000)
        if self.mixer.cross.value() != cross:
            self.mixer.cross.blockSignals(True)
            self.mixer.cross.setValue(cross)
            self.mixer.cross.blockSignals(False)
        if self.mode == 0:
            self.overview.update()

    def closeEvent(self, e):
        self.timer.stop()
        self.session += 1
        self.library.save()
        self.engine.close()
        e.accept()


STYLE = """
QWidget { background:#303236; color:#d5d8da; font-family:"Segoe UI"; font-size:12px; }
QFrame#deck { background:#292b2e; border:1px solid #44474b; }
QFrame#mixer { background:#25272a; border:1px solid #44474b; }
QFrame#deck QWidget, QFrame#mixer QWidget { background:transparent; }
QPushButton, QComboBox, QLineEdit { background:#232528; border:1px solid #494c50;
 border-radius:4px; padding:5px 8px; selection-background-color:#267c89; }
QPushButton:hover, QComboBox:hover { background:#373b40; border-color:#70777d; }
QPushButton:checked { background:#246777; border-color:#32bed0; color:white; }
QPushButton:pressed { background:#215b65; }
QTreeView, QTableView, QListWidget { background:#17191b; alternate-background-color:#202225;
 border:1px solid #414449; selection-background-color:#305361; }
QHeaderView::section { background:#292c30; color:#aeb5ba; padding:5px; border:1px solid #3b3e42; }
QSlider::groove:horizontal { height:5px; background:#151719; border:1px solid #494d51; }
QSlider::sub-page:horizontal { background:#278d9a; }
QSlider::handle:horizontal { width:13px; margin:-6px 0; background:#62686d; border:1px solid #888e93; border-radius:2px; }
QSlider::groove:vertical { width:5px; background:#16181a; border:1px solid #494d51; }
QSlider::handle:vertical { height:13px; margin:0 -6px; background:#686e73; border:1px solid #888e93; border-radius:2px; }
QSplitter::handle { background:#45484c; }
QProgressBar { background:#17191b; border:1px solid #494c50; border-radius:3px; min-height:9px; }
QProgressBar::chunk { background:#27c6d9; }
QListWidget#autoQueue { background:#191f23; border:1px dashed #52717c; border-radius:7px;
 padding:4px; selection-background-color:#246777; }
QListWidget#autoQueue::item { min-height:23px; padding-left:6px; }
QFrame#deck QPushButton#performancePad {
 background:#303941; border:1px solid #53616b; border-radius:6px;
 color:#e4edf0; font-weight:600; padding:4px;
}
QFrame#deck QPushButton#performancePad:hover { background:#394b56; border-color:#27c6d9; }
QFrame#deck QPushButton#performancePad:pressed {
 background:#27c6d9; color:#102027; border-color:#a6f6ff;
}
"""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("DJ PROSTITUTKI")
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(root/"app.ico")))
    app.setFont(QFont("Segoe UI", 10))
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
