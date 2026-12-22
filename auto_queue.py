import json
from pathlib import Path
from PyQt6.QtCore import Qt, QTimer, QMimeData, QUrl
from PyQt6.QtGui import QDrag, QPainter, QColor, QPen
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView
from library_ui import EXTENSIONS, ROLE


class AutoQueueView(QListWidget):
    """A second view of the library queue, with file and row drops."""
    def __init__(self):
        super().__init__()
        self.queue = None
        self.pending_sync = False
        self.drop_row = None
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setMinimumHeight(90)
        self.setObjectName("autoQueue")
        self.setToolTip("Перетащите файлы из библиотеки или Проводника. Перетаскивайте строки для смены порядка.")

    def bind(self, queue):
        self.queue = queue
        model = queue.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.rowsMoved,
                       model.modelReset, model.dataChanged):
            signal.connect(self.schedule_sync)
        self.sync()

    def schedule_sync(self, *args):
        if not self.pending_sync:
            self.pending_sync = True
            QTimer.singleShot(0, self.sync)

    def sync(self):
        self.pending_sync = False
        if self.queue is None:
            return
        selected = {i.row() for i in self.selectedIndexes()}
        self.clear()
        for n in range(self.queue.count()):
            source = self.queue.item(n)
            item = QListWidgetItem(f"{n+1:02}   {source.text()}")
            item.setData(ROLE, source.data(ROLE))
            item.setToolTip(source.toolTip())
            self.addItem(item)
            if n in selected:
                item.setSelected(True)
        self.viewport().update()

    def startDrag(self, actions):
        rows = sorted({i.row() for i in self.selectedIndexes()})
        if not rows:
            return
        mime = QMimeData()
        mime.setData("application/x-dj-queue-rows", json.dumps(rows).encode("ascii"))
        mime.setUrls([QUrl.fromLocalFile(self.item(i).data(ROLE)) for i in rows])
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)

    def acceptable(self, e):
        return self.queue is not None and (e.source() in (self, self.queue) or e.mimeData().hasUrls())

    def insertion_row(self, point):
        index = self.indexAt(point)
        if not index.isValid():
            return self.count()
        rect = self.visualRect(index)
        return index.row() + int(point.y() > rect.center().y())

    def move_rows(self, rows, target):
        rows = sorted({r for r in rows if 0 <= r < self.queue.count()})
        items = [self.queue.item(r) for r in rows]
        target = max(0, min(self.queue.count(), target))
        target -= sum(r < target for r in rows)
        for r in reversed(rows):
            self.queue.takeItem(r)
        for offset, item in enumerate(items):
            self.queue.insertItem(target+offset, item)
        self.schedule_sync()

    def dragEnterEvent(self, e):
        if self.acceptable(e):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self.acceptable(e):
            self.drop_row = self.insertion_row(e.position().toPoint())
            self.viewport().update()
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self.drop_row = None
        self.viewport().update()
        e.accept()

    def dropEvent(self, e):
        if not self.acceptable(e):
            e.ignore()
            return
        target = self.insertion_row(e.position().toPoint())
        self.drop_row = None
        if e.source() in (self, self.queue):
            source = e.source()
            rows = sorted({i.row() for i in source.selectedIndexes()})
            self.move_rows(rows, target)
        else:
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            for path in paths:
                if Path(path).suffix.lower() not in EXTENSIONS or not Path(path).is_file():
                    continue
                path = str(Path(path))
                self.queue.add_path(path)
                item = self.queue.takeItem(self.queue.count()-1)
                self.queue.insertItem(target, item)
                target += 1
        self.schedule_sync()
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        self.viewport().update()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self.viewport())
        if not self.count():
            p.setPen(QColor("#91a3ae"))
            p.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter,
                       "Перетащите сюда песни из библиотеки или Проводника")
        if self.drop_row is not None:
            if self.drop_row < self.count():
                y = self.visualItemRect(self.item(self.drop_row)).top()
            elif self.count():
                y = self.visualItemRect(self.item(self.count()-1)).bottom()+1
            else:
                y = 2
            p.setPen(QPen(QColor("#27c6d9"), 3))
            p.drawLine(4, y, self.viewport().width()-4, y)
