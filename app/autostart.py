import os
import sys
import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "OCRTranslate"


def _command() -> str:
    exe = sys.executable
    if not getattr(sys, "frozen", False):
        # 开发模式: python.exe 是 venv 跳板, 会再拉起一个控制台 python,
        # 开机自启时闪黑框; 改用 pythonw.exe 无窗口解释器
        alt = exe.replace("python.exe", "pythonw.exe")
        if os.path.exists(alt):
            exe = alt
    return '"{}" "{}"'.format(exe, os.path.abspath(sys.argv[0]))


def enable() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _command())
        return True
    except OSError:
        return False


def disable() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except OSError:
        return False
