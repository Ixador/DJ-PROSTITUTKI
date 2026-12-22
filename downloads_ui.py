import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtCore import QObject, pyqtSignal, QStandardPaths
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QProgressBar, QFileDialog)
from audio_engine import executable, CREATE_NO_WINDOW, MAX_SECONDS
from dj_widgets import button

SERVICES = {
    "Яндекс Музыка": ("music.yandex.ru", "music.yandex.kz"),
    "ВКонтакте · Видео": ("vk.com", "vkvideo.ru"),
    "RUTUBE": ("rutube.ru",),
    "Одноклассники · Видео": ("ok.ru",),
    "Яндекс Диск": ("disk.yandex.ru", "yadi.sk"),
}


def validate_url(service, url):
    try:
        p = urlsplit(url)
    except ValueError:
        return False
    if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
        return False
    host = p.hostname.lower()
    if not any(host == d or host.endswith("." + d) for d in SERVICES[service]):
        return False
    if service == "Яндекс Музыка":
        return bool(re.search(r"/album/\d+/track/\d+", p.path))
    return True


def safe_name(title):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title).strip(" .")[:120] or "Аудио"
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", name, re.I):
        name = "_" + name
    return name


class DownloadWorker(QObject):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(str, str)

    def start(self, url, folder, fmt):
        def run():
            try:
                import yt_dlp
                dest = Path(folder)
                dest.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix="dj_download_", dir=dest) as tmp:
                    def hook(d):
                        if d.get("status") == "downloading":
                            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                            pct = min(90, int(90*d.get("downloaded_bytes", 0)/total)) if total else 0
                            self.progress.emit(pct, "Загрузка…")
                    opts = {"format": "bestaudio/best", "noplaylist": True,
                        "outtmpl": str(Path(tmp)/"source.%(ext)s"), "quiet": True,
                        "no_warnings": True, "socket_timeout": 20, "max_filesize": 200_000_000,
                        "progress_hooks": [hook],
                        "match_filter": yt_dlp.utils.match_filter_func(f"!is_live & duration <= {MAX_SECONDS}")}
                    deno = executable("deno")
                    if deno:
                        opts["js_runtimes"] = {"deno": {"path": deno}}
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                        if not info or info.get("_type") in ("playlist", "multi_video"):
                            raise ValueError("Укажите ссылку на один доступный трек или ролик.")
                        source = ydl.prepare_filename(info)
                        title = safe_name(info.get("title") or "Аудио")
                    self.progress.emit(93, "Преобразование аудио…")
                    converted = Path(tmp)/("converted." + fmt)
                    codec = ["-c:a", "libmp3lame", "-q:a", "2"] if fmt == "mp3" else ["-c:a", "pcm_s16le"]
                    subprocess.run([executable("ffmpeg"), "-v", "error", "-nostdin", "-i", source,
                        "-vn", *codec, str(converted)], check=True, capture_output=True,
                        creationflags=CREATE_NO_WINDOW)
                    output = dest/(title + "." + fmt)
                    n = 2
                    while output.exists():
                        output = dest/(f"{title} ({n}).{fmt}")
                        n += 1
                    shutil.move(str(converted), output)
                self.progress.emit(100, "Готово")
                self.finished.emit(str(output), "")
            except Exception as e:
                self.finished.emit("", str(e))
        threading.Thread(target=run, daemon=True).start()


class Downloads(QWidget):
    load = pyqtSignal(str, int)
    def __init__(self):
        super().__init__()
        self.worker = DownloadWorker()
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.finished)
        self.path = ""
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 14)
        layout.addWidget(QLabel("ЗАГРУЗКА ИЗ РОССИЙСКИХ СЕРВИСОВ"))
        row = QHBoxLayout()
        self.service = QComboBox()
        self.service.addItems(SERVICES.keys())
        row.addWidget(self.service)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Вставьте ссылку на трек или ролик")
        self.url.returnPressed.connect(self.start)
        row.addWidget(self.url, 1)
        self.go = button("Скачать", self.start)
        row.addWidget(self.go)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.folder = QLineEdit()
        music = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        self.folder.setText(str(Path(music or Path.home())/"DJ PROSTITUTKI"))
        row.addWidget(QLabel("Папка"))
        row.addWidget(self.folder, 1)
        row.addWidget(button("Выбрать…", self.choose))
        self.format = QComboBox()
        self.format.addItems(["mp3", "wav"])
        row.addWidget(self.format)
        layout.addLayout(row)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.message = QLabel("Поддержка зависит от доступности ссылки. Используйте контент с правом загрузки.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        row.addWidget(button("На деку А", lambda: self.send(0)))
        row.addWidget(button("На деку Б", lambda: self.send(1)))
        row.addStretch()
        layout.addLayout(row)
        layout.addStretch()

    def choose(self):
        p = QFileDialog.getExistingDirectory(self, "Папка загрузок", self.folder.text())
        if p:
            self.folder.setText(p)

    def start(self):
        if self.busy:
            return
        url, folder = self.url.text().strip(), self.folder.text().strip()
        if not validate_url(self.service.currentText(), url):
            self.message.setText("Проверьте ссылку и выбранный сервис. Для Яндекс Музыки нужна ссылка на отдельный трек.")
            return
        if not folder:
            self.message.setText("Выберите папку для сохранения.")
            return
        self.busy = True
        self.path = ""
        self.go.setEnabled(False)
        self.progress.setValue(0)
        self.message.setText("Подготовка загрузки…")
        self.worker.start(url, folder, self.format.currentText())

    def update_progress(self, value, text):
        self.progress.setValue(value)
        self.message.setText(text)

    def finished(self, path, error):
        self.busy = False
        self.go.setEnabled(True)
        self.path = path
        self.message.setText("Ошибка загрузки · " + error if error else "Сохранено · " + path)

    def send(self, i):
        if self.path:
            self.load.emit(self.path, i)
