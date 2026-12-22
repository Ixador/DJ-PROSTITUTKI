import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from pathlib import Path
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication


def main():
    app = QApplication([])
    with tempfile.TemporaryDirectory() as folder:
        settings = lambda *args: QSettings(str(Path(folder)/"test.ini"), QSettings.Format.IniFormat)
        import main as studio
        import library_ui
        studio.QSettings = library_ui.QSettings = settings
        studio.Engine.start = lambda self: None
        window = studio.Window()
        window.timer.stop()
        window.show()
        for index in (3, 4, 1, 2, 0):
            window.switch(index)
            app.processEvents()
            window.pages.finish()
            window.stack.finish_transition()
            assert window.sidebar.buttons[index].isChecked()
        for preset in studio.PRESETS:
            window.apply_preset(preset)
            assert window.preset == preset
        window.set_motion(False)
        window.set_quantize(False)
        window.set_limiter(False)
        window.set_sound(False)
        window.close()
        sys.path.insert(0, str(Path(__file__).parent/"virtualdj_downloader"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("downloader_window", Path(__file__).parent/"virtualdj_downloader"/"main.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.QSettings = settings
        window = module.Window()
        window.show()
        for index in (2, 3, 1, 0):
            window.switch_page(index)
            app.processEvents()
            window.pages.finish()
            assert window.sidebar.buttons[index].isChecked()
        for preset in module.PRESETS:
            window.apply_preset(preset)
            assert window.preset == preset
        window.set_motion(False)
        window.close()
    print("Appearance and navigation tests passed")


if __name__ == "__main__":
    main()
