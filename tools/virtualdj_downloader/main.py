import math
import sys
from pathlib import Path
from PyQt6.QtCore import Qt, QUrl, QMimeData, QSettings, QStandardPaths
from PyQt6.QtGui import (QColor, QDesktopServices, QDrag,
                         QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPen, QShortcut)
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QComboBox, QPushButton, QListWidget, QListWidgetItem, QProgressBar,
    QFileDialog, QSplitter, QAbstractItemView, QInputDialog)
from downloader_core import SERVICES, Worker


class Banner(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(98)
        self.setMaximumHeight(110)
        row = QVBoxLayout(self)
        row.setContentsMargins(22, 10, 12, 10)
        small = QLabel("VIRTUALDJ  /  ВНЕШНИЙ ЗАГРУЗЧИК")
        small.setStyleSheet("color:#45d7e5;font-size:11px;font-weight:700;letter-spacing:1px;")
        row.addWidget(small)
        title = QLabel("Music Downloader")
        title.setStyleSheet("color:#f2f6fa;font-size:27px;font-weight:700;")
        row.addWidget(title)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#172936"))
        g.setColorAt(1, QColor("#262036"))
        p.fillRect(self.rect(), g)
        p.setPen(QPen(QColor("#3d9ba9"), 2))
        for n in range(42):
            x = self.width()-18-n*6
            h = 5+abs(math.sin(n*.47))*24
            p.drawLine(x, int(self.height()/2-h), x, int(self.height()/2+h))
        p.setPen(QPen(QColor("#45d7e5"), 2))
        p.drawLine(0, self.height()-2, self.width(), self.height()-2)


class FileList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)

    def startDrag(self, actions):
        urls = [QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)) for item in self.selectedItems()
                if Path(item.data(Qt.ItemDataRole.UserRole)).is_file()]
        if not urls:
            return
        mime = QMimeData()
        mime.setUrls(urls)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


def action(text, callback):
    b = QPushButton(text)
    b.clicked.connect(callback)
    return b


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VirtualDJ · Music Downloader")
        self.resize(930, 670)
        self.setMinimumSize(720, 490)
        self.settings = QSettings("DJ PROSTITUTKI", "VirtualDJ Downloader")
        self.worker = Worker()
        self.worker.searched.connect(self.search_done)
        self.worker.progress.connect(self.progress)
        self.worker.downloaded.connect(self.download_done)
        self.searching = self.downloading = self.closing = False
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(9)
        layout.addWidget(Banner())
        row = QHBoxLayout()
        self.service = QComboBox()
        self.service.addItems(SERVICES)
        self.service.setCurrentText(self.settings.value("service", "RUTUBE"))
        self.service.currentTextChanged.connect(self.service_changed)
        row.addWidget(self.service)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Название песни или исполнитель")
        self.query.returnPressed.connect(self.search)
        row.addWidget(self.query, 1)
        self.find = action("Найти", self.search)
        row.addWidget(self.find)
        layout.addLayout(row)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("РЕЗУЛЬТАТЫ"))
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda _: self.download())
        ll.addWidget(self.results, 1)
        row = QHBoxLayout()
        self.fetch = action("Скачать выбранное", self.download)
        self.fetch.setObjectName("primary")
        row.addWidget(self.fetch)
        row.addWidget(action("Открыть на сайте", self.open_result))
        ll.addLayout(row)
        splitter.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("СКАЧАННЫЕ ТРЕКИ"))
        self.files = FileList()
        rl.addWidget(self.files, 1)
        rl.addWidget(action("Открыть папку", self.open_folder))
        splitter.addWidget(right)
        splitter.setSizes([540, 300])
        layout.addWidget(splitter, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("Папка"))
        self.folder = QLineEdit()
        music = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation) or str(Path.home())
        self.folder.setText(self.settings.value("folder", str(Path(music)/"VirtualDJ Downloads")))
        row.addWidget(self.folder, 1)
        row.addWidget(action("Выбрать…", self.choose))
        self.format = QComboBox()
        self.format.addItems(["mp3", "wav"])
        self.format.setCurrentText(self.settings.value("format", "mp3"))
        row.addWidget(self.format)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        row.addWidget(self.bar, 1)
        self.cancel = action("Отмена", self.cancel_download)
        self.cancel.setEnabled(False)
        row.addWidget(self.cancel)
        layout.addLayout(row)
        self.status = QLabel("Введите название и выберите площадку.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        hint = QLabel("В VirtualDJ откройте эту папку в списке папок. Треки справа можно перетащить в VirtualDJ.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#96a9b9;")
        layout.addWidget(hint)
        self.shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self.shortcut.activated.connect(self.download)
        self.restore_files()
        self.setStyleSheet(STYLE)
        self.service_changed(self.service.currentText())

    def service_changed(self, service):
        if hasattr(self, "fetch"):
            self.fetch.setText("Найти для скачивания" if service == "Яндекс Музыка"
                               else "Скачать выбранное")
        if hasattr(self, "results"):
            self.results.clear()
        if hasattr(self, "status") and service == "Яндекс Музыка":
            self.status.setText("Поиск по каталогу Яндекс Музыки. Для MP3/WAV можно найти доступную запись на другой площадке.")

    def restore_files(self):
        for path in self.settings.value("recent", [], type=list):
            if Path(path).is_file():
                self.add_file(path)

    def add_file(self, path):
        item = QListWidgetItem(Path(path).name)
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setToolTip(path)
        self.files.insertItem(0, item)

    def search(self):
        query = self.query.text().strip()
        if not query or self.searching or self.downloading:
            return
        if "://" in query:
            self.status.setText("Введите название песни или исполнителя.")
            return
        self.searching = True
        self.results.clear()
        self.find.setEnabled(False)
        self.fetch.setEnabled(False)
        self.service.setEnabled(False)
        self.status.setText("Поиск…")
        self.worker.start_search(self.service.currentText(), query)

    def search_done(self, tracks, error):
        self.searching = False
        self.find.setEnabled(True)
        self.fetch.setEnabled(True)
        self.service.setEnabled(True)
        for track in tracks:
            seconds = track["duration"]
            duration = f"  ·  {seconds//60}:{seconds%60:02}" if seconds else ""
            artist = (" · "+track["artist"]) if track.get("artist") else ""
            item = QListWidgetItem(track["title"]+artist+duration)
            item.setData(Qt.ItemDataRole.UserRole, track)
            self.results.addItem(item)
        if self.results.count():
            self.results.setCurrentRow(0)
        message = f"Найдено записей · {len(tracks)}"
        if self.service.currentText() == "Яндекс Музыка":
            message += " · Выберите трек, чтобы открыть его или найти доступную запись."
        self.status.setText("Ошибка поиска · "+error if error else message)

    def selected(self):
        item = self.results.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def open_result(self):
        track = self.selected()
        if track:
            QDesktopServices.openUrl(QUrl(track["url"]))

    def download(self):
        track = self.selected()
        folder = self.folder.text().strip()
        if self.downloading or self.searching or not track or not folder:
            return
        if track.get("catalog_only"):
            service, ok = QInputDialog.getItem(self, "Поиск доступной записи",
                "Яндекс Музыка показывает каталог. Выберите площадку для поиска записи.",
                ["RUTUBE", "YouTube", "SoundCloud"], 0, False)
            if ok:
                self.service.setCurrentText(service)
                self.query.setText(" ".join(filter(None, (track.get("artist"), track["title"]))))
                self.search()
            return
        self.downloading = True
        self.fetch.setEnabled(False)
        self.find.setEnabled(False)
        self.service.setEnabled(False)
        self.cancel.setEnabled(True)
        self.bar.setValue(0)
        self.status.setText("Подготовка загрузки…")
        self.worker.start_download(track, folder, self.format.currentText())

    def progress(self, value, message):
        self.bar.setValue(value)
        self.status.setText(message)

    def cancel_download(self):
        self.worker.cancel.set()
        self.cancel.setEnabled(False)
        self.status.setText("Отмена…")

    def download_done(self, path, error):
        self.downloading = False
        self.fetch.setEnabled(True)
        self.find.setEnabled(True)
        self.service.setEnabled(True)
        self.cancel.setEnabled(False)
        if path:
            self.add_file(path)
            recent = [self.files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.files.count())]
            self.settings.setValue("recent", recent[:100])
        self.status.setText("Сохранено · "+path if path else "Ошибка · "+error)
        if self.closing:
            self.close()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Папка с музыкой", self.folder.text())
        if path:
            self.folder.setText(path)

    def open_folder(self):
        path = Path(self.folder.text().strip())
        if not self.folder.text().strip() or not path.is_dir():
            self.status.setText("Папка появится после первой загрузки.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def closeEvent(self, event):
        if self.downloading:
            self.closing = True
            self.cancel_download()
            event.ignore()
            return
        self.settings.setValue("folder", self.folder.text())
        self.settings.setValue("service", self.service.currentText())
        self.settings.setValue("format", self.format.currentText())
        event.accept()


STYLE = """
QWidget { background:#151b23; color:#dce5ed; font-family:'Segoe UI'; font-size:13px; }
QLabel { background:transparent; }
QPushButton, QLineEdit, QComboBox { background:#222d38; border:1px solid #394957;
 border-radius:6px; padding:7px 10px; }
QPushButton:hover { background:#304252; border-color:#4ca6b3; }
QPushButton:disabled { color:#71808d; background:#1b232c; }
QPushButton#primary { background:#167887; color:white; font-weight:700; border-color:#38bdcc; }
QListWidget { background:#10161d; border:1px solid #32404d; border-radius:7px; padding:4px;
 selection-background-color:#235b69; }
QListWidget::item { padding:7px; }
QProgressBar { background:#10161d; border:1px solid #32404d; border-radius:5px; text-align:center; }
QProgressBar::chunk { background:#16899b; border-radius:4px; }
QSplitter::handle { background:#27333e; width:4px; }
"""


if __name__ == "__main__":
    app = QApplication(sys.argv)
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(root/"app.ico")))
    window = Window()
    window.show()
    sys.exit(app.exec())
