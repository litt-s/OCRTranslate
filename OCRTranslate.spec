# -*- mode: python ; coding: utf-8 -*-
# OCRTranslate PyInstaller 打包配置 (onedir)
import os
from PyInstaller.utils.hooks import collect_all, copy_metadata

USER = os.path.expanduser("~")
MODELS = os.path.join(USER, ".paddlex", "official_models")
ARGOS = os.path.join(USER, ".local", "share", "argos-translate", "packages")

datas = []
binaries = []
hiddenimports = []

# paddlex 依赖检查依赖 importlib.metadata, 必须把 dist-info 元数据一并打包
for meta_pkg in [
    "paddleocr", "paddlex", "paddlepaddle", "onnxruntime", "numpy",
    "opencv-contrib-python", "pillow", "shapely", "pyclipper", "python-bidi",
    "pypdfium2", "safetensors", "scipy", "scikit-learn", "tiktoken",
    "sentencepiece", "regex", "ftfy", "imagesize", "openpyxl", "lxml",
    "premailer", "latex2mathml", "beautifulsoup4", "einops", "Jinja2",
    "chardet", "colorlog", "filelock", "huggingface-hub", "packaging",
    "pandas", "prettytable", "py-cpuinfo", "pydantic", "PyYAML", "requests",
    "ruamel.yaml", "typing-extensions", "ujson", "tokenizers",
]:
    try:
        datas += copy_metadata(meta_pkg)
    except Exception:
        pass

# 运行期按需 import 的包全部显式收集
for pkg in [
    "paddle", "paddleocr", "paddlex", "onnxruntime",
    "argostranslate", "ctranslate2", "minisbd", "sentencepiece", "sacremoses",
    "pyttsx3", "comtypes", "pynput", "cv2", "aiohttp", "httpx",
    "ujson", "ruamel.yaml", "colorlog", "prettytable", "chardet",
    "filelock", "huggingface_hub", "safetensors", "opt_einsum", "protobuf",
]:
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:
        print("collect_all failed for %s: %r" % (pkg, exc))

# 双 OpenMP 冲突: paddle 自带旧版 libiomp5md.dll (20190109, 缺 _kmpc_end_masked),
# 会遮蔽 ctranslate2 新版 (20250910), 导致 ctranslate2.dll 加载失败。剔除 paddle 的旧版。
# 注意: paddle 的 DLL 由 PyInstaller 自带 hook 注入, 只能等 Analysis 完成后统一过滤。

# 随包分发: OCR onnx 模型 (仅 onnx 版, 约 133MB) + Argos 离线翻译包 (约 165MB)
# korean_PP-OCRv5_mobile_rec_onnx: 韩语识别模型 (约 13MB), 让韩语也能离线识别。
for name in [
    "PP-OCRv6_medium_det_onnx",
    "PP-OCRv6_medium_rec_onnx",
    "korean_PP-OCRv5_mobile_rec_onnx",
]:
    src = os.path.join(MODELS, name)
    if os.path.isdir(src):
        datas.append((src, os.path.join("_seed", "models", name)))
for name in ["translate-en_zh-1_9", "translate-zh_en-1_9"]:
    src = os.path.join(ARGOS, name)
    if os.path.isdir(src):
        datas.append((src, os.path.join("_seed", "argos", name)))

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
a.binaries = [
    t for t in a.binaries
    if not (os.path.basename(t[0]) == "libiomp5md.dll" and "paddle" in str(t[0]).replace("/", "\\"))
]
# 把新版 libiomp5md.dll (ctranslate2 同款, 20250910) 放到 _internal 根目录:
# 静态依赖按 PATH 搜索, 根目录排在子目录前, libpaddle 与 ctranslate2 都会绑定它。
import shutil

_new_iomp = os.path.join(SPECPATH, ".venv", "Lib", "site-packages", "ctranslate2", "libiomp5md.dll")
a.binaries.append((os.path.join("libiomp5md.dll"), _new_iomp, "BINARY"))
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="OCRTranslate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/icon.ico",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="OCRTranslate",
)
