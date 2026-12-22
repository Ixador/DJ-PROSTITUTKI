import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from pathlib import Path
import numpy as np
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication
from audio_engine import Engine, RATE
from vinyl_audio import VinylMotion, scratch_voice


def main():
    t = np.arange(RATE*3, dtype=np.float32)/RATE
    data = np.column_stack((.15*np.sin(2*np.pi*220*t), .15*np.sin(2*np.pi*330*t)))
    for kind in ("baby", "flare", "jet", "spin"):
        dry, wet = Engine(), Engine()
        for engine in (dry, wet):
            engine.install(0, data, np.zeros(400), 120, "Test", True)
            engine.decks[0].pos = RATE
        wet.decks[0].effect = dict(kind=kind, origin=RATE, elapsed=0)
        a = dry.decks[0].render(512, .8)
        b = wet.decks[0].render(512, .8)
        assert dry.decks[0].pos == wet.decks[0].pos
        assert wet.decks[0].playing and np.isfinite(b).all()
        assert np.max(np.abs(b-a)) > .001, kind
        if kind != "spin":
            wet.decks[0].effect["release"] = wet.decks[0].effect["elapsed"]
            for _ in range(3):
                wet.decks[0].render(512, .8)
            assert wet.decks[0].effect is None
    engine = Engine()
    engine.install(0, data, np.zeros(400), 120, "Test", False)
    deck = engine.decks[0]
    assert not deck.playing
    deck.pos = RATE
    deck.vinyl.grab(deck.pos, False, 1)
    deck.vinyl.move(-.4, len(data))
    for _ in range(12):
        x = deck.render(512, 1)
        assert np.isfinite(x).all()
    assert deck.pos < RATE
    deck.vinyl.release()
    for _ in range(20):
        deck.render(512, 1)
    assert not deck.vinyl.active and not deck.playing
    app = QApplication.instance() or QApplication([])
    import main as studio
    import library_ui
    with tempfile.TemporaryDirectory() as folder:
        settings = lambda *a: QSettings(str(Path(folder)/"test.ini"), QSettings.Format.IniFormat)
        studio.QSettings = library_ui.QSettings = settings
        studio.Engine.start = lambda self: None
        w = studio.Window()
        w.timer.stop()
        w.manual_tokens[0] = 1
        w.loaded("manual:0:1", data, np.zeros(400), 120, "Test", "")
        assert len(w.engine.decks[0].data) and not w.engine.decks[0].playing
        w.play(0)
        assert w.engine.decks[0].playing
        w.close()
    print("Vinyl, overlay and paused-load tests passed")


if __name__ == "__main__":
    main()
