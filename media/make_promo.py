import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import argparse
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
import imageio_ffmpeg
from PyQt6.QtCore import Qt, QRectF, QPointF, QSettings
from PyQt6.QtGui import (QColor, QFont, QFontDatabase, QImage,
                         QPainter, QPainterPath, QLinearGradient, QPen)
from PyQt6.QtWidgets import QApplication, QListWidgetItem

W, H, FPS, SECONDS = 900, 1600, 30, 24
CYAN, PINK, WHITE, MUTED = "#27c6d9", "#f36a72", "#f0f5fa", "#a9bacb"
RATE = 44100


def load_fonts(app):
    fonts = Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"
    for name in ("segoeui.ttf", "segoeuib.ttf", "segoeuisl.ttf", "seguisym.ttf"):
        path = fonts/name
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont("Segoe UI", 10))


def music(path):
    n = RATE*SECONDS
    mix = np.zeros((n, 2), dtype=np.float64)
    rng = np.random.default_rng(42)
    beat = .5
    def add(start, sound, pan=0):
        i = int(start*RATE)
        if i >= n:
            return
        sound = sound[:n-i]
        mix[i:i+len(sound), 0] += sound*math.sqrt((1-pan)/2)
        mix[i:i+len(sound), 1] += sound*math.sqrt((1+pan)/2)
    for k in range(SECONDS*2):
        t = np.arange(int(.38*RATE))/RATE
        kick = np.sin(2*np.pi*(48*t+43*(1-np.exp(-t*35))/35))*np.exp(-t*12)*.55
        add(k*beat, kick)
        if k % 4 in (1, 3):
            t = np.arange(int(.18*RATE))/RATE
            snare = (rng.normal(0, 1, len(t))*.13+np.sin(2*np.pi*185*t)*.08)*np.exp(-t*24)
            add(k*beat, snare, .12)
        for half in (0, .5):
            t = np.arange(int(.07*RATE))/RATE
            noise = rng.normal(0, .035, len(t))
            hat = np.diff(noise, prepend=0)*np.exp(-t*65)
            add((k+half)*beat, hat, -.35 if half else .3)
    roots = (45, 41, 48, 43)
    notes = ((0, 3, 7, 10), (0, 4, 7, 12), (0, 4, 7, 11), (0, 3, 7, 10))
    for k in range(SECONDS*4):
        start = k*.25
        root = roots[(k//8) % 4]
        t = np.arange(int(.22*RATE))/RATE
        f = 440*2**((root-69)/12)
        env = np.minimum(1, t/.008)*np.exp(-t*9)*np.minimum(1, (.22-t)/.025)
        bass = (np.sin(2*np.pi*f*t)+.25*np.sin(4*np.pi*f*t))*.19*env
        add(start, bass)
        midi = root+24+notes[(k//8) % 4][(k*3) % 4]
        f = 440*2**((midi-69)/12)
        env = np.minimum(1, t/.012)*np.exp(-t*13)*np.minimum(1, (.22-t)/.035)
        tone = (np.sin(2*np.pi*f*t)+.22*np.sin(4*np.pi*f*t))*.11*env
        add(start, tone, .55*math.sin(k*1.7))
        add(start+.375, tone*.24, -.55*math.sin(k*1.7))
    fade = np.ones(n)
    fade[:int(.08*RATE)] = np.linspace(0, 1, int(.08*RATE))
    fade[-int(.65*RATE):] = np.linspace(1, 0, int(.65*RATE))
    mix *= fade[:, None]
    mix *= .88/max(.001, np.max(np.abs(mix)))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((mix*32767).astype("<i2").tobytes())
    return mix.astype(np.float32)


def capture(project, folder, audio):
    sys.path.insert(0, str(project))
    import main as studio
    import library_ui
    from audio_engine import Engine, analyze
    app = QApplication.instance() or QApplication([])
    settings = lambda *args: QSettings(str(folder/"demo.ini"), QSettings.Format.IniFormat)
    studio.QSettings = settings
    library_ui.QSettings = settings
    Engine.start = lambda self: None
    win = studio.Window()
    win.resize(1400, 900)
    win.show()
    app.processEvents()
    win.timer.stop()
    for i, title in enumerate(("Neon Pulse", "Midnight Drive")):
        data = np.ascontiguousarray(audio[int(i*2*RATE):int((i*2+16)*RATE)])
        peaks, bpm = analyze(data)
        win.engine.install(i, data, peaks, bpm or 120, title, True)
        win.engine.decks[i].pos = RATE*(3+i)
        win.overview.peaks[i] = peaks
        win.overview.grids[i] = (len(data), bpm or 120, 0)
        win.overview.progress[i] = .25+i*.12
        win.decks[i].update_state(win.engine.decks[i], .3)
    win.library.root_label.setText("Music / DJ")
    win.library.model.replace([(f"Music/{t}.wav", t, "Studio Demo", 180)
                               for t in ("Neon Pulse", "Midnight Drive", "Afterglow", "City Lights")])
    win.library.count.setText("Треков: 4")
    for title in ("Neon Pulse", "Midnight Drive", "Afterglow"):
        win.library.queue.add_path("Music/"+title+".wav")
    app.processEvents()
    shots = {}
    def grab(name, widget):
        app.processEvents()
        shots[name] = widget.grab().toImage()
        shots[name].save(str(folder/(name+".png")))
    grab("deck_a", win.decks[0])
    grab("deck_b", win.decks[1])
    grab("mixer", win.mixer)
    grab("wave", win.overview)
    win.stack.setCurrentIndex(1)
    app.processEvents()
    win.auto_page.current.setText("Neon Pulse")
    win.auto_page.next.setText("Далее · Midnight Drive")
    win.auto_page.progress.setValue(630)
    grab("automix", win.auto_page)
    win.stack.setCurrentIndex(2)
    win.downloads.folder.setText("Music / DJ")
    win.downloads.url.setText("Neon Pulse")
    for title in ("Neon Pulse · Studio Demo", "Midnight Drive · Studio Demo"):
        win.downloads.results.addItem(QListWidgetItem(title))
    win.downloads.message.setText("Выберите запись для загрузки.")
    grab("downloads", win.downloads)
    win.close()
    app.processEvents()
    return shots


def label(p, text, x, y, w, h, size, color=WHITE, bold=False, align=Qt.AlignmentFlag.AlignLeft):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(QRectF(x, y, w, h), int(align | Qt.AlignmentFlag.AlignVCenter), text)


def rounded(p, x, y, w, h, color, radius=22):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)


def disc(p, x, y, r, angle, accent):
    p.save()
    p.translate(x, y)
    p.rotate(angle)
    grad = QLinearGradient(-r, -r, r, r)
    grad.setColorAt(0, QColor("#34404b"))
    grad.setColorAt(.5, QColor("#151a21"))
    grad.setColorAt(1, QColor("#29313b"))
    p.setBrush(grad)
    p.setPen(QPen(QColor(accent), 4))
    p.drawEllipse(QPointF(0, 0), r, r)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#3a424c"), 2))
    for j in range(24):
        rr = r*(.39+j*.024)
        p.drawEllipse(QPointF(0, 0), rr, rr)
    p.setBrush(QColor("#202b35"))
    p.setPen(QPen(QColor(accent), 3))
    p.drawEllipse(QPointF(0, 0), r*.34, r*.34)
    p.setBrush(QColor(accent))
    p.drawEllipse(QPointF(0, 0), 8, 8)
    p.setPen(QPen(QColor(accent), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(0, -r*.20), QPointF(0, -r*.29))
    p.restore()


def card(p, image, x, y, w, maxh):
    if image.isNull():
        return
    h = min(maxh, w*image.height()/image.width())
    rounded(p, x-4, y-4, w+8, h+8, "#3b5965", 20)
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), 17, 17)
    p.save()
    p.setClipPath(path)
    p.drawImage(QRectF(x, y, w, h), image)
    p.restore()


def background(p, t):
    grad = QLinearGradient(0, 0, 1080, 1920)
    for pos, color in ((0, "#111b26"), (.52, "#17232e"), (1, "#21192e")):
        grad.setColorAt(pos, QColor(color))
    p.fillRect(QRectF(0, 0, 1080, 1920), grad)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(7):
        c = QColor(CYAN if i < 4 else PINK)
        c.setAlpha(16)
        p.setPen(QPen(c, 2))
        p.drawEllipse(QPointF(1070+70*math.sin(t*.3), 480), 140+i*65, 140+i*65)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(36):
        x = (i*137.5+math.sin(t*.45+i)*19) % 1080
        y = (i*193.3-t*13) % 1920
        c = QColor(CYAN if i % 2 else PINK)
        c.setAlpha(65)
        p.setBrush(c)
        p.drawEllipse(QPointF(x, y), 2+(i % 3), 2+(i % 3))


def scene(p, t, shots):
    p.scale(W/1080, H/1920)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    background(p, t)
    ends = (3.2, 7.6, 11.6, 15.6, 19.6, 24)
    index = next(i for i, end in enumerate(ends) if t < end)
    start = 0 if index == 0 else ends[index-1]
    local = t-start
    ease = min(1, max(0, local/.38))
    ease = 1-(1-ease)**3
    label(p, "DJ PROSTITUTKI  /  STUDIO", 64, 54, 700, 42, 24, CYAN, True)
    for n in range(6):
        rounded(p, 64+n*160, 116, 138, 5, "#394452", 2)
        fraction = 1 if n < index else (local/(ends[index]-start) if n == index else 0)
        if fraction:
            rounded(p, 64+n*160, 116, 138*fraction, 5, CYAN, 2)
    p.save()
    p.setOpacity(ease)
    p.translate(0, (1-ease)*35)
    if index == 0:
        label(p, "DJ", 65, 238, 850, 130, 110, CYAN, True)
        label(p, "PROSTITUTKI", 60, 350, 970, 130, 101, WHITE, True)
        label(p, "Студия для твоего микса", 65, 490, 950, 75, 43, MUTED)
        disc(p, 385, 970, 265, t*80, CYAN)
        disc(p, 740, 1190, 180, -t*95, PINK)
        label(p, "Нативное приложение Windows", 65, 1570, 950, 80, 39, WHITE, True)
    elif index == 1:
        label(p, "Две деки", 64, 205, 950, 110, 82, WHITE, True)
        label(p, "Своди треки вживую", 66, 320, 950, 68, 42, MUTED)
        card(p, shots["deck_a"], 65, 470, 950, 505)
        card(p, shots["deck_b"], 65, 1010, 950, 505)
        label(p, "Пластинки · перемотка · синхронизация", 65, 1600, 960, 70, 32, CYAN, True)
    elif index == 2:
        label(p, "Микшер и пэды", 64, 205, 970, 110, 77, WHITE, True)
        label(p, "Управляй переходами", 65, 320, 950, 65, 42, MUTED)
        card(p, shots["mixer"], 565, 485, 420, 890)
        for j, (a, b) in enumerate((("Кроссфейдер", "Плавный переход"),
                                    ("EQ и гейн", "Баланс частот"),
                                    ("Пэды", "Метки и петли"))):
            y = 520+j*235
            rounded(p, 65, y, 440, 185, "#263642")
            label(p, a, 88, y+22, 400, 65, 38, CYAN if j != 1 else PINK, True)
            label(p, b, 88, y+90, 400, 62, 29, MUTED)
        card(p, shots["wave"], 65, 1450, 950, 210)
    elif index == 3:
        label(p, "Автомикс", 64, 205, 970, 110, 82, WHITE, True)
        label(p, "Задай порядок треков", 65, 320, 950, 70, 42, MUTED)
        card(p, shots["automix"], 65, 480, 950, 600)
        for j, title in enumerate(("01   Neon Pulse", "02   Midnight Drive", "03   Afterglow")):
            y = 1050+j*110
            rounded(p, 65, y, 950, 88, "#24343f")
            label(p, title, 96, y, 860, 88, 36, CYAN if j == 0 else WHITE, j == 0)
        label(p, "Переходы по очереди", 65, 1550, 950, 75, 40, PINK, True)
    elif index == 4:
        label(p, "Поиск музыки", 64, 205, 970, 110, 78, WHITE, True)
        label(p, "Ищи по названию", 65, 320, 950, 70, 42, MUTED)
        card(p, shots["downloads"], 65, 490, 950, 610)
        for j, title in enumerate(("RUTUBE", "YouTube", "SoundCloud")):
            y = 1050+j*110
            rounded(p, 65, y, 950, 88, "#263642")
            label(p, title, 95, y, 860, 88, 38, CYAN if j == 0 else WHITE, True)
        label(p, "Для доступных записей", 65, 1540, 950, 70, 36, MUTED)
    else:
        label(p, "DJ PROSTITUTKI", 64, 210, 975, 110, 74, WHITE, True)
        label(p, "Открытый исходный код", 65, 325, 950, 70, 42, CYAN, True)
        disc(p, 540, 890, 295, t*75, PINK)
        rounded(p, 65, 1360, 950, 180, "#263642")
        label(p, "GitHub", 95, 1370, 850, 65, 35, CYAN, True)
        label(p, "github.com/Ixador/DJ-PROSTITUTKI", 95, 1433, 890, 72, 32, WHITE, True)
    p.restore()
    for i in range(80):
        x = 68+i*11.8
        energy = abs(math.sin(i*.27-t*5)*math.cos(i*.13+t*2))
        pulse = .65+.35*math.cos(t*4*math.pi)
        h = 3+32*energy*pulse*math.sin(math.pi*i/79)**.5
        c = QColor(CYAN if i < 48 else PINK)
        c.setAlpha(165)
        p.setPen(QPen(c, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x, 1745-h), QPointF(x, 1745+h))
    label(p, "WINDOWS   /   PYTHON   /   PYQT6", 65, 1810, 950, 48, 22, MUTED, True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    assets = args.output.parent/"assets"
    assets.mkdir(exist_ok=True)
    app = QApplication.instance() or QApplication([])
    load_fonts(app)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp)/"original.wav"
        audio = music(wav)
        shots = capture(args.project, assets, audio)
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pixel_format", "rgba",
               "-video_size", f"{W}x{H}", "-framerate", str(FPS), "-i", "pipe:0",
               "-i", str(wav), "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(args.output)]
        with open(assets/"encode.log", "wb") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
            try:
                image = QImage(W, H, QImage.Format.Format_RGBA8888)
                for frame in range(FPS*SECONDS):
                    painter = QPainter(image)
                    scene(painter, frame/FPS, shots)
                    painter.end()
                    proc.stdin.write(image.constBits().asstring(image.sizeInBytes()))
                proc.stdin.close()
                if proc.wait() != 0:
                    raise RuntimeError("FFmpeg failed. See encode.log")
            finally:
                if proc.poll() is None:
                    proc.kill()
    print(args.output)


if __name__ == "__main__":
    main()
