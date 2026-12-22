import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import shutil
import sys
import tempfile
import threading
import types
import wave
from pathlib import Path
from unittest.mock import patch
from downloader_core import download, filename, valid_url, Cancelled


def main():
    assert filename("CON.txt") == "_CON.txt"
    assert not valid_url("YouTube", "https://youtube.com.example.org/watch")
    assert valid_url("SoundCloud", "https://soundcloud.com/artist/track")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = root/"sample.wav"
        with wave.open(str(source), "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(44100)
            file.writeframes(b"\0"*44100)

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def extract_info(self, url, download):
                target = Path(self.opts["outtmpl"].replace("%(ext)s", "wav"))
                shutil.copyfile(source, target)
                return {"filepath": str(target)}

        fake = types.SimpleNamespace(YoutubeDL=FakeYDL, utils=types.SimpleNamespace(
            match_filter_func=lambda expression: None))
        track = {"title": "Тест", "url": "https://soundcloud.com/artist/track"}
        with patch.dict(sys.modules, {"yt_dlp": fake}):
            first = download(track, root/"out", "wav", threading.Event(), lambda *args: None)
            second = download(track, root/"out", "mp3", threading.Event(), lambda *args: None)
            assert Path(first).is_file() and Path(second).is_file()
            cancel = threading.Event()
            cancel.set()
            try:
                download(track, root/"out", "wav", cancel, lambda *args: None)
                raise AssertionError("Cancellation failed")
            except Cancelled:
                pass
    print("Downloader tests passed")


if __name__ == "__main__":
    main()
