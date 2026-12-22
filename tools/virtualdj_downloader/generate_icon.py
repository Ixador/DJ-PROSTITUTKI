import struct
from pathlib import Path
from PyQt6.QtCore import QByteArray, QBuffer, QIODevice, QPointF, QRectF
from PyQt6.QtGui import QImage, QPainter, QColor, QLinearGradient, QPen
from PyQt6.QtWidgets import QApplication

app = QApplication([])
image = QImage(256, 256, QImage.Format.Format_ARGB32)
image.fill(QColor(0, 0, 0, 0))
p = QPainter(image)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
gradient = QLinearGradient(0, 0, 256, 256)
gradient.setColorAt(0, QColor("#183745"))
gradient.setColorAt(1, QColor("#29213d"))
p.setPen(QPen(QColor("#3a6575"), 3))
p.setBrush(gradient)
p.drawRoundedRect(QRectF(5, 5, 246, 246), 48, 48)
p.setBrush(QColor(0, 0, 0, 0))
p.setPen(QPen(QColor("#365260"), 2))
for radius in (86, 75, 64):
    p.drawEllipse(QPointF(128, 128), radius, radius)
p.setPen(QPen(QColor("#45d7e5"), 13))
p.drawLine(QPointF(128, 61), QPointF(128, 151))
p.drawLine(QPointF(94, 119), QPointF(128, 153))
p.drawLine(QPointF(128, 153), QPointF(162, 119))
p.setPen(QPen(QColor("#f36a72"), 12))
p.drawLine(QPointF(81, 174), QPointF(175, 174))
p.end()
data = QByteArray()
buffer = QBuffer(data)
buffer.open(QIODevice.OpenModeFlag.WriteOnly)
image.save(buffer, "PNG")
png = bytes(data)
header = struct.pack("<HHH", 0, 1, 1)
entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
Path(__file__).with_name("app.ico").write_bytes(header+entry+png)
