import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import wave
from pathlib import Path
import numpy as np
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QSettings
from audio_engine import Engine, RATE
from main import Window
from downloads_ui import validate_url, safe_name


def main():
    app = QApplication([])
    Engine.start = lambda self: None
    import main as studio
    import library_ui
    assert validate_url("Яндекс Музыка", "https://music.yandex.ru/album/123/track/456")
    assert validate_url("RUTUBE", "https://rutube.ru/video/abc/")
    assert not validate_url("RUTUBE", "https://rutube.ru.example.org/video/abc/")
    assert not validate_url("RUTUBE", "file:///test.wav")
    assert safe_name("CON") == "_CON"
    with tempfile.TemporaryDirectory() as folder:
        factory = lambda *args: QSettings(str(Path(folder)/"test.ini"), QSettings.Format.IniFormat)
        studio.QSettings = library_ui.QSettings = factory
        paths = []
        t = np.arange(RATE*2) / RATE
        for i in range(3):
            p = Path(folder) / f"track_{i}.wav"
            samples = (np.sin(2*np.pi*(220+i*55)*t)*8000).astype("<i2")
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(RATE)
                w.writeframes(samples.tobytes())
            paths.append(str(p))
        window = Window()
        window.timer.stop()
        window.library.set_root(folder)
        deadline = time.monotonic()+15
        while window.library.model.rowCount() < 3 and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        assert window.library.model.rowCount() == 3
        window.load_manual(paths[0], 0)
        while not len(window.engine.decks[0].data) and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        assert len(window.engine.decks[0].data)
        window.pad(0, 0, 0)
        assert window.engine.decks[0].cues[0] is not None
        window.pad(0, 2, 2)
        assert window.engine.decks[0].loop
        window.pad(0, 2, 2)
        window.pad_press(0, 0, 1)
        assert window.engine.decks[0].grid_origin >= 0
        window.pad_press(0, 2, 0)
        out = np.empty((512, 2), dtype=np.float32)
        window.engine.callback(out, 512, None, False)
        assert window.engine.decks[0].effect is not None
        window.pad_release(0, 2, 0)
        for _ in range(2):
            window.engine.callback(out, 512, None, False)
        assert window.engine.decks[0].effect is None
        window.engine.decks[0].samples[0] = window.engine.decks[0].data[:1024].copy()
        window.pad_press(0, 3, 0)
        assert window.engine.decks[0].sample_pos[0] == 0
        window.switch(1)
        for p in paths:
            window.library.queue.add_path(p)
        window.library.queue.move_selected(1)
        window.start_auto()
        seen = set()
        out = np.empty((512, 2), dtype=np.float32)
        deadline = time.monotonic()+30
        while window.auto_running and time.monotonic() < deadline:
            app.processEvents()
            window.engine.callback(out, 512, None, False)
            window.auto_tick()
            if window.auto_index >= 0:
                seen.add(window.auto_index)
            time.sleep(.001)
        assert seen == {0, 1, 2}, seen
        assert not window.auto_running
        window.close()
    print("Smoke tests passed")


if __name__ == "__main__":
    main()
