from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QWidget


class RegionSelector(QWidget):
    """全屏截图选区窗口: 显示截图并允许拖拽框选区域。"""

    region_selected = Signal(QImage)
    cancelled = Signal()

    def __init__(self, snapshot: QPixmap, desktop_rect: QRect):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self._snapshot = snapshot
        self._image = snapshot.toImage()
        self._plain = snapshot.toImage().copy()
        if self._plain.devicePixelRatio() > 1:
            self._plain.setDevicePixelRatio(1)
        self._desktop = desktop_rect
        self._origin = None
        self._rect = QRect()
        self.setGeometry(desktop_rect)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    def showEvent(self, event):
        super().showEvent(event)
        self.raise_()
        self.activateWindow()

    def _selection_rect(self, pos) -> QRect:
        """从拖拽起点到当前点的选区矩形(含端点、限widget内)。"""
        o = self._origin
        e = pos.toPoint()
        return QRect(
            min(o.x(), e.x()),
            min(o.y(), e.y()),
            abs(o.x() - e.x()) + 1,
            abs(o.y() - e.y()) + 1,
        ).intersected(self.rect())

    def _image_scale(self) -> float:
        return self._image.width() / max(1, self.width())

    def _device_rect(self, rect: QRect) -> QRect:
        """把 Widget 上的选区(DIP 坐标)换算成截图(设备像素)中的矩形。"""
        scale = self._image_scale()
        return QRect(
            int(rect.left() * scale),
            int(rect.top() * scale),
            int(rect.width() * scale),
            int(rect.height() * scale),
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawImage(0, 0, self._image)

        painter.fillRect(self.rect(), QColor(0, 0, 0, 120))

        if not self._rect.isEmpty():
            painter.drawImage(self._rect, self._plain, self._device_rect(self._rect))
            pen = QPen(QColor(46, 149, 255), 2)
            painter.setPen(pen)
            painter.drawRect(self._rect)

            scale = self._image_scale()
            size = self._rect.size() * scale
            label = "{} x {}".format(int(size.width()), int(size.height()))
            font = QFont()
            font.setPointSize(9)
            painter.setFont(font)
            painter.setPen(Qt.GlobalColor.white)
            painter.fillRect(self._rect.left(), self._rect.top() - 22,
                             painter.fontMetrics().horizontalAdvance(label) + 12, 20,
                             QColor(46, 149, 255))
            painter.drawText(self._rect.left() + 6, self._rect.top() - 7, label)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
            return
        self._origin = event.position().toPoint()
        self._rect = QRect(self._origin, self._origin)

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._rect = self._selection_rect(event.position())
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        rect = self._selection_rect(event.position())
        self._origin = None
        self._rect = QRect()
        if rect.width() < 4 or rect.height() < 4:
            self._cancel()
            return
        crop = self._device_rect(rect)
        self.close()
        self.region_selected.emit(self._plain.copy(crop))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()

    def _cancel(self):
        self.close()
        self.cancelled.emit()


class Toast(QWidget):
    """屏幕上的小提示气泡, 自动消失。"""

    def __init__(self, text: str = "", ms: int = 3000):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        label = QLabel(self)
        label.setStyleSheet(
            "color: white; background: rgba(30,30,30,220);"
            "border-radius: 8px; padding: 10px 18px; font-size: 14px;"
        )
        label.setText(text)
        label.adjustSize()
        self.setFixedSize(label.size())
        label.move(0, 0)
        self._timer_id = None
        self._ms = ms

    def show_near(self, pos=None, ms: int | None = None):
        if ms is not None:
            self._ms = ms
        screen = QApplication.screenAt(pos or self.pos())
        geo = screen.availableGeometry()
        x = geo.left() + (geo.width() - self.width()) // 2
        y = geo.top() + geo.height() // 3
        self.move(x, y)
        self.show()
        self._restart_timer()

    def set_text(self, text: str):
        label = self.findChild(QLabel)
        label.setText(text)
        label.adjustSize()
        self.setFixedSize(label.size())
        self._restart_timer()

    def _restart_timer(self):
        self._stop_timer()
        self._timer_id = self.startTimer(self._ms)

    def _stop_timer(self):
        if self._timer_id is not None:
            self.killTimer(self._timer_id)
            self._timer_id = None

    def timerEvent(self, event):
        self.close()

    def closeEvent(self, event):
        self._stop_timer()
        super().closeEvent(event)
