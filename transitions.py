import math
from PyQt6.QtCore import Qt, QVariantAnimation, QEasingCurve, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QLinearGradient, QPen
from PyQt6.QtWidgets import QWidget, QStackedWidget, QPushButton

COLORS = (("#cfd4dc", "#ffffff"), ("#aeb9ca", "#dce3ed"), ("#aeb0b6", "#e2e3e7"))


def tint(hex_color, alpha):
    c = QColor(hex_color)
    c.setAlpha(max(0, min(255, round(alpha))))
    return c


class ModeButton(QPushButton):
    def __init__(self, label, index):
        super().__init__(label)
        self.colors = COLORS[index]
        self.glint = 1.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(650)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.anim.valueChanged.connect(self.advance)

    def advance(self, value):
        self.glint = value
        self.update()

    def pulse(self):
        self.anim.stop()
        self.advance(0)
        self.anim.start()

    def clear_pulse(self):
        self.anim.stop()
        self.advance(1)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.glint >= 1 or not self.isChecked():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 5, 5)
        p.setClipPath(path)
        w, h = self.width(), self.height()
        x = -w*.5 + self.glint*w*2
        grad = QLinearGradient(x-w*.35, 0, x+w*.35, h*.35)
        grad.setColorAt(0, tint(self.colors[0], 0))
        grad.setColorAt(.5, tint(self.colors[1], 125*math.sin(math.pi*self.glint)))
        grad.setColorAt(1, tint(self.colors[0], 0))
        p.fillRect(self.rect(), grad)


class ShimmerOverlay(QWidget):
    def __init__(self, parent, before, after, direction, mode):
        super().__init__(parent)
        self.before, self.after = before, after
        self.direction = direction
        self.colors = COLORS[mode]
        self.progress = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(parent.rect())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h, f = self.width(), self.height(), self.progress
        p.fillRect(self.rect(), QColor("#22262b"))
        p.drawPixmap(QRectF(0, 0, w, h), self.before, QRectF(self.before.rect()))
        # A small drift accompanies the crossfade while keeping every edge covered.
        margin = w*.035*(1-f)
        shift = self.direction * margin * (1-f)
        p.setOpacity(f)
        p.drawPixmap(QRectF(-margin+shift, 0, w+2*margin, h),
                     self.after, QRectF(self.after.rect()))
        p.setOpacity(1)
        strength = math.sin(math.pi*f)
        if strength <= .001:
            return
        a, b = self.colors
        x = -w*.45 + f*w*1.9
        sheen = QLinearGradient(x-w*.28, 0, x+w*.28, h*.45)
        sheen.setColorAt(0, tint(a, 0))
        sheen.setColorAt(.3, tint(a, 35*strength))
        sheen.setColorAt(.53, tint(b, 80*strength))
        sheen.setColorAt(.75, tint(a, 28*strength))
        sheen.setColorAt(1, tint(b, 0))
        p.fillRect(self.rect(), sheen)
        # Fine, flowing light trails along the edges.
        for side in (0, 1):
            for layer in range(3):
                path = QPainterPath()
                for n in range(81):
                    u = n/80
                    xx = u*w
                    wave = math.sin(u*math.pi*3 - f*math.pi*2 + layer*.55)
                    yy = 7+layer*3 + wave*(3+layer*1.5)
                    if side:
                        yy = h-yy
                    if n == 0:
                        path.moveTo(xx, yy)
                    else:
                        path.lineTo(xx, yy)
                ink = QLinearGradient(0, 0, w, 0)
                ink.setColorAt(0, tint(a, 0))
                ink.setColorAt(.3, tint(a, (100-layer*18)*strength))
                ink.setColorAt(.7, tint(b, (100-layer*18)*strength))
                ink.setColorAt(1, tint(b, 0))
                p.setPen(QPen(ink, 1.4 if layer == 0 else .8))
                p.drawPath(path)


class TransitionStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.overlay = None
        self.animation = None

    def finish_transition(self):
        if self.animation:
            self.animation.stop()
            self.animation.deleteLater()
            self.animation = None
        if self.overlay:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None

    def transition_to(self, index, enabled=True):
        if index == self.currentIndex():
            return
        before = self.grab() if enabled and self.isVisible() else None
        self.finish_transition()
        old = self.currentIndex()
        self.setCurrentIndex(index)
        if before is None or before.isNull():
            return
        after = self.currentWidget().grab()
        self.overlay = ShimmerOverlay(self, before, after, 1 if index > old else -1, index)
        self.overlay.show()
        self.overlay.raise_()
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(520)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self.advance)
        self.animation.finished.connect(self.finish_transition)
        self.animation.start()

    def advance(self, value):
        if self.overlay:
            self.overlay.progress = value
            self.overlay.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.overlay:
            self.overlay.setGeometry(self.rect())
