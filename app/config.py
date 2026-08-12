import json
import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if getattr(sys, "frozen", False):
    # 打包后 exe 位于只读目录, 配置写到用户目录
    _BASE = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    CONFIG_PATH = os.path.join(_BASE, "OCRTranslate", "config.json")
else:
    CONFIG_PATH = os.path.join(APP_DIR, "config.json")

DEFAULTS = {
    "hotkey": "<ctrl>+<shift>+<f1>",
    "ocr_lang": "ch",
    "translate_engine": "auto",
    "target_lang": "zh-CN",
    "llm": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "model": "deepseek-chat",
    },
    "search_engine": "bing",
    "auto_start": False,
    "custom_engines": [],
}

# 识别语言 (PaddleOCR lang 码 → 显示名)。
# 前 22 种走内置 PP-OCRv6 多语言模型, 离线即可用;
# 其余需要 PP-OCRv5 独立模型 (见 OCR_LANG_REQUIRES_DOWNLOAD), 首次使用才联网下载。
# 韩语模型 (korean_PP-OCRv5_mobile_rec_onnx) 已随包内置, 离线可用。
OCR_LANGS = {
    "ch": "中文(简体)",
    "chinese_cht": "中文(繁体)",
    "en": "英语",
    "japan": "日语",
    "fr": "法语",
    "de": "德语",
    "es": "西班牙语",
    "it": "意大利语",
    "pt": "葡萄牙语",
    "nl": "荷兰语",
    "vi": "越南语",
    "pl": "波兰语",
    "sv": "瑞典语",
    "tr": "土耳其语",
    "cs": "捷克语",
    "ro": "罗马尼亚语",
    "hu": "匈牙利语",
    "da": "丹麦语",
    "fi": "芬兰语",
    "id": "印尼语",
    "ms": "马来语",
    "no": "挪威语",
    "korean": "韩语",
    # --- 以下需要联网下载专用模型 (PP-OCRv5), 按需加载, 平时不占内存 ---
    "ru": "俄语",
    "uk": "乌克兰语",
    "ar": "阿拉伯语",
    "fa": "波斯语",
    "ur": "乌尔都语",
    "hi": "印地语",
    "th": "泰语",
    "el": "希腊语",
    "te": "泰卢固语",
    "ta": "泰米尔语",
    "ka": "格鲁吉亚语",
}

# 需要联网下载独立模型的识别语言 (首次使用才加载; 其余走内置多语言模型, 韩语已内置)
OCR_LANG_REQUIRES_DOWNLOAD = {
    "ru", "uk", "ar", "fa", "ur", "hi", "th", "el", "te", "ta", "ka",
}


class Config:
    def __init__(self, path: str = CONFIG_PATH):
        self._path = path
        self._data = json.loads(json.dumps(DEFAULTS))
        self.load()

    def load(self):
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for key, value in data.items():
                if key == "llm" and isinstance(value, dict):
                    self._data["llm"].update(value)
                else:
                    self._data[key] = value
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key: str, default=None):
        return self._data.get(key, default)

    def set(self, key: str, value):
        self._data[key] = value

    def llm(self) -> dict:
        return self._data.get("llm", {})
