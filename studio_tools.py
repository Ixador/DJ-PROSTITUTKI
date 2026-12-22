import threading
from pathlib import Path
import sounddevice as sd
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QTimer
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QPushButton, QComboBox, QSlider, QTabWidget, QWidget, QFileDialog, QCheckBox,
    QDoubleSpinBox, QProgressBar)
from audio_fx import FX_NAMES, separate_stems
from audio_engine import RATE


class StemWorker(QObject):
    done = pyqtSignal(int, object, object, str)

    def start(self, index, source):
        def run():
            try:
                self.done.emit(index, source, separate_stems(source), "")
            except Exception as e:
                self.done.emit(index, source, None, str(e))
        threading.Thread(target=run, daemon=True).start()


def slider(value, callback):
    s = QSlider(Qt.Orientation.Horizontal)
    s.setRange(0, 100)
    s.setValue(value)
    s.valueChanged.connect(callback)
    return s


class StudioTools(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.engine = window.engine
        self.setWindowTitle("Инструменты студии")
        self.resize(540, 440)
        self.worker = StemWorker(self)
        self.worker.done.connect(self.stems_done)
        self.pending = set()
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.message = QLabel("Выберите инструмент.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.fx_controls, self.stem_controls, self.bpm_controls = [], [], []
        self.build_fx()
        self.build_stems()
        self.build_record()
        self.build_audio()
        self.build_grid()
        self.meter_timer = QTimer(self)
        self.meter_timer.timeout.connect(self.meters)
        self.meter_timer.start(100)

    def tab(self, name):
        page = QWidget()
        form = QVBoxLayout(page)
        self.tabs.addTab(page, name)
        return form

    def build_fx(self):
        layout = self.tab("Эффекты")
        for i in range(2):
            layout.addWidget(QLabel(f"ДЕКА {'АБ'[i]}"))
            form = QFormLayout()
            combo = QComboBox()
            combo.addItems(FX_NAMES)
            combo.currentIndexChanged.connect(lambda v, k=i: self.set_fx(k, "kind", v))
            wet = slider(35, lambda v, k=i: self.set_fx(k, "wet", v/100))
            param = slider(50, lambda v, k=i: self.set_fx(k, "param", v/100))
            form.addRow("Эффект", combo)
            form.addRow("Доля эффекта", wet)
            form.addRow("Параметр", param)
            layout.addLayout(form)
            self.fx_controls.append((combo, wet, param))
        layout.addStretch()

    def set_fx(self, i, name, value):
        with self.engine.lock:
            setattr(self.engine.decks[i].fx, name, value)

    def build_stems(self):
        layout = self.tab("Стемы")
        note = QLabel("Локальное разделение по спектру выделяет ударные, центр и боковые каналы. Качество зависит от записи.")
        note.setWordWrap(True)
        layout.addWidget(note)
        for i in range(2):
            row = QHBoxLayout()
            row.addWidget(QLabel(f"Дека {'АБ'[i]}"))
            b = QPushButton("Подготовить")
            b.clicked.connect(lambda checked=False, k=i: self.prepare(k))
            row.addWidget(b)
            layout.addLayout(row)
            controls = []
            form = QFormLayout()
            for n, label in enumerate(("Ударные", "Центр", "Боковые")):
                s = QSlider(Qt.Orientation.Horizontal)
                s.setRange(0, 150)
                s.setValue(100)
                s.valueChanged.connect(lambda v, k=i, j=n: self.stem_gain(k, j, v))
                form.addRow(label, s)
                controls.append(s)
            self.stem_controls.append(controls)
            layout.addLayout(form)
        layout.addStretch()

    def stem_gain(self, i, j, value):
        with self.engine.lock:
            self.engine.decks[i].stem_gains[j] = value/100

    def prepare(self, i):
        with self.engine.lock:
            source = self.engine.decks[i].data
        if not len(source) or i in self.pending:
            self.message.setText("Загрузите трек или дождитесь завершения обработки.")
            return
        self.pending.add(i)
        self.message.setText(f"Разделение деки {'АБ'[i]}…")
        self.worker.start(i, source)

    def stems_done(self, i, source, stems, error):
        self.pending.discard(i)
        with self.engine.lock:
            if self.engine.decks[i].data is not source:
                self.message.setText("Трек изменился. Повторите подготовку.")
                return
            if not error:
                self.engine.decks[i].stems = stems
                self.engine.decks[i].stem_gains = [1.0]*3
        if not error:
            for s in self.stem_controls[i]:
                s.blockSignals(True)
                s.setValue(100)
                s.blockSignals(False)
        self.message.setText("Ошибка · " + error if error else "Стемы готовы.")

    def build_record(self):
        layout = self.tab("Запись")
        layout.addWidget(QLabel("Запись итогового микса в стерео WAV"))
        self.record_button = QPushButton("● Начать запись")
        self.record_button.clicked.connect(self.record)
        layout.addWidget(self.record_button)
        self.levels = []
        for label in ("Дека А", "Дека Б", "Мастер"):
            layout.addWidget(QLabel(label))
            meter = QProgressBar()
            meter.setRange(0, 100)
            meter.setTextVisible(False)
            layout.addWidget(meter)
            self.levels.append(meter)
        layout.addStretch()

    def record(self):
        recorder = self.engine.recorder
        if recorder.active:
            recorder.stop()
            self.record_button.setText("● Начать запись")
            self.message.setText(recorder.error or f"Запись завершена. Пропущено блоков · {recorder.dropped}")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить микс", "Микс.wav", "WAV (*.wav)")
        if not path:
            return
        try:
            recorder.start(path)
            self.record_button.setText("■ Остановить запись")
            self.message.setText("Идёт запись.")
        except Exception as e:
            self.message.setText(str(e))

    def meters(self):
        for meter, value in zip(self.levels, self.engine.peak):
            meter.setValue(round(min(1, value)*100))

    def build_audio(self):
        layout = self.tab("Аудио")
        layout.addWidget(QLabel("Устройство вывода"))
        self.devices = QComboBox()
        self.devices.addItem("По умолчанию", None)
        try:
            for index, device in enumerate(sd.query_devices()):
                if device["max_output_channels"] >= 2:
                    self.devices.addItem(device["name"], index)
                    if self.engine.device == index:
                        self.devices.setCurrentIndex(self.devices.count()-1)
        except Exception as e:
            self.message.setText(str(e))
        layout.addWidget(self.devices)
        apply = QPushButton("Применить устройство")
        apply.clicked.connect(self.apply_device)
        layout.addWidget(apply)
        limiter = QCheckBox("Защита от перегрузки")
        limiter.setChecked(self.engine.limiter)
        limiter.toggled.connect(lambda v: setattr(self.engine, "limiter", v))
        layout.addWidget(limiter)
        layout.addStretch()

    def apply_device(self):
        ok = self.engine.set_device(self.devices.currentData())
        self.message.setText("Устройство подключено." if ok else self.engine.error)

    def build_grid(self):
        layout = self.tab("Сетка")
        self.quantize = QCheckBox("Привязывать метки и петли к долям")
        self.quantize.setChecked(self.window.quantize)
        self.quantize.toggled.connect(lambda v: setattr(self.window, "quantize", v))
        layout.addWidget(self.quantize)
        for i in range(2):
            row = QHBoxLayout()
            row.addWidget(QLabel(f"Дека {'АБ'[i]} · BPM"))
            bpm = QDoubleSpinBox()
            bpm.setRange(40, 240)
            bpm.setDecimals(2)
            bpm.setValue(120)
            row.addWidget(bpm)
            read = QPushButton("Прочитать")
            read.clicked.connect(lambda checked=False, k=i, b=bpm: b.setValue(self.engine.decks[k].bpm or 120))
            row.addWidget(read)
            apply = QPushButton("Применить")
            apply.clicked.connect(lambda checked=False, k=i, b=bpm: self.set_bpm(k, b.value()))
            row.addWidget(apply)
            layout.addLayout(row)
        layout.addWidget(QLabel("Для установки начала сетки используйте пэд «Сетка здесь»."))
        layout.addStretch()

    def set_bpm(self, i, bpm):
        with self.engine.lock:
            self.engine.decks[i].bpm = bpm
        self.message.setText(f"Темп деки {'АБ'[i]} обновлён.")

    def open_tab(self, index):
        self.tabs.setCurrentIndex(index)
        self.show()
        self.raise_()
        self.activateWindow()
