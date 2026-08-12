import os
import shutil
import sys
import threading
import time

if sys.platform == "win32":
    # GUI 程序里 subprocess 默认会给控制台子进程弹出可见黑框。
    # paddle 导入时用 `where` 探测 ccache/nvcc/hipcc (extension_utils.py) 就会一闪而过。
    # 全局给 Popen 默认加 CREATE_NO_WINDOW, 隐藏所有此类探测/工具进程的控制台窗口。
    # 若调用方已显式设置 CREATE_NEW_CONSOLE / DETACHED_PROCESS / CREATE_NO_WINDOW 则不干预。
    import subprocess as _subprocess

    _CREATE_NO_WINDOW = 0x08000000
    _KEEP_CONSOLE_FLAGS = _CREATE_NO_WINDOW | 0x00000010 | 0x00000008  # | CREATE_NEW_CONSOLE | DETACHED_PROCESS
    _orig_popen_init = _subprocess.Popen.__init__

    def _popen_hide_console(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        if not (flags & _KEEP_CONSOLE_FLAGS):
            kwargs["creationflags"] = flags | _CREATE_NO_WINDOW
        return _orig_popen_init(self, *args, **kwargs)

    _subprocess.Popen.__init__ = _popen_hide_console

from PySide6.QtCore import QDir, QLockFile, QObject, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QSystemTrayIcon

from app.config import Config
from app.hotkey import GlobalHotkey
from app import menu as action_menu
from app.main_window import MainWindow
from app.ocr_engine import OCREngine
from app.overlay import RegionSelector, Toast
from app.result_window import ResultWindow
from app.settings_dialog import SettingsDialog
from app.tray import TrayIcon, make_icon


class _Bridge(QObject):
    ocr_done = Signal(str, QImage)
    ocr_failed = Signal(str)


class Main:
    def __init__(self):
        self.config = Config()
        self.ocr = OCREngine(self.config)
        self.bridge = _Bridge()
        self.bridge.ocr_done.connect(self._on_ocr_done)
        self.bridge.ocr_failed.connect(self._on_ocr_failed)

        self._overlay = None
        self._toast = None
        self._capturing = False
        self._ocr_thread = None

        self.hotkey = GlobalHotkey(self.config.get("hotkey"))
        self.hotkey.triggered.connect(self.start_capture)
        self.hotkey.failed.connect(self._hotkey_failed)

        self.window = MainWindow(self.config)
        self.window.capture_requested.connect(self.start_capture)
        self.window.settings_requested.connect(self.open_settings)
        self.window.quit_requested.connect(QApplication.instance().quit)
        # 启动时不显示主窗口 (托盘常驻, 双击托盘/快捷键时再显示), 避免黑色窗口闪烁

        self.hotkey.set_widget(self.window)

        self.tray = TrayIcon(self.config)
        self.tray.capture_requested.connect(self.start_capture)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.show_window_requested.connect(self.show_window)
        self.tray.quit_requested.connect(QApplication.instance().quit)
        self.tray.show()

        self.hotkey.start()
        print("[OCRTranslate] 已启动, 快捷键: " + self.config.get("hotkey"), flush=True)
        threading.Thread(target=self._warm_ocr, daemon=True).start()
        self.tray.showMessage(
            "OCR 翻译助手",
            "已启动。按 " + self.config.get("hotkey") + " 截图识别, 或双击托盘图标。",
            QSystemTrayIcon.MessageIcon.Information,
            5000,
        )

    def show_window(self):
        self.window.refresh_hotkey()
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def start_capture(self):
        if self._capturing:
            return
        self._capturing = True
        try:
            snapshot = QGuiApplication.primaryScreen().grabWindow(0)
            desktop = QRect()
            for screen in QGuiApplication.screens():
                desktop = desktop.united(screen.geometry())
            self._overlay = RegionSelector(snapshot, desktop)
            self._overlay.region_selected.connect(self._on_region_selected)
            self._overlay.cancelled.connect(self._on_capture_cancelled)
            self._overlay.show()
        except Exception as exc:
            self._capturing = False
            import traceback

            traceback.print_exc()
            self._toast_short("截图失败: " + str(exc)[:80], 4000)

    def _warm_ocr(self):
        """启动即后台预加载 OCR 模型 (首次含 ONNX 导出), 让截图识别跳过加载时间。"""
        try:
            time.sleep(0.5)  # 让托盘/主窗口先显示, 随后立刻预加载
            self.ocr.warmup()
        except Exception as exc:
            print("[OCRTranslate] OCR 预热失败:", exc, flush=True)

    def _on_region_selected(self, image: QImage):
        self._overlay = None
        self._capturing = False
        QApplication.clipboard().setImage(image)
        self._show_toast("已复制图片, 正在识别…")
        self._ocr_thread = threading.Thread(target=lambda: self._run_ocr(image), daemon=True)
        self._ocr_thread.start()
        action_menu.show_action_menu(None, image, self)

    def _on_capture_cancelled(self):
        self._overlay = None
        self._capturing = False

    def _run_ocr(self, image: QImage):
        try:
            text = self.ocr.recognize(image)
            self.bridge.ocr_done.emit(text, image)
        except Exception as exc:
            self.bridge.ocr_failed.emit(str(exc))

    def _on_ocr_done(self, text: str, image: QImage):
        self._hide_toast()
        if action_menu.update_ocr_text(text):
            if not text.strip():
                self._toast_short("未识别到文字", 2500)
        elif not text.strip():
            self._toast_short("未识别到文字", 2500)

    def _on_ocr_failed(self, message: str):
        self._hide_toast()
        self._toast_short("识别失败: " + message[:80], 5000)

    def _show_toast(self, text: str):
        self._hide_toast()
        self._toast = Toast(text, 100000)
        self._toast.show_near()

    def _hide_toast(self):
        if self._toast is not None:
            self._toast.close()
            self._toast = None

    def _toast_short(self, text: str, ms: int = 3000):
        toast = Toast(text, ms)
        toast.show_near()

    def _hotkey_failed(self, message: str):
        self._toast_short(message, 5000)

    def open_settings(self):
        dialog = SettingsDialog(self.config)
        dialog.recording_started.connect(self.hotkey.stop)
        dialog.recording_finished.connect(self.hotkey.start)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.tray._sync_autostart_action()
                self.hotkey.set_hotkey(self.config.get("hotkey"))
                self.ocr._lang = None
                self.window.refresh_hotkey()
        finally:
            self.hotkey.start()


def setup_user_data():
    """打包运行时: 把随包分发的 OCR 模型与离线翻译包首次复制到用户目录,
    并设置环境变量 (须在导入 paddleocr / argostranslate 之前调用)。"""
    if not getattr(sys, "frozen", False):
        return
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    base = os.path.join(base, "OCRTranslate")
    exe_dir = os.path.dirname(sys.executable)
    seed_dir = next(
        (
            p
            for p in (os.path.join(exe_dir, "_seed"),
                      os.path.join(exe_dir, "_internal", "_seed"))
            if os.path.isdir(p)
        ),
        "",
    )

    pdx_dir = os.path.join(base, "paddlex")
    os.makedirs(pdx_dir, exist_ok=True)
    os.environ["PADDLE_PDX_CACHE_HOME"] = pdx_dir
    # 按需下载的 OCR 识别模型 (韩/俄/阿/印地/泰等, 非内置) 走国内 HuggingFace 镜像;
    # 跳过 paddlex 连通性检查 (直连 huggingface.co 在国内不通, 会误判为无可用源)。
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    seed = os.path.join(seed_dir, "models")
    target = os.path.join(pdx_dir, "official_models")
    if os.path.isdir(seed) and not os.path.isdir(target):
        try:
            shutil.copytree(seed, target)
        except OSError:
            pass

    argos_dir = os.path.join(base, "argos", "packages")
    os.makedirs(argos_dir, exist_ok=True)
    # argostranslate >=1.9 读 ARGOS_PACKAGES_DIR (旧变量 ARGOS_TRANSLATE_PACKAGE_DIR 已废弃不再生效)。
    # 不设对的话, 打包版会去 ~/.local/share/argos-translate/packages 找模型,
    # 新机器上找不到随包复制的种子包, 离线翻译会失败。两个都设, 兼容新旧版本。
    os.environ["ARGOS_PACKAGES_DIR"] = argos_dir
    os.environ["ARGOS_TRANSLATE_PACKAGE_DIR"] = argos_dir
    seed = os.path.join(seed_dir, "argos")
    if os.path.isdir(seed) and not os.listdir(argos_dir):
        try:
            for name in os.listdir(seed):
                src, dst = os.path.join(seed, name), os.path.join(argos_dir, name)
                if os.path.isdir(src) and not os.path.isdir(dst):
                    shutil.copytree(src, dst)
        except OSError:
            pass


def _run_selftest():
    """打包自检: 生成文字图片走一遍 OCR, 结果写入临时日志。"""
    import tempfile

    log = os.path.join(tempfile.gettempdir(), "OCRTranslate_selftest.log")
    try:
        from PySide6.QtGui import QColor, QFont, QImage, QPainter
        from PySide6.QtWidgets import QApplication

        app = QApplication([])
        img = QImage(600, 160, QImage.Format.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setPen(QColor("black"))
        p.setFont(QFont("Microsoft YaHei", 22))
        p.drawText(20, 60, "Hello World")
        p.drawText(20, 120, "OCR 测试")
        p.end()
        from app.config import Config
        from app.ocr_engine import OCREngine

        text = OCREngine(Config()).recognize(img)
        ok = "Hello" in text and "OCR" in text
        msg = "SELFTEST: %s | %r" % ("PASS" if ok else "FAIL", text[:60])
        try:
            from app.providers import _patch_argos_sentencizer
            import argostranslate.translate as att

            _patch_argos_sentencizer()
            tr = att.get_translation_from_codes("en", "zh")
            msg += "\nARGOS: %s" % tr.translate("hello world").strip()
        except Exception as exc:
            msg += "\nARGOS: SKIP (%r)" % (exc,)
    except Exception as exc:
        import traceback

        msg = "SELFTEST: ERROR | %r\n%s" % (exc, traceback.format_exc())
        ok = False
    with open(log, "w", encoding="utf-8") as f:
        f.write(msg)
    return 0 if ok else 1


def main():
    setup_user_data()
    if "--selftest" in sys.argv:
        return _run_selftest()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("OCRTranslate")
    app.setWindowIcon(make_icon())
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OCRTranslate.Translator.1")
    except Exception:
        pass

    def excepthook(exc_type, exc_value, exc_tb):
        import traceback

        traceback.print_exception(exc_type, exc_value, exc_tb)
        try:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(
                None, "OCR 翻译助手",
                "程序出现错误:\n" + str(exc_value) + "\n\n请复制错误信息反馈给开发者",
            )
        except Exception:
            pass

    sys.excepthook = excepthook

    lock = QLockFile(QDir.tempPath() + "/OCRTranslate.lock")
    if not lock.tryLock(100):
        # 已有实例在运行: 通知它显示主窗口, 本实例静默退出 (不弹任何对话框/黑框)
        try:
            import socket

            c = socket.create_connection(("127.0.0.1", 47512), timeout=0.2)
            c.close()
        except Exception:
            pass
        return 0

    main_obj = Main()
    app._main_ref = main_obj  # 防止 Main 被垃圾回收导致窗口/托盘/快捷键销毁

    # 收到二次启动请求时显示主窗口 (配合上面的静默退出)。
    # 用 stdlib socket + QSocketNotifier, 不用 PySide6.QtNetwork (轻量化时已被裁剪)
    try:
        import socket
        from PySide6.QtCore import QSocketNotifier

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 47512))
        srv.listen(4)

        def _on_second_launch():
            try:
                conn, _ = srv.accept()
                conn.close()
            except OSError:
                pass
            main_obj.show_window()

        app._wake_notifier = QSocketNotifier(srv.fileno(), QSocketNotifier.Type.Read)
        app._wake_notifier.activated.connect(_on_second_launch)
        app._wake_srv = srv
    except Exception:
        pass

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
