import ctypes
import ctypes.wintypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtGui import QGuiApplication

# Win32 常量
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
WM_HOTKEY = 0x0312
_HOTKEY_ID = 0x0CA1  # 应用内唯一标识

_MOD_MAP = {
    "ctrl": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "alt": MOD_ALT,
    "cmd": MOD_WIN,
    "win": MOD_WIN,
}

_VK_MAP = {
    "space": 0x20,
    "enter": 0x0D,
    "tab": 0x09,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "page_up": 0x21,
    "page_down": 0x22,
    "caps_lock": 0x14,
    "esc": 0x1B,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
}


def normalize(hotkey_str: str) -> str:
    """把 f1 / ctrl 等松散写法规范化为 pynput 风格 <f1> / <ctrl> 格式。"""
    parts = []
    for part in hotkey_str.split("+"):
        p = part.strip().lower()
        if len(p) > 1 and not (p.startswith("<") and p.endswith(">")):
            p = "<" + p + ">"
        parts.append(p)
    return "+".join(parts)


def _vk_for(name: str) -> int:
    if name in _VK_MAP:
        return _VK_MAP[name]
    if len(name) == 1 and name.isalnum():
        return ord(name.upper())
    if name.startswith("f") and name[1:].isdigit():
        n = int(name[1:])
        if 1 <= n <= 24:
            return 0x70 + n - 1
    return 0


def parse_combo(hotkey_str: str):
    """解析组合键为 (修饰键掩码, 虚拟键码), 无效返回 None。"""
    mods = 0
    vk = 0
    for part in normalize(hotkey_str).split("+"):
        name = part.strip("<>").lower()
        if name in _MOD_MAP:
            mods |= _MOD_MAP[name]
        elif vk == 0:
            vk = _vk_for(name)
            if vk == 0:
                return None
        else:
            return None
    if vk == 0:
        return None
    return mods, vk


class _HotkeyFilter(QAbstractNativeEventFilter):
    """接收 WM_HOTKEY 原生消息并转发给注册者。"""

    def __init__(self, owner):
        super().__init__()
        self._owner = owner

    def nativeEventFilter(self, event_type, message):
        if self._owner is None or event_type != b"windows_generic_MSG":
            return False, 0
        try:
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and int(msg.wParam) == _HOTKEY_ID:
                self._owner._dispatch()
                return True, 0
        except Exception:
            pass
        return False, 0


class GlobalHotkey(QObject):
    """全局快捷键, Windows 使用 RegisterHotKey (系统级, 不依赖键盘钩子)。

    需要关联一个 QWidget (热键注册到该窗口句柄, WM_HOTKEY 经 Qt 原生事件
    过滤器转成信号); 非 Windows 平台回退到 pynput 全局监听。
    """

    triggered = Signal()
    failed = Signal(str)

    def __init__(self, hotkey_str: str = "", widget=None, parent=None):
        super().__init__(parent)
        self._hotkey_str = normalize(hotkey_str)
        self._widget = widget
        self._registered = False
        self._filter = None
        self._pynput_listener = None

    @staticmethod
    def validate(hotkey_str: str) -> bool:
        if sys.platform == "win32":
            return parse_combo(hotkey_str) is not None
        try:
            from pynput import keyboard

            keyboard.HotKey.parse(normalize(hotkey_str))
            return True
        except (ValueError, AttributeError):
            return False

    @staticmethod
    def normalize(hotkey_str: str) -> str:
        return normalize(hotkey_str)

    def set_widget(self, widget):
        self._widget = widget

    def set_hotkey(self, hotkey_str: str):
        self.stop()
        self._hotkey_str = normalize(hotkey_str)
        self.start()

    def start(self):
        if self._registered:
            return
        if sys.platform == "win32":
            self._start_win32()
        else:
            self._start_pynput()

    def stop(self):
        if sys.platform == "win32":
            self._stop_win32()
        else:
            self._stop_pynput()

    def _start_win32(self):
        parsed = parse_combo(self._hotkey_str)
        if parsed is None:
            self.failed.emit("快捷键格式无效: " + self._hotkey_str)
            return
        if self._widget is None:
            self.failed.emit("未关联窗口, 无法注册快捷键")
            return
        hwnd = int(self._widget.winId())
        if not hwnd:
            self.failed.emit("窗口句柄无效, 无法注册快捷键")
            return
        mods, vk = parsed
        if not ctypes.windll.user32.RegisterHotKey(hwnd, _HOTKEY_ID, mods, vk):
            self.failed.emit(
                "快捷键注册失败, 可能被其他程序占用: " + self._hotkey_str
            )
            return
        if self._filter is None:
            self._filter = _HotkeyFilter(self)
            QGuiApplication.instance().installNativeEventFilter(self._filter)
        self._registered = True

    def _stop_win32(self):
        if self._registered:
            if self._widget is not None:
                hwnd = int(self._widget.winId())
                if hwnd:
                    ctypes.windll.user32.UnregisterHotKey(hwnd, _HOTKEY_ID)
            self._registered = False

    def _start_pynput(self):
        from pynput import keyboard

        if not GlobalHotkey.validate(self._hotkey_str):
            return
        self._pynput_listener = keyboard.GlobalHotKeys(
            {self._hotkey_str: self._dispatch}
        )
        self._pynput_listener.daemon = True
        self._pynput_listener.start()

    def _stop_pynput(self):
        if self._pynput_listener is not None:
            self._pynput_listener.stop()
            self._pynput_listener = None

    def _dispatch(self):
        self.triggered.emit()
