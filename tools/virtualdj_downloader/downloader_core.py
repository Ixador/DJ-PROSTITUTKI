import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from PyQt6.QtCore import QObject, pyqtSignal

SERVICES = ("RUTUBE", "Яндекс Музыка", "YouTube", "SoundCloud")
DOMAINS = {"RUTUBE": ("rutube.ru",), "Яндекс Музыка": ("music.yandex.ru",),
           "YouTube": ("youtube.com", "youtu.be"),
           "SoundCloud": ("soundcloud.com",)}
MAX_SECONDS = 3600
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def binary(name):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for path in (root/"bin"/(name+".exe"), root/".build-tools"/(name+".exe")):
        if path.is_file():
            return str(path)
    if name == "ffmpeg":
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    return shutil.which(name)


def valid_url(service, value):
    if not isinstance(value, str):
        return False
    try:
        u = urlsplit(value)
        host = (u.hostname or "").lower()
        return u.scheme == "https" and not u.username and not u.password and any(
            host == d or host.endswith("."+d) for d in DOMAINS[service])
    except (ValueError, KeyError):
        return False


def filename(text):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text)).strip(" .")[:140] or "Аудио"
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", text, re.I):
        text = "_"+text
    return text


def options():
    opts = {"quiet": True, "no_warnings": True, "noprogress": True,
            "socket_timeout": 15, "retries": 1, "noplaylist": True}
    deno = binary("deno")
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    return opts


def search(service, query):
    if service == "Яндекс Музыка":
        url = "https://api.music.yandex.net/search?" + urlencode(
            {"text": query, "type": "track", "page": 0})
        req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urlopen(req, timeout=15) as response:
            data = json.load(response)
        tracks = (data.get("result") or {}).get("tracks") or {}
        results = []
        for item in tracks.get("results") or []:
            if not isinstance(item, dict) or not item.get("id") or not item.get("title"):
                continue
            artists = ", ".join(str(a["name"]) for a in item.get("artists") or []
                                if isinstance(a, dict) and a.get("name"))
            albums = item.get("albums") or []
            album = next((a.get("id") for a in albums if isinstance(a, dict) and a.get("id")), None)
            track_id = str(item["id"])
            link = (f"https://music.yandex.ru/album/{album}/track/{track_id}" if album
                    else f"https://music.yandex.ru/track/{track_id}")
            results.append({"title": str(item["title"]), "artist": artists, "url": link,
                            "duration": int(item.get("durationMs") or 0)//1000,
                            "catalog_only": True})
        return results
    if service == "RUTUBE":
        url = "https://rutube.ru/api/search/video/?" + urlencode({"query": query, "page": 1, "limit": 20})
        req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urlopen(req, timeout=15) as response:
            payload = json.load(response)
        entries = payload.get("results", []) if isinstance(payload, dict) else []
    else:
        import yt_dlp
        opts = options()
        opts["extract_flat"] = True
        prefix = {"YouTube": "ytsearch20:", "SoundCloud": "scsearch20:"}[service]
        with yt_dlp.YoutubeDL(opts) as ydl:
            result = ydl.extract_info(prefix+query, download=False)
        entries = result.get("entries", []) if isinstance(result, dict) else []
    tracks = []
    for item in entries or []:
        if not isinstance(item, dict):
            continue
        if any(item.get(k) for k in ("is_live", "is_livestream", "is_hidden", "is_deleted", "is_locked", "is_paid")):
            continue
        url = item.get("video_url") if service == "RUTUBE" else item.get("webpage_url") or item.get("url")
        if service == "YouTube" and not valid_url(service, url):
            ident = item.get("id")
            url = "https://www.youtube.com/watch?v="+ident if isinstance(ident, str) else ""
        title = item.get("title")
        try:
            duration = int(item.get("duration") or 0)
        except (ValueError, TypeError):
            duration = 0
        if valid_url(service, url) and isinstance(title, str) and title.strip() and duration <= MAX_SECONDS:
            tracks.append({"title": title.strip(), "url": url, "duration": duration,
                           "artist": item.get("artist") or item.get("uploader") or ""})
    return tracks


class Cancelled(Exception):
    pass


def download(track, folder, fmt, cancel, progress):
    import yt_dlp
    dest = Path(folder)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".dj-download-", dir=dest) as tmp:
        def hook(state):
            if cancel.is_set():
                raise Cancelled("Загрузка отменена.")
            if state.get("status") == "downloading":
                total = state.get("total_bytes") or state.get("total_bytes_estimate") or 0
                pct = int(85*state.get("downloaded_bytes", 0)/total) if total else 0
                progress(min(85, pct), "Загрузка аудио…")
        opts = options()
        opts.update({"format": "bestaudio/best", "outtmpl": str(Path(tmp)/"source.%(ext)s"),
                     "max_filesize": 500_000_000, "progress_hooks": [hook],
                     "match_filter": yt_dlp.utils.match_filter_func(f"!is_live & duration <= {MAX_SECONDS}")})
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(track["url"], download=True)
            if not isinstance(info, dict):
                raise ValueError("Запись недоступна.")
            downloads = info.get("requested_downloads") or []
            first = downloads[0] if downloads and isinstance(downloads[0], dict) else {}
            source = first.get("filepath") or info.get("filepath") or ydl.prepare_filename(info)
        if cancel.is_set():
            raise Cancelled("Загрузка отменена.")
        if not source or not Path(source).is_file():
            raise ValueError("Аудиофайл не получен.")
        progress(90, "Преобразование аудио…")
        converted = Path(tmp)/("converted."+fmt)
        codec = ["-c:a", "libmp3lame", "-q:a", "2"] if fmt == "mp3" else ["-c:a", "pcm_s16le"]
        cmd = [binary("ffmpeg"), "-v", "error", "-nostdin", "-i", str(source), "-vn",
               "-metadata", "title="+track["title"], "-metadata", "artist="+str(track.get("artist") or ""),
               *codec, str(converted)]
        process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        while True:
            try:
                _, error = process.communicate(timeout=.25)
                break
            except subprocess.TimeoutExpired:
                if cancel.is_set():
                    process.kill()
                    process.communicate()
                    raise Cancelled("Загрузка отменена.")
        if process.returncode:
            raise ValueError(error.decode("utf-8", "replace") or "Ошибка FFmpeg.")
        base = filename(track["title"])
        n = 1
        while True:
            path = dest/(base + (f" ({n})" if n > 1 else "") + "." + fmt)
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                break
            except FileExistsError:
                n += 1
        try:
            os.replace(converted, path)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        progress(100, "Готово")
        return str(path)


class Worker(QObject):
    searched = pyqtSignal(object, str)
    progress = pyqtSignal(int, str)
    downloaded = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self.cancel = threading.Event()

    def start_search(self, service, query):
        def run():
            try:
                self.searched.emit(search(service, query), "")
            except Exception as e:
                self.searched.emit([], str(e))
        threading.Thread(target=run, daemon=True).start()

    def start_download(self, track, folder, fmt):
        self.cancel.clear()
        def run():
            try:
                path = download(track, folder, fmt, self.cancel, self.progress.emit)
                self.downloaded.emit(path, "")
            except Exception as e:
                self.downloaded.emit("", "Загрузка отменена." if self.cancel.is_set() else str(e))
        threading.Thread(target=run, daemon=True).start()
