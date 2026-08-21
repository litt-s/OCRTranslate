from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QWidget


class SelectionSession(QObject):
    """多屏共享的全局选区状态 (虚拟桌面物理像素坐标)。

    拖拽可以跨屏幕进行: 鼠标按下后由该屏窗口接收全部鼠标事件
    (Windows 鼠标捕获), 用物理坐标更新选区; 各屏窗口通过 changed 信号
    重绘自己那一份选区交集, 松手时由调用方按各屏抓图合成最终图片。

    用物理像素坐标而不是 DIP 逻辑坐标: 物理空间里各显示器无缝相邻
    (例如外接 125% 缩放屏物理 1920px + 主屏 1920px), 合成时按物理位置
    摆放可避免 DIP 逻辑坐标里因缩放比例不同产生的"假缝隙"黑带。
    """

    changed = Signal()
    finished = Signal()
    cancelled = Signal()

    def __init__(self, desktop_rect: QRect):
        super().__init__()
        self._desktop = desktop_rect
        self._origin = None
        self._end = None
        self._result = QRect()

    def rect(self) -> QRect:
        """当前选区 (全局物理像素坐标), 未开始拖拽时为空。"""
        if self._origin is None or self._end is None:
            return QRect()
        return QRect(
            min(self._origin.x(), self._end.x()),
            min(self._origin.y(), self._end.y()),
            abs(self._origin.x() - self._end.x()) + 1,
            abs(self._origin.y() - self._end.y()) + 1,
        ).intersected(self._desktop)

    def is_active(self) -> bool:
        return self._origin is not None

    def start(self, global_pos: QPoint):
        self._origin = global_pos
        self._end = global_pos
        self.changed.emit()

    def move(self, global_pos: QPoint):
        self._end = global_pos
        self.changed.emit()

    def finish(self, global_pos: QPoint):
        self._end = global_pos
        rect = self.rect()
        self._origin = None
        self._end = None
        if rect.width() < 4 or rect.height() < 4:
            self.cancelled.emit()
            return
        self._result = rect
        self.finished.emit()

    def last_rect(self) -> QRect:
        return self._result

    def cancel(self):
        self._origin = None
        self._end = None
        self.cancelled.emit()


class RegionSelector(QWidget):
    """单屏截图选区窗口: 显示该屏截图并允许拖拽框选区域。

    多屏时给每块屏各创建一个实例, 每个窗口恰好覆盖对应屏幕
    (几何/图像与屏幕 1:1 对齐), 避免跨 DPI 屏幕拼大图导致的错位。
    选区状态由共享的 SelectionSession 维护, 支持跨屏框选。
    """

    def __init__(self, snapshot: QPixmap, screen_rect: QRect, phys_rect: QRect,
                 session: SelectionSession):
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
        self._screen_rect = screen_rect
        self._phys_rect = phys_rect
        self._session = session
        self._session.changed.connect(self.update)
        self.setGeometry(screen_rect)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    def showEvent(self, event):
        super().showEvent(event)
        self.raise_()
        self.activateWindow()

    def _phys_scale(self) -> float:
        """本屏 devicePixelRatio: 物理像素 / DIP 逻辑像素。"""
        return self._image.width() / max(1, self.width())

    def _to_phys(self, local: QPoint) -> QPoint:
        """窗口局部 DIP 坐标 -> 桌面物理像素坐标。"""
        scale = self._phys_scale()
        return QPoint(
            self._phys_rect.left() + round(local.x() * scale),
            self._phys_rect.top() + round(local.y() * scale),
        )

    def _selection_local(self) -> QRect:
        """本窗口需要高亮显示的选区部分 (本屏局部 DIP 坐标)。"""
        inter = self._session.rect().intersected(self._phys_rect)
        if inter.isEmpty():
            return QRect()
        rel = inter.translated(-self._phys_rect.topLeft())
        scale = self._phys_scale()
        return QRect(
            round(rel.left() / scale),
            round(rel.top() / scale),
            round(rel.width() / scale),
            round(rel.height() / scale),
        )

    def _device_rect(self, rect: QRect) -> QRect:
        """把 Widget 上的选区(DIP 坐标)换算成截图(设备像素)中的矩形。"""
        scale = self._phys_scale()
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

        sel = self._session.rect()
        local_sel = self._selection_local()
        if not local_sel.isEmpty():
            painter.drawImage(local_sel, self._plain, self._device_rect(local_sel))
            pen = QPen(QColor(46, 149, 255), 2)
            painter.setPen(pen)
            painter.drawRect(local_sel)

            # 尺寸标签只画在选区左上角所在的那块屏上, 显示整个跨屏选区的物理像素尺寸
            if self._phys_rect.contains(sel.topLeft()):
                label = "{} x {}".format(sel.width(), sel.height())
                font = QFont()
                font.setPointSize(9)
                painter.setFont(font)
                painter.setPen(Qt.GlobalColor.white)
                rel = sel.topLeft() - self._phys_rect.topLeft()
                origin = QPoint(round(rel.x() / self._phys_scale()),
                                round(rel.y() / self._phys_scale()))
                painter.fillRect(origin.x(), origin.y() - 22,
                                 painter.fontMetrics().horizontalAdvance(label) + 12, 20,
                                 QColor(46, 149, 255))
                painter.drawText(origin.x() + 6, origin.y() - 7, label)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self._session.cancel()
            return
        self._session.start(self._to_phys(event.position().toPoint()))

    def mouseMoveEvent(self, event):
        if self._session.is_active():
            self._session.move(self._to_phys(event.position().toPoint()))

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self._session.is_active():
            return
        self._session.finish(self._to_phys(event.position().toPoint()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._session.cancel()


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
