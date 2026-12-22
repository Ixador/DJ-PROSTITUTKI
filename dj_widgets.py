import math
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget, QDial, QPushButton

def clock_text(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds//60:02}:{seconds%60:02}"


class Platter(QWidget):
    scratched = pyqtSignal(float, bool)
    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.angle = 0
        self.peaks = np.zeros(400)
        self.progress = 0
        self.drag = None
        self.setMinimumSize(180, 180)

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        return QSize(240, 240)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = self.pointer_angle(e.position())
            self.scratched.emit(0, True)

    def pointer_angle(self, p):
        return math.atan2(p.y()-self.height()/2, p.x()-self.width()/2)

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            angle = self.pointer_angle(e.position())
            delta = (angle-self.drag+math.pi) % (2*math.pi)-math.pi
            self.drag = angle
            self.angle += math.degrees(delta)
            self.scratched.emit(delta, True)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            self.scratched.emit(0, False)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2, self.height()/2)
        r = min(self.width(), self.height())/2 - 9
        p.setPen(QPen(self.color, 2))
        p.setBrush(QColor("#0a111c"))
        p.drawEllipse(QPointF(0, 0), r, r)
        p.save()
        p.rotate(self.angle)
        for i in range(13):
            rr = r*(0.36+i*0.047)
            p.setPen(QPen(QColor("#263446" if i%2 else "#304155"), 1))
            p.drawEllipse(QPointF(0, 0), rr, rr)
        for i in range(56):
            p.rotate(360/56)
            p.setPen(QPen(QColor("#233447"), 1))
            p.drawLine(QPointF(0, -r*.91), QPointF(0, -r*.96))
        p.setPen(QPen(self.color, 4))
        p.drawLine(QPointF(0, -r*.72), QPointF(0, -r*.87))
        p.restore()
        p.setPen(QPen(self.color, 2))
        p.setBrush(QColor("#192b3b"))
        p.drawEllipse(QPointF(0, 0), r*.29, r*.29)
        p.setPen(QPen(QColor("#9db2c9"), 1))
        p.drawEllipse(QPointF(0, 0), 4, 4)
        p.setPen(QPen(self.color, 3))
        p.drawArc(QRectF(-r-5, -r-5, 2*r+10, 2*r+10), 90*16, -int(self.progress*360*16))


class Waveform(QWidget):
    seek = pyqtSignal(float)
    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.peaks = np.zeros(400)
        self.progress = 0
        self.setMinimumHeight(52)
        self.setMaximumHeight(70)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        self.seek.emit(max(0, min(1, e.position().x()/max(1, self.width()))))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b1420"))
        w, h = self.width(), self.height()
        step = w / len(self.peaks)
        for i, v in enumerate(self.peaks):
            c = self.color if i/len(self.peaks) <= self.progress else QColor("#496077")
            p.setPen(QPen(c, max(1, step*.8)))
            length = max(1, min(1, float(v)*2.1)*h*.43)
            p.drawLine(QPointF(i*step, h/2-length), QPointF(i*step, h/2+length))
        p.setPen(QPen(QColor("white"), 2))
        p.drawLine(QPointF(self.progress*w, 0), QPointF(self.progress*w, h))


class Knob(QDial):
    def __init__(self, lo, hi, value, color):
        super().__init__()
        self.color = QColor(color)
        self.setRange(lo, hi)
        self.setValue(value)
        self.setNotchesVisible(False)
        self.setFixedSize(52, 52)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(26, 26)
        f = (self.value()-self.minimum()) / max(1, self.maximum()-self.minimum())
        rect = QRectF(-21, -21, 42, 42)
        p.setPen(QPen(QColor("#34455b"), 3))
        p.drawArc(rect, 225*16, -270*16)
        p.setPen(QPen(self.color, 3))
        p.drawArc(rect, 225*16, -int(270*f*16))
        p.setBrush(QColor("#202e40"))
        p.setPen(QPen(QColor("#42536a"), 1))
        p.drawEllipse(QPointF(0, 0), 16, 16)
        p.rotate(-135 + 270*f)
        p.setPen(QPen(self.color, 3))
        p.drawLine(QPointF(0, -7), QPointF(0, -14))


def button(text, fn):
    b = QPushButton(text)
    b.clicked.connect(lambda checked=False: fn())
    return b


