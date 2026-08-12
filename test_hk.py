import sys, time, ctypes
sys.path.insert(0, "D:/OCRTranslate")
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QTimer

from app.hotkey import GlobalHotkey

LOG = open("test_hk.log", "w", encoding="utf-8")
def log(*a):
    print(*a, file=LOG, flush=True)

app = QApplication(sys.argv)

w = QWidget()
w.setAttribute(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.WidgetAttribute.WA_NativeWindow, True)
w.winId()
hwnd = int(w.winId())
log("hwnd:", hwnd)

hk = GlobalHotkey("<ctrl>+<shift>+<f1>", widget=w)
hk.triggered.connect(lambda: log("  >>> TRIGGERED!"))
hk.failed.connect(lambda m: log("  >>> FAILED:", m))

user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]
class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ki", KEYBDINPUT)]

def send_key(vk, up=False):
    inp = INPUT(INPUT_KEYBOARD, KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, None))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

def combo_press(keys):
    for vk in keys: send_key(vk); time.sleep(0.05)
    for vk in reversed(keys): send_key(vk, True); time.sleep(0.05)
    time.sleep(0.3)

CTRL, SHIFT, F1, F9 = 0x11, 0x10, 0x70, 0x78

def run():
    hk.start()
    log("registered:", hk._registered)
    combo_press([CTRL, SHIFT, F1])
    log("step1: inject ctrl+shift+f1 (should trigger above)")
    combo_press([CTRL, SHIFT, F9])
    log("step2: inject ctrl+shift+f9 (should NOT trigger)")
    hk.stop()
    combo_press([CTRL, SHIFT, F1])
    log("step3: after stop, inject again (should NOT trigger)")
    hk.set_hotkey("<ctrl>+<shift>+<f9>")
    log("step4: re-registered f9:", hk._registered)
    combo_press([CTRL, SHIFT, F9])
    log("step5: inject new combo (should trigger)")
    # 占用冲突: 另一实例注册相同组合
    w2 = QWidget(); w2.winId()
    hk2 = GlobalHotkey("<ctrl>+<shift>+<f9>", widget=w2)
    hk2.failed.connect(lambda m: log("  conflict detected:", m))
    hk2.start()
    log("step6: duplicate registration registered=%s" % hk2._registered)
    app.quit()

QTimer.singleShot(400, run)
QTimer.singleShot(12000, app.quit)
sys.exit(app.exec())
LOG.close()
