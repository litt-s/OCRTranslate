from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app import autostart


def make_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(46, 149, 255))
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setPen(QColor("white"))
    font = QFont("Microsoft YaHei", 30, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "译")
    painter.end()
    return QIcon(pixmap)


class TrayIcon(QSystemTrayIcon):
    capture_requested = Signal()
    settings_requested = Signal()
    show_window_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config, parent=None):
        super().__init__(make_icon(), parent)
        self._config = config
        self.setToolTip("OCR 翻译助手\n截图识别后可翻译 / 搜索 / 复制")
        self.setContextMenu(self._build_menu())
        self.activated.connect(self._on_activated)
        self._sync_autostart_action()

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        act_window = menu.addAction("显示主界面")
        act_window.triggered.connect(self.show_window_requested.emit)

        act_capture = menu.addAction("截图识别")
        act_capture.triggered.connect(self.capture_requested.emit)

        act_settings = menu.addAction("设置…")
        act_settings.triggered.connect(self.settings_requested.emit)

        menu.addSeparator()

        self._act_autostart = menu.addAction("开机自启")
        self._act_autostart.setCheckable(True)
        self._act_autostart.setChecked(autostart.is_enabled())
        self._act_autostart.toggled.connect(self._toggle_autostart)

        menu.addSeparator()

        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self.quit_requested.emit)
        return menu

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window_requested.emit()

    def _toggle_autostart(self, checked: bool):
        if checked:
            ok = autostart.enable()
        else:
            ok = autostart.disable()
        if not ok:
            self._act_autostart.blockSignals(True)
            self._act_autostart.setChecked(not checked)
            self._act_autostart.blockSignals(False)
            self.showMessage("OCR 翻译助手", "开机自启设置失败", QSystemTrayIcon.MessageIcon.Warning)

    def _sync_autostart_action(self):
        if self._act_autostart is not None:
            self._act_autostart.setChecked(autostart.is_enabled())
