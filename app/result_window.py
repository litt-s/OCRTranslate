import threading

import pyttsx3
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from app import providers


class _TranslateBridge(QObject):
    done = Signal(str)


class ResultWindow(QDialog):
    """显示 OCR 原文与翻译结果的窗口, 打开后自动开始翻译。"""

    def __init__(self, ocr_text: str, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("翻译结果")
        self.resize(680, 520)
        self._config = config

        self._orig = QTextEdit()
        self._orig.setReadOnly(True)
        self._orig.setPlainText(ocr_text)

        self._trans = QTextEdit()
        self._trans.setReadOnly(True)

        self._hint = QLabel("原文")
        self._hint2 = QLabel("译文")

        btn_copy_orig = QPushButton("复制原文")
        btn_copy_trans = QPushButton("复制译文")
        btn_search = QPushButton("在浏览器搜索")
        btn_speak = QPushButton("朗读译文")
        btn_close = QPushButton("关闭")
        btn_copy_orig.clicked.connect(lambda: self._copy(self._orig))
        btn_copy_trans.clicked.connect(lambda: self._copy(self._trans))
        btn_search.clicked.connect(self._search)
        btn_speak.clicked.connect(self._speak)
        btn_close.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(btn_copy_orig)
        buttons.addWidget(btn_copy_trans)
        buttons.addWidget(btn_search)
        buttons.addWidget(btn_speak)
        buttons.addStretch()
        buttons.addWidget(btn_close)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addWidget(self._orig, 3)
        layout.addWidget(self._hint2)
        layout.addWidget(self._trans, 3)
        layout.addLayout(buttons)

        self._bridge = _TranslateBridge()
        self._bridge.done.connect(self._on_done)
        self._thread = None
        self._start_translate(ocr_text)

    def _start_translate(self, text: str):
        self._trans.setPlainText("翻译中…")
        self._thread = threading.Thread(target=lambda: self._do_translate(text), daemon=True)
        self._thread.start()

    def _do_translate(self, text: str):
        try:
            result = providers.translate(text, self._config)
            self._bridge.done.emit(result)
        except Exception as exc:
            self._bridge.done.emit("翻译失败: " + str(exc))

    def _on_done(self, result: str):
        self._trans.setPlainText(result)

    def _copy(self, edit: QTextEdit):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(edit.toPlainText())
        edit.setToolTip("已复制")

    def _search(self):
        providers.open_search(self._orig.toPlainText().strip(),
                              self._config.get("search_engine", "bing"))

    def _speak(self):
        text = self._trans.toPlainText()
        if not text or text.startswith("翻译"):
            return

        def worker():
            try:
                engine = pyttsx3.init("sapi5")
                for voice in engine.getProperty("voices"):
                    if "zh" in str(voice.id).lower() or "chinese" in str(voice.name).lower():
                        engine.setProperty("voice", voice.id)
                        break
                engine.setProperty("rate", 170)
                engine.say(text)
                engine.runAndWait()
            except Exception as exc:
                print("朗读失败:", exc)

        threading.Thread(target=worker, daemon=True).start()

    def closeEvent(self, event: QCloseEvent):
        super().closeEvent(event)
