import os
import threading
from pathlib import Path
from PyQt6.QtCore import (Qt, QObject, pyqtSignal, QAbstractTableModel, QModelIndex,
                          QSortFilterProxyModel, QSettings, QUrl, QMimeData)
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTreeView, QTableView, QHeaderView, QAbstractItemView,
    QListWidget, QListWidgetItem, QFileDialog, QSplitter, QMenu)
from PyQt6.QtGui import QFileSystemModel

EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".aiff", ".opus", ".wma"}
ROLE = Qt.ItemDataRole.UserRole


def button(text, fn):
    b = QPushButton(text)
    b.clicked.connect(lambda checked=False: fn())
    return b


def duration_text(n):
    return f"{int(n)//60:02}:{int(n)%60:02}" if n else "—"


def scan_folder(root):
    from mutagen import File
    rows = []
    for folder, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(folder, d))]
        for file in files:
            path = Path(folder) / file
            if path.suffix.lower() not in EXTENSIONS:
                continue
            title, artist, duration = path.stem, "", 0
            try:
                tag = File(str(path), easy=True)
                if tag:
                    title = str(tag.get("title", [title])[0])
                    artist = str(tag.get("artist", [""])[0])
                    duration = float(tag.info.length)
            except Exception:
                pass
            rows.append((str(path), title, artist, duration))
    return sorted(rows, key=lambda r: r[1].casefold())


class ScanSignals(QObject):
    ready = pyqtSignal(int, object, str)


class TracksModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 3

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        path, title, artist, duration = self.rows[index.row()]
        if role == ROLE:
            return path
        if role == Qt.ItemDataRole.DisplayRole:
            return (title, artist, duration_text(duration))[index.column()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return path
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ["Название", "Исполнитель", "Время"][section]
        return None

    def flags(self, index):
        return super().flags(index) | Qt.ItemFlag.ItemIsDragEnabled

    def mimeTypes(self):
        return ["text/uri-list"]

    def mimeData(self, indexes):
        mime = QMimeData()
        paths = list(dict.fromkeys(self.rows[i.row()][0] for i in indexes if i.isValid()))
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        return mime

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction


class Queue(QListWidget):
    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def add_path(self, path):
        item = QListWidgetItem(Path(path).stem)
        item.setData(ROLE, path)
        item.setToolTip(path)
        self.addItem(item)

    def paths(self):
        return [self.item(i).data(ROLE) for i in range(self.count())]

    def dragEnterEvent(self, e):
        if e.source() is self or e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if e.source() is self:
            super().dragMoveEvent(e)
        elif e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        if e.source() is self:
            e.setDropAction(Qt.DropAction.MoveAction)
            super().dropEvent(e)
        elif e.mimeData().hasUrls():
            for url in e.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in EXTENSIONS:
                    self.add_path(url.toLocalFile())
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()

    def move_selected(self, direction):
        row = self.currentRow()
        dest = row + direction
        if row < 0 or not 0 <= dest < self.count():
            return
        item = self.takeItem(row)
        self.insertItem(dest, item)
        self.setCurrentRow(dest)


class Library(QWidget):
    load = pyqtSignal(str, int)
    def __init__(self):
        super().__init__()
        self.settings = QSettings("DJ PROSTITUTKI", "Studio")
        self.root = ""
        self.generation = 0
        self.signals = ScanSignals()
        self.signals.ready.connect(self.scan_ready)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("БИБЛИОТЕКА"))
        bar.addWidget(button("＋ Папка с музыкой", self.choose_root))
        bar.addWidget(button("Все треки", lambda: self.scan(self.root) if self.root else None))
        self.root_label = QLabel("Папка не выбрана")
        bar.addWidget(self.root_label, 1)
        layout.addLayout(bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(split, 1)
        self.tree = QTreeView()
        self.fs = QFileSystemModel(self)
        from PyQt6.QtCore import QDir
        self.fs.setFilter(QDir.Filter.Dirs | QDir.Filter.NoDotAndDotDot)
        self.tree.setModel(self.fs)
        for col in range(1, 4):
            self.tree.hideColumn(col)
        self.tree.setHeaderHidden(True)
        self.tree.clicked.connect(lambda index: self.scan(self.fs.filePath(index)))
        split.addWidget(self.tree)
        middle = QWidget()
        mid = QVBoxLayout(middle)
        mid.setContentsMargins(0, 0, 0, 0)
        searchbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по библиотеке…")
        searchbar.addWidget(self.search, 1)
        searchbar.addWidget(button("На деку А", lambda: self.load_selected(0)))
        searchbar.addWidget(button("На деку Б", lambda: self.load_selected(1)))
        searchbar.addWidget(button("В очередь", self.enqueue))
        mid.addLayout(searchbar)
        self.model = TracksModel()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 145)
        self.table.setColumnWidth(2, 65)
        self.table.doubleClicked.connect(lambda _: self.load_selected(0))
        mid.addWidget(self.table, 1)
        self.count = QLabel("0 треков")
        mid.addWidget(self.count)
        split.addWidget(middle)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("ОЧЕРЕДЬ / ПОРЯДОК"))
        self.queue = Queue()
        rl.addWidget(self.queue, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("↑", lambda: self.queue.move_selected(-1)))
        actions.addWidget(button("↓", lambda: self.queue.move_selected(1)))
        actions.addWidget(button("Убрать", self.remove))
        rl.addLayout(actions)
        split.addWidget(right)
        split.setSizes([200, 600, 260])
        saved = self.settings.value("music_root", "")
        if saved and os.path.isdir(saved):
            self.set_root(saved)
        queue = self.settings.value("queue", [])
        if isinstance(queue, str):
            queue = [queue]
        for path in queue:
            if os.path.isfile(path):
                self.queue.add_path(path)

    def save(self):
        self.settings.setValue("queue", self.queue.paths())
        self.settings.sync()

    def choose_root(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите корневую папку", self.root)
        if folder:
            self.set_root(folder)

    def set_root(self, folder):
        self.root = folder
        self.settings.setValue("music_root", folder)
        self.root_label.setText(folder)
        self.tree.setRootIndex(self.fs.setRootPath(folder))
        self.scan(folder)

    def scan(self, folder):
        self.generation += 1
        generation = self.generation
        self.count.setText("Сканирование…")
        def worker():
            try:
                self.signals.ready.emit(generation, scan_folder(folder), "")
            except Exception as e:
                self.signals.ready.emit(generation, [], str(e))
        threading.Thread(target=worker, daemon=True).start()

    def scan_ready(self, generation, rows, error):
        if generation != self.generation:
            return
        self.model.replace(rows)
        self.count.setText(error or f"Треков: {len(rows)}")

    def selected_paths(self):
        return [self.proxy.data(i, ROLE) for i in self.table.selectionModel().selectedRows()]

    def load_selected(self, deck):
        paths = self.selected_paths()
        if paths:
            self.load.emit(paths[0], deck)

    def enqueue(self):
        for path in self.selected_paths():
            self.queue.add_path(path)

    def remove(self):
        for item in self.queue.selectedItems():
            self.queue.takeItem(self.queue.row(item))
