from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.hotkey import normalize


class MainWindow(QWidget):
    """主界面: 启动后可见, 关闭时隐藏到托盘。"""

    capture_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("OCR 翻译助手")
        self.setFixedSize(380, 300)

        title = QLabel("OCR 翻译助手")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 26px; font-weight: bold; color: #2f6fed;")

        hotkey = normalize(config.get("hotkey", "<ctrl>+<shift>+<f1>"))
        self._hotkey_label = QLabel("全局快捷键:  " + hotkey.replace("<", "").replace(">", "").replace("+", " + "))
        self._hotkey_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hotkey_label.setStyleSheet("color: #666; font-size: 13px;")

        btn_capture = QPushButton("截图识别")
        btn_capture.setFixedHeight(64)
        btn_capture.setStyleSheet(
            "QPushButton { font-size: 22px; font-weight: bold; color: white;"
            " background: #2f6fed; border-radius: 10px; }"
            "QPushButton:hover { background: #437ff0; }"
            "QPushButton:pressed { background: #275fcf; }"
        )
        btn_capture.clicked.connect(self.capture_requested.emit)

        btn_settings = QPushButton("设置…")
        btn_settings.setFixedHeight(40)
        btn_settings.clicked.connect(self.settings_requested.emit)

        btn_quit = QPushButton("退出")
        btn_quit.setFixedHeight(40)
        btn_quit.clicked.connect(self.quit_requested.emit)

        hint = QLabel("快捷键框选屏幕区域后, 自动识别出可翻译 / 搜索 / 复制的文字")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #999; font-size: 12px;")

        bottom = QHBoxLayout()
        bottom.addWidget(btn_settings)
        bottom.addWidget(btn_quit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.addWidget(title)
        layout.addWidget(self._hotkey_label)
        layout.addStretch()
        layout.addWidget(btn_capture)
        layout.addStretch()
        layout.addWidget(hint)
        layout.addStretch()
        layout.addLayout(bottom)

    def refresh_hotkey(self):
        hotkey = normalize(self._config.get("hotkey", "<ctrl>+<shift>+<f1>"))
        self._hotkey_label.setText(
            "全局快捷键:  " + hotkey.replace("<", "").replace(">", "").replace("+", " + ")
        )

    def closeEvent(self, event):
        event.ignore()
        self.hide()