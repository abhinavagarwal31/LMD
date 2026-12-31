"""Custom-painted widgets that give the app its heads-up-display look."""
import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QLinearGradient,
                           QPainter, QPen, QRadialGradient)
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QWidget

ACCENT = "#00E5FF"
SUCCESS = "#2CF5C4"
ERROR = "#FF7B8E"
WARNING = "#FFC857"
TEXT = "#D6F6FF"
MUTED = "#7FA9B8"


def mono_font(size, spacing=0.0, bold=False):
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    if sys.platform == "win32":
        font.setFamily("Consolas")  # the system default there is Courier New
    font.setPixelSize(size)  # points would come out a third larger than on a Mac
    font.setBold(bold)
    font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return font


def with_alpha(color, alpha):
    color = QColor(color)
    color.setAlpha(alpha)
    return color


class Backdrop(QWidget):
    """Window background: dark gradient with a faint grid."""
    GRID = 28

    def paintEvent(self, event):
        painter = QPainter(self)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor("#071821"))
        gradient.setColorAt(1, QColor("#03080D"))
        painter.fillRect(self.rect(), gradient)
        painter.setPen(QPen(with_alpha(ACCENT, 12), 1))
        for x in range(0, self.width(), self.GRID):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), self.GRID):
            painter.drawLine(0, y, self.width(), y)


class Panel(QFrame):
    """Translucent box with bright corner brackets."""
    CORNER = 12

    def __init__(self):
        super().__init__()
        self._color = ACCENT

    def set_color(self, color):
        self._color = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.fillRect(box, QColor(8, 32, 44, 190))
        painter.setPen(QPen(with_alpha(self._color, 45), 1))
        painter.drawRect(box)
        painter.setPen(QPen(QColor(self._color), 2))
        for x, dx in ((box.left(), 1), (box.right(), -1)):
            for y, dy in ((box.top(), 1), (box.bottom(), -1)):
                painter.drawLine(QPointF(x, y), QPointF(x + dx * self.CORNER, y))
                painter.drawLine(QPointF(x, y), QPointF(x, y + dy * self.CORNER))


class SegmentBar(QWidget):
    """Progress bar made of small segments. Values run from 0 to 1000."""
    SEGMENT, GAP = 7, 3

    def __init__(self):
        super().__init__()
        self._value = 0
        self._color = ACCENT
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Progress")

    def value(self):
        return self._value

    def setValue(self, value):
        self._value = max(0, min(1000, value))
        self.update()

    def set_color(self, color):
        self._color = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        step = self.SEGMENT + self.GAP
        filled = self.width() * self._value / 1000
        for x in range(0, self.width(), step):
            segment = QRectF(x, 0, min(self.SEGMENT, self.width() - x), self.height())
            painter.fillRect(segment, with_alpha(self._color, 32))
            if filled > x:
                segment.setWidth(min(segment.width(), filled - x))
                painter.fillRect(segment, QColor(self._color))


class TypedLabel(QLabel):
    """Label that types its text out one character at a time."""

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self._target = ""
        self._timer = QTimer(self, interval=18)
        self._timer.timeout.connect(self._type_next)

    def type_text(self, text, color=ACCENT):
        self.setStyleSheet(f"color: {color};")
        if text == self._target:
            return
        self._target = text
        self.setText("")
        self._timer.start()

    def _type_next(self):
        shown = len(self.text().rstrip("▌")) + 1
        if shown >= len(self._target):
            self.setText(self._target)
            self._timer.stop()
        else:
            self.setText(self._target[:shown] + "▌")


class Core(QWidget):
    """Animated rings around a readout of the whole batch's progress."""
    STATES = {  # state: (color, rotation speed in degrees per second)
        "idle": (ACCENT, 14),
        "active": (ACCENT, 70),
        "done": (SUCCESS, 14),
        "error": (ERROR, 14),
        "paused": (WARNING, 6),
    }
    FRAME_MS = 40

    def __init__(self, size=132):
        super().__init__()
        self.setFixedSize(size, size)
        self._state = "idle"
        self._caption = "READY"
        self._progress = 0.0
        self._angle = 0.0
        self._timer = QTimer(self, interval=self.FRAME_MS)
        self._timer.timeout.connect(self._advance)

    def set_state(self, state, caption, progress=0.0):
        self._state, self._caption, self._progress = state, caption, progress
        self.setAccessibleName(f"Status: {caption}")
        self.update()

    # Animate only while visible, so a minimized window costs nothing.
    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def _advance(self):
        self._angle += self.STATES[self._state][1] * self.FRAME_MS / 1000
        self.update()

    def paintEvent(self, event):
        color = self.STATES[self._state][0]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(self.width() / 200, self.height() / 200)

        pulse = 0.5 + 0.5 * math.sin(math.radians(self._angle * 4))
        glow = QRadialGradient(0, 0, 98)
        glow.setColorAt(0, with_alpha(color, 70 + int(40 * pulse)))
        glow.setColorAt(0.6, with_alpha(color, 22))
        glow.setColorAt(1, with_alpha(color, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(0, 0), 98, 98)
        painter.setBrush(Qt.NoBrush)

        # Outer tick marks
        painter.save()
        painter.rotate(self._angle * 0.3)
        for tick in range(60):
            major = tick % 5 == 0
            painter.setPen(QPen(with_alpha(color, 220 if major else 90), 2 if major else 1))
            painter.drawLine(QPointF(0, -96), QPointF(0, -87 if major else -91))
            painter.rotate(6)
        painter.restore()

        # Counter-rotating broken rings: radius, width, arc length, count, speed, opacity
        for radius, width, span, count, speed, alpha in (
                (80, 2, 70, 3, 1.0, 200), (58, 5, 24, 8, -0.7, 120), (49, 1.5, 150, 2, 1.6, 170)):
            painter.setPen(QPen(with_alpha(color, alpha), width, Qt.SolidLine, Qt.FlatCap))
            for part in range(count):
                self._arc(painter, radius, self._angle * speed + part * 360 / count, span)

        # Progress ring, clockwise from the top
        painter.setPen(QPen(with_alpha(color, 35), 7, Qt.SolidLine, Qt.FlatCap))
        self._arc(painter, 70, 0, 360)
        painter.setPen(QPen(QColor(color), 7, Qt.SolidLine, Qt.FlatCap))
        self._arc(painter, 70, 90, -360 * self._progress / 100)

        active = self._state == "active"
        text = f"{self._progress:.0f}%" if active else self._caption
        painter.setFont(mono_font(19 if active else 13, 0 if active else 1, bold=True))
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(-48, -20, 96, 40), Qt.AlignCenter, text)

    @staticmethod
    def _arc(painter, radius, start, span):
        painter.drawArc(QRectF(-radius, -radius, radius * 2, radius * 2), round(start * 16), round(span * 16))
