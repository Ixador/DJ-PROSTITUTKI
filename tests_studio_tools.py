import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import wave
from pathlib import Path
import numpy as np
from PyQt6.QtWidgets import QApplication, QWidget
from audio_engine import Engine, RATE
from audio_fx import DeckFX, MixRecorder, separate_stems
from tutorial import Tutorial, LESSONS
from studio_tools import StudioTools


def main():
    app = QApplication.instance() or QApplication([])
    t = np.arange(12000, dtype=np.float32)/RATE
    data = np.column_stack((.3*np.sin(2*np.pi*440*t), .2*np.sin(2*np.pi*660*t)))
    stems = separate_stems(data)
    assert np.allclose(sum(stems), data, atol=1e-6)
    fx = DeckFX()
    for kind in range(1, 6):
        fx.kind = kind
        out = fx.process(data[:512], 120)
        assert out.shape == (512, 2) and np.isfinite(out).all()
    engine = Engine()
    engine.install(0, data, np.zeros(400), 120, "Test", True)
    engine.decks[0].stems = stems
    engine.decks[0].stem_gains = [0, 1, 1]
    engine.decks[0].roll = dict(start=0, length=1000, origin=0, elapsed=0)
    output = np.empty((512, 2), dtype=np.float32)
    engine.callback(output, 512, None, False)
    assert np.isfinite(output).all()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"record.wav"
        recorder = MixRecorder()
        recorder.start(path)
        recorder.push(output)
        recorder.stop()
        with wave.open(str(path)) as f:
            assert f.getnframes() == 512 and f.getnchannels() == 2
    class Stub(QWidget):
        quantize = True
        def __init__(self):
            super().__init__()
            self.engine = engine
        def open_tools(self, index):
            pass
        def switch(self, index):
            pass
    tools = StudioTools(Stub())
    tools.open_tab(1)
    assert tools.tabs.currentIndex() == 1
    tutorial = Tutorial(Stub())
    for _ in range(len(LESSONS)-1):
        tutorial.advance()
    assert tutorial.index == len(LESSONS)-1
    tools.close()
    tutorial.close()
    print("Studio tools tests passed")


if __name__ == "__main__":
    main()
