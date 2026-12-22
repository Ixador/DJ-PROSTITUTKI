import sys
import json
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from PyQt6.QtCore import QCoreApplication
from downloads_ui import rutube_results, readable_error, DownloadWorker


def main():
    assert rutube_results({"results": [None, {"title": None}]}) == []
    try:
        rutube_results(None)
        raise AssertionError("Invalid response accepted")
    except ValueError:
        pass
    assert "неполные" in readable_error(TypeError("'NoneType' object is not subscriptable"))
    if "--live" not in sys.argv:
        print("Download response tests passed")
        return
    app = QCoreApplication([])
    url = "https://rutube.ru/api/search/video/?" + urlencode(
        {"query": "проверка звука", "page": 1, "limit": 20})
    req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urlopen(req, timeout=15) as response:
        results = rutube_results(json.load(response))
    short = [(title, link, int(duration)) for title, link, duration in results
             if str(duration).isdigit() and 3 <= int(duration) <= 300]
    if not short:
        raise RuntimeError("No short public result available for the live test")
    result = []
    worker = DownloadWorker()
    worker.finished.connect(lambda path, error: result.append((path, error)))
    with tempfile.TemporaryDirectory() as folder:
        worker.start(min(short, key=lambda x: x[2])[1], folder, "wav")
        deadline = time.monotonic() + 90
        while not result and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.02)
        if not result:
            raise RuntimeError("Download timed out")
        path, error = result[0]
        if error or not Path(path).is_file():
            raise RuntimeError(error or "Output missing")
        print("Live RUTUBE search and WAV download passed")


if __name__ == "__main__":
    main()
