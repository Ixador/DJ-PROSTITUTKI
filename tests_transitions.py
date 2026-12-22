import os
import tempfile
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt, QPoint, QPointF, QMimeData, QUrl, QSettings
from PyQt6.QtGui import QDropEvent, QDragEnterEvent, QDragMoveEvent
from audio_engine import Engine
from main import Window


def main():
    app = QApplication([])
    import main as studio
    import library_ui
    test_settings = tempfile.TemporaryDirectory()
    factory = lambda *args: QSettings(str(Path(test_settings.name)/"test.ini"), QSettings.Format.IniFormat)
    studio.QSettings = library_ui.QSettings = factory
    Engine.start = lambda self: None
    w = Window()
    w.show()
    app.processEvents()
    w.motion_enabled = True
    w.sound_enabled = True
    w.switch(1)
    QTest.qWait(90)
    assert w.stack.overlay is not None
    w.stack.grab()
    with tempfile.TemporaryDirectory() as folder:
        paths = [str(Path(folder)/f"song{i}.wav") for i in range(3)]
        for path in paths:
            Path(path).touch()
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        view = w.auto_page.queue_view
        enter = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, mime,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        app.sendEvent(view.viewport(), enter)
        assert enter.isAccepted()
        move = QDragMoveEvent(QPoint(5, 5), Qt.DropAction.CopyAction, mime,
                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        app.sendEvent(view.viewport(), move)
        event = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        app.sendEvent(view.viewport(), event)
        app.processEvents()
        assert w.library.queue.paths() == paths, (w.library.queue.paths(), paths, event.isAccepted())
        assert w.auto_page.queue_view.count() == 3
        w.auto_page.queue_view.move_rows([0], 3)
        app.processEvents()
        assert w.library.queue.paths() == paths[1:] + paths[:1]
        w.library.queue.clear()
    w.switch(2)
    QTest.qWait(90)
    w.stack.grab()
    w.switch(0)
    QTest.qWait(650)
    assert w.stack.overlay is None
    out = np.empty((512, 2), dtype=np.float32)
    w.engine.play_ui_chime(1)
    w.engine.callback(out, 512, None, False)
    assert np.max(np.abs(out)) > 0
    w.engine.stop_ui_chime()
    w.mixer.trim_knobs[0].setValue(6)
    assert w.engine.decks[0].trim_db == 6
    w.mixer.trim_knobs[1].setValue(-12)
    assert w.engine.decks[1].trim_db == -12
    w.motion_enabled = False
    w.switch(1)
    assert w.stack.overlay is None
    w.close()
    print("Transition and gain tests passed")


if __name__ == "__main__":
    main()
