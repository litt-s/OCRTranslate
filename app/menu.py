import threading

import pyttsx3
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QMenu

from app import providers
from app.pin_window import PinWindow
from app.result_window import ResultWindow

_REF = []
_current = None  # 当前打开菜单的状态 {"menu", "text", "text_actions", "status"}


def show_action_menu(ocr_text, image, main):
    """在鼠标位置弹出操作菜单。

    ocr_text=None 表示识别中: 立即弹出, 文字动作置灰, 识别完成后
    update_ocr_text() 自动启用, 无需等待识别结束。"""
    state = _build_menu(ocr_text, image, main)
    try:
        state["menu"].exec(QCursor.pos())
    finally:
        _current = None


def _build_menu(ocr_text, image, main) -> dict:
    """构建操作菜单 (翻译/搜索/复制/贴图/朗读), 返回状态字典。"""
    global _current
    state = {"text": ocr_text or "", "menu": None, "text_actions": [], "status": None}
    menu = QMenu()
    state["menu"] = menu

    if ocr_text is None:
        status = menu.addAction("正在识别…")
        status.setEnabled(False)
        menu.addSeparator()
        state["status"] = status

    act_translate = menu.addAction("翻译")
    act_search = menu.addAction("联网搜索")
    menu.addSeparator()
    act_copy = menu.addAction("复制文本")
    act_pin = menu.addAction("贴图")
    act_speak = menu.addAction("朗读")
    state["text_actions"] = [act_translate, act_search, act_copy, act_speak]

    has_text = bool(state["text"].strip())
    if ocr_text is None or not has_text:
        for act in state["text_actions"]:
            act.setEnabled(False)

    act_translate.triggered.connect(lambda: _translate(state["text"], main))
    act_search.triggered.connect(
        lambda: providers.open_search(
            state["text"].strip(), main.config.get("search_engine", "bing")
        )
    )
    act_copy.triggered.connect(lambda: QApplication.clipboard().setText(state["text"]))
    act_pin.triggered.connect(lambda: _pin_image(image))
    act_speak.triggered.connect(lambda: _speak(state["text"]))

    _current = state
    return state


def update_ocr_text(text: str) -> bool:
    """OCR 完成后更新当前打开的菜单; 返回菜单是否仍打开。"""
    st = _current
    if st is None or st["menu"] is None:
        return False
    st["text"] = text
    if st["status"] is not None:
        st["menu"].removeAction(st["status"])
        st["status"] = None
    if text.strip():
        for act in st["text_actions"]:
            act.setEnabled(True)
    return True


def _pin_image(image):
    window = PinWindow(image)
    _REF.append(window)
    window.show()
    window.raise_()
    window.activateWindow()


def _translate(text: str, main):
    window = ResultWindow(text, main.config)
    _REF.append(window)
    window.show()
    window.raise_()
    window.activateWindow()


def _speak(text: str):
    if not text.strip():
        return

    def worker():
        try:
            engine = pyttsx3.init("sapi5")
            voices = engine.getProperty("voices")
            for voice in voices:
                if "zh" in str(voice.id).lower() or "chinese" in str(voice.name).lower():
                    engine.setProperty("voice", voice.id)
                    break
            engine.setProperty("rate", 170)
            engine.say(text)
            engine.runAndWait()
        except Exception as exc:
            print("朗读失败:", exc)

    threading.Thread(target=worker, daemon=True).start()
