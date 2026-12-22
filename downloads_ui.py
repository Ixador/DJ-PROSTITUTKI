import re
import shutil
import subprocess
import tempfile
import threading
import json
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, urlopen

from PyQt6.QtCore import QObject, pyqtSignal, QStandardPaths, Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QProgressBar, QFileDialog, QListWidget, QListWidgetItem)
from audio_engine import executable, CREATE_NO_WINDOW, MAX_SECONDS
from dj_widgets import button

SERVICES = {
    "Яндекс Музыка": ("music.yandex.ru", "music.yandex.kz"),
    "ВКонтакте · Видео": ("vk.com", "vkvideo.ru"),
    "RUTUBE": ("rutube.ru",),
    "Одноклассники · Видео": ("ok.ru",),
    "Яндекс Диск": ("disk.yandex.ru", "yadi.sk"),
    "YouTube": ("youtube.com", "youtu.be"),
    "SoundCloud": ("soundcloud.com",),
}
SEARCH_SERVICES = ("RUTUBE", "YouTube", "SoundCloud")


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


def readable_error(error):
    detail = str(error)
    if "NoneType" in detail or "None" == detail:
        return ("Сервис вернул неполные данные. Попробуйте другой результат или "
                "поиск по названию в RUTUBE.")
    if "HTTP Error 403" in detail:
        return "Сервис отказал в доступе к материалу."
    return detail or "Сервис не ответил."


def rutube_results(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Поиск вернул неожиданный ответ.")
    results = []
    for item in payload["results"]:
        if not isinstance(item, dict):
            continue
        url = item.get("video_url")
        if (not isinstance(url, str) or not validate_url("RUTUBE", url)
                or not urlsplit(url).path.startswith("/video/")):
            continue
        if any(item.get(k) for k in ("is_hidden", "is_deleted", "is_locked", "is_paid", "is_livestream", "is_adult")):
            continue
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        results.append((title.strip(), url, item.get("duration") or 0))
    return results


class SearchWorker(QObject):
    finished = pyqtSignal(object, str)

    def start(self, query, service):
        def run():
            try:
                if service == "RUTUBE":
                    url = "https://rutube.ru/api/search/video/?" + urlencode(
                        {"query": query, "page": 1, "limit": 20})
                    req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
                    with urlopen(req, timeout=15) as response:
                        data = json.load(response)
                    results = rutube_results(data)
                else:
                    import yt_dlp
                    prefix = {"YouTube": "ytsearch20:", "SoundCloud": "scsearch20:"}[service]
                    options = {"extract_flat": True, "quiet": True, "no_warnings": True,
                               "noprogress": True, "socket_timeout": 15, "retries": 1}
                    deno = executable("deno")
                    if deno:
                        options["js_runtimes"] = {"deno": {"path": deno}}
                    with yt_dlp.YoutubeDL(options) as ydl:
                        response = ydl.extract_info(prefix + query, download=False)
                    entries = response.get("entries") if isinstance(response, dict) else []
                    results = []
                    for entry in entries or []:
                        if not isinstance(entry, dict) or entry.get("is_live"):
                            continue
                        link = entry.get("webpage_url") or entry.get("url")
                        if service == "YouTube" and not validate_url(service, link or ""):
                            ident = entry.get("id")
                            link = "https://www.youtube.com/watch?v=" + ident if isinstance(ident, str) else ""
                        if not isinstance(link, str) or not validate_url(service, link):
                            continue
                        title = entry.get("title")
                        duration = entry.get("duration") or 0
                        if isinstance(title, str) and title.strip() and (not duration or duration <= MAX_SECONDS):
                            results.append((title.strip(), link, duration))
                self.finished.emit(results, "")
            except Exception as e:
                self.finished.emit([], readable_error(e))
        threading.Thread(target=run, daemon=True).start()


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
                        "outtmpl": str(Path(tmp)/"source.%(ext)s"), "quiet": True, "noprogress": True,
                        "no_warnings": True, "socket_timeout": 20, "max_filesize": 200_000_000,
                        "progress_hooks": [hook],
                        "match_filter": yt_dlp.utils.match_filter_func(f"!is_live & duration <= {MAX_SECONDS}")}
                    deno = executable("deno")
                    if deno:
                        opts["js_runtimes"] = {"deno": {"path": deno}}
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                        if not isinstance(info, dict) or info.get("_type") in ("playlist", "multi_video"):
                            raise ValueError("Укажите ссылку на один доступный трек или ролик.")
                        downloads = info.get("requested_downloads") or []
                        first = downloads[0] if downloads and isinstance(downloads[0], dict) else {}
                        source = first.get("filepath") or info.get("filepath") or ydl.prepare_filename(info)
                        title = safe_name(info.get("title") or "Аудио")
                    if not source or not Path(source).is_file():
                        raise ValueError("Аудиофайл не получен. Попробуйте другой результат.")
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
                self.finished.emit("", readable_error(e))
        threading.Thread(target=run, daemon=True).start()


class Downloads(QWidget):
    load = pyqtSignal(str, int)
    def __init__(self):
        super().__init__()
        self.worker = DownloadWorker()
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.finished)
        self.search_worker = SearchWorker()
        self.search_worker.finished.connect(self.search_finished)
        self.path = ""
        self.busy = False
        self.searching = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 14)
        layout.addWidget(QLabel("ПОИСК И ЗАГРУЗКА МУЗЫКИ"))
        row = QHBoxLayout()
        self.method = QComboBox()
        self.method.addItems(["По названию", "По ссылке"])
        self.method.currentIndexChanged.connect(self.change_method)
        row.addWidget(self.method)
        self.service = QComboBox()
        self.service.addItems(SERVICES.keys())
        row.addWidget(self.service)
        self.url = QLineEdit()
        self.url.returnPressed.connect(self.submit)
        self.url.textChanged.connect(self.clear_search)
        row.addWidget(self.url, 1)
        self.find = button("Найти", self.search)
        row.addWidget(self.find)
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
        self.results = QListWidget()
        self.results.setMinimumHeight(60)
        self.results.itemDoubleClicked.connect(lambda _: self.start())
        layout.addWidget(self.results, 1)
        row = QHBoxLayout()
        row.addWidget(button("На деку А", lambda: self.send(0)))
        row.addWidget(button("На деку Б", lambda: self.send(1)))
        row.addStretch()
        layout.addLayout(row)
        self.change_method(0)

    def change_method(self, index):
        by_name = index == 0
        if by_name:
            self.service.clear()
            self.service.addItems(SEARCH_SERVICES)
        else:
            self.service.clear()
            self.service.addItems(SERVICES.keys())
        self.service.setEnabled(True)
        self.find.setVisible(by_name)
        self.results.setVisible(by_name)
        self.url.clear()
        self.url.setPlaceholderText("Название песни или исполнитель" if by_name else
                                    "Ссылка на трек или ролик")
        self.message.setText("Введите название и нажмите «Найти»." if by_name else
                             "Выберите сервис и вставьте ссылку.")
        if by_name:
            self.results.clear()

    def clear_search(self, text):
        if self.method.currentIndex() == 0:
            self.results.clear()

    def submit(self):
        if self.method.currentIndex() == 0:
            self.search()
        else:
            self.start()

    def search(self):
        if self.searching:
            return
        query = self.url.text().strip()
        if not query:
            self.message.setText("Введите название песни.")
            return
        self.searching = True
        self.results.clear()
        self.method.setEnabled(False)
        self.url.setEnabled(False)
        self.find.setEnabled(False)
        self.service.setEnabled(False)
        self.message.setText("Поиск · " + self.service.currentText())
        self.search_worker.start(query, self.service.currentText())

    def search_finished(self, results, error):
        self.searching = False
        self.method.setEnabled(True)
        self.service.setEnabled(True)
        self.url.setEnabled(True)
        self.find.setEnabled(True)
        self.results.clear()
        for title, url, duration in results:
            try:
                seconds = max(0, int(duration))
            except (TypeError, ValueError):
                seconds = 0
            time = f" · {seconds//60}:{seconds%60:02}" if seconds else ""
            item = QListWidgetItem(title + time)
            item.setData(Qt.ItemDataRole.UserRole, url)
            self.results.addItem(item)
        if self.results.count():
            self.results.setCurrentRow(0)
        self.message.setText("Ошибка поиска · " + error if error else
                             f"Найдено: {self.results.count()}. Выберите запись для загрузки.")

    def choose(self):
        p = QFileDialog.getExistingDirectory(self, "Папка загрузок", self.folder.text())
        if p:
            self.folder.setText(p)

    def start(self):
        if self.busy:
            return
        folder = self.folder.text().strip()
        if self.method.currentIndex() == 0:
            item = self.results.currentItem()
            if not item:
                self.message.setText("Сначала найдите и выберите запись.")
                return
            url = item.data(Qt.ItemDataRole.UserRole)
            service = self.service.currentText()
        else:
            url = self.url.text().strip()
            service = self.service.currentText()
        if not validate_url(service, url):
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
