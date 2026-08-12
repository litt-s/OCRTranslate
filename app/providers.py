import re
import urllib.parse
import webbrowser

import requests

SEARCH_URLS = {
    "bing": "https://www.bing.com/search?q={}",
    "google": "https://www.google.com/search?q={}",
    "baidu": "https://www.baidu.com/s?wd={}",
}

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _json_of(resp, name: str):
    """解析 JSON, 失败时给出可读的错误而不是裸 JSONDecodeError。"""
    try:
        return resp.json()
    except ValueError:
        body = "".join(resp.text[:150].splitlines())
        raise RuntimeError(
            "%s 接口返回内容不是 JSON (HTTP %s): %r, 可能被风控或网络拦截"
            % (name, resp.status_code, body)
        )


def _mymemory(text: str, target: str = "zh-CN") -> str:
    """MyMemory 免费公共翻译 API (无需注册, 有日限额, 作为兜底)。"""
    resp = requests.get(
        "https://api.mymemory.translated.net/get",
        params={"q": text, "langpair": "auto|" + target},
        timeout=12,
        headers={"User-Agent": UA},
    )
    resp.raise_for_status()
    data = _json_of(resp, "MyMemory")
    if data.get("responseStatus") != 200:
        raise RuntimeError(
            "MyMemory 返回异常: " + str(data.get("responseDetails", ""))[:200]
        )
    result = data["responseData"]["translatedText"].strip()
    if not result:
        raise RuntimeError("MyMemory 返回空结果")
    return result


def _openai_chat(
    text: str,
    target: str,
    base_url: str,
    api_key: str,
    model: str,
    timeout: int = 90,
    name: str = "LLM",
) -> str:
    """调用用户自定义的 OpenAI 兼容翻译接口。"""
    base_url = (base_url or "").rstrip("/")
    if not base_url:
        raise RuntimeError("%s 未配置接口地址" % name)
    if not api_key:
        raise RuntimeError("%s 未配置 API Key" % name)
    # target 已由 resolve_target 解析成可读语言名 (如 "Japanese"/"简体中文"), 直接用于提示词
    target_name = target or "简体中文"

    resp = requests.post(
        base_url + "/chat/completions",
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a professional translator. Translate the user's text into "
                        + target_name
                        + ". Output ONLY the translation without any explanation."
                    ),
                },
                {"role": "user", "content": text},
            ],
            "temperature": 0.3,
            "stream": False,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    data = _json_of(resp, name)
    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("%s 返回格式异常: %s" % (name, str(data)[:300]))


def _custom(text: str, config, name: str, target_name: str = None) -> str:
    """调用用户在设置中录入的自定义翻译接口 (OpenAI 兼容)。"""
    if target_name is None:
        target_name = resolve_target(config.get("target_lang", "zh-CN"))["llm"]
    for eng in config.get("custom_engines", []) or []:
        if eng.get("name") == name:
            return _openai_chat(
                text,
                target_name,
                eng.get("base_url", ""),
                eng.get("api_key", ""),
                eng.get("model", ""),
                name=name,
            )
    raise RuntimeError("自定义接口「%s」不存在, 请重新设置" % name)


# ---------------------------------------------------------------- Argos 离线翻译
# 开源离线翻译引擎 (MIT, OpenNMT + CTranslate2), 模型下载一次后完全离线可用。
# 默认切句器 (stanza) 需要从 huggingface.co 下载模型(国内不通),
# 这里打补丁换成纯本地正则切句器, 不再需要任何外部下载。
_ARGOS_TRANSLATORS = {}
_ARGOS_PATCHED = False
_ARGOS_INDEX_UPDATED = False

_ARGOS_LANG_CODES = {
    "ch": "zh",
    "zh": "zh",
    "chinese_cht": "zht",
    "en": "en",
    "japan": "ja",
    "ja": "ja",
    "korean": "ko",
    "ko": "ko",
}


def _patch_argos_sentencizer():
    global _ARGOS_PATCHED
    if _ARGOS_PATCHED:
        return
    import argostranslate.translate as att
    from argostranslate import sbd as argos_sbd

    class _NaiveSentencizer(argos_sbd.ISentenceBoundaryDetectionModel):
        """本地切句: 按换行和常见句末标点切分, 不联网。"""

        def __init__(self, pkg):
            self.pkg = pkg

        def split_sentences(self, text: str) -> list:
            chunks = re.split(r"([\n。！？!?；;])", text)
            out = []
            for chunk in chunks:
                chunk = chunk.strip()
                if chunk and chunk not in ("。", "！", "？", "!", "?", "；", ";"):
                    out.append(chunk)
            return out or [text.strip()]

    _orig_init = att.PackageTranslation.__init__

    def _patched_init(self, from_lang, to_lang, pkg):
        self.from_lang = from_lang
        self.to_lang = to_lang
        self.pkg = pkg
        self.translator = None
        self.sentencizer = _NaiveSentencizer(pkg)

    att.PackageTranslation.__init__ = _patched_init
    _ARGOS_PATCHED = True


def _detect_source_code(text: str) -> str:
    """按字符分布检测源语言: 韩文/假名/汉字/拉丁字母。"""
    hangul = kana = cjk = latin = 0
    for ch in text:
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7A3:
            hangul += 1
        elif 0x3040 <= o <= 0x30FF:
            kana += 1
        elif 0x4E00 <= o <= 0x9FFF:
            cjk += 1
        elif ch.isascii():
            latin += 1
    letters = hangul + kana + cjk + latin
    if letters == 0:
        return "en"
    if hangul / letters > 0.2:
        return "ko"
    if kana / letters > 0.2:
        return "ja"
    if cjk / letters > 0.5:
        return "zh"
    return "en"


# ---------------------------------------------------------------- 目标语言
# 目标语言注册表: (UI code, 显示名, argos 目标码, LLM 语言名, MyMemory 语言码)
# argos 只有装了对应语言对模型才能离线翻; AI/在线接口任意语言都行。
TARGET_LANGUAGES = [
    ("zh-CN", "简体中文", "zh", "简体中文", "zh-CN"),
    ("zh-TW", "繁體中文", "zht", "繁體中文", "zh-TW"),
    ("en", "English", "en", "English", "en-US"),
    ("ja", "日本語", "ja", "Japanese", "ja"),
    ("ko", "한국어", "ko", "Korean", "ko"),
    ("fr", "Français", "fr", "French", "fr-FR"),
    ("de", "Deutsch", "de", "German", "de-DE"),
    ("es", "Español", "es", "Spanish", "es-ES"),
    ("pt", "Português", "pt", "Portuguese", "pt-PT"),
    ("ru", "Русский", "ru", "Russian", "ru-RU"),
    ("it", "Italiano", "it", "Italian", "it-IT"),
    ("ar", "العربية", "ar", "Arabic", "ar"),
]

# 常见中文语言名 / 旧 argos 简码 → 规范码, 兼容手输或旧配置
_TARGET_ALIASES = {
    "zh": "zh-CN", "中文": "zh-CN", "汉语": "zh-CN", "简中": "zh-CN",
    "chinese_cht": "zh-TW", "zht": "zh-TW", "繁体中文": "zh-TW", "繁中": "zh-TW",
    "英文": "en", "英语": "en",
    "japan": "ja", "日文": "ja", "日语": "ja",
    "korean": "ko", "韩文": "ko", "韩语": "ko",
    "法语": "fr", "德语": "de", "德文": "de", "俄语": "ru",
    "西班牙语": "es", "西语": "es", "葡萄牙语": "pt", "意大利语": "it",
    "阿拉伯语": "ar",
}


def resolve_target(target: str) -> dict:
    """把设置里的目标语言 (规范码/中文名/任意文本) 解析成结构化信息。

    返回 {code, name, argos, llm, mymemory}; argos 为 None 表示离线模型
    没有该语言, 需要走 AI/在线接口。绝不静默翻译成别的语言。
    """
    raw = (target or "").strip() or "zh-CN"
    key = raw.lower()
    code = None
    if key in _TARGET_ALIASES:
        code = _TARGET_ALIASES[key]
    else:
        for item in TARGET_LANGUAGES:
            if key == item[0].lower() or key == item[1].lower():
                code = item[0]
                break
    if code is None:
        return {"code": raw, "name": raw, "argos": None, "llm": raw, "mymemory": raw}
    for item in TARGET_LANGUAGES:
        if item[0] == code:
            return {
                "code": item[0], "name": item[1], "argos": item[2],
                "llm": item[3], "mymemory": item[4],
            }
    return {"code": raw, "name": raw, "argos": None, "llm": raw, "mymemory": raw}


import contextlib


@contextlib.contextmanager
def _socket_timeout(timeout: float):
    """临时给整个进程设置 socket 默认超时, 退出时恢复。"""
    import socket

    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        yield
    finally:
        socket.setdefaulttimeout(old)


def _refresh_package_index(timeout: float = 8.0):
    """刷新 argos 远程包索引, 带硬超时。

    原版 update_package_index 用无 timeout 的 urlopen, 网络不通时会一直
    阻塞, 让翻译窗口卡在“翻译中…”直到系统级 TCP 超时。这里用 socket
    默认超时兜底, 失败/超时静默跳过 (本地已装模型不受影响)。
    """
    global _ARGOS_INDEX_UPDATED
    if _ARGOS_INDEX_UPDATED:
        return
    _ARGOS_INDEX_UPDATED = True
    import argostranslate.package as atp

    with _socket_timeout(timeout):
        try:
            atp.update_package_index()
        except Exception:
            pass  # 离线时跳过远程索引, 已安装包仍可用


def _get_argos_translator(
    from_code: str, to_code: str, allow_download: bool = True
):
    key = from_code + "->" + to_code
    if key in _ARGOS_TRANSLATORS:
        return _ARGOS_TRANSLATORS[key]
    import argostranslate.package as atp
    import argostranslate.translate as att

    # 先查本地已装模型: 已装则完全不需要联网 (避免首次翻译被远程索引卡死)。
    installed = {(p.from_code, p.to_code) for p in atp.get_installed_packages()}
    if (from_code, to_code) not in installed:
        if not allow_download:
            raise RuntimeError(
                "离线模型没有 %s→%s 语言对。可在 设置→离线翻译模型 中安装, 或改用 AI/在线引擎。"
                % (from_code, to_code)
            )
        _refresh_package_index()
        # argostranslate 的 get_available_packages 在索引文件缺失时会对
        # update_package_index 无限递归; 联网失败又没索引时先明确报错, 避免卡死。
        if not atp.settings.local_package_index.exists():
            raise RuntimeError(
                "离线模型没有 %s→%s 语言对, 且无法联网获取模型列表。"
                "可在 设置→离线翻译模型 中手动安装模型文件。" % (from_code, to_code)
            )
        candidates = [
            p
            for p in atp.get_available_packages()
            if p.from_code == from_code and p.to_code == to_code
        ]
        if not candidates:
            raise RuntimeError(
                "离线模型仓库没有 %s→%s 模型(目前仅提供中英互译), 可换用其他翻译引擎"
                % (from_code, to_code)
            )
        with _socket_timeout(8.0):
            path = candidates[0].download()
        atp.install_from_path(path)
    translator = att.get_translation_from_codes(from_code, to_code)
    _ARGOS_TRANSLATORS[key] = translator
    return translator


def _argos_to(text: str, config, target_meta: dict, allow_download: bool = True) -> str:
    """离线翻译到目标语言; 目标语言离线不支持/无模型时给出清晰错误。"""
    _patch_argos_sentencizer()
    to_code = target_meta["argos"]
    if not to_code:
        raise RuntimeError(
            "离线模型不支持目标语言「%s」。可在 设置→离线翻译模型 安装对应模型, "
            "或把翻译引擎改为「自动选择」/自定义 AI 接口。" % target_meta["name"]
        )
    from_code = _detect_source_code(text)
    if from_code == to_code:
        return text
    translator = _get_argos_translator(from_code, to_code, allow_download=allow_download)
    result = translator.translate(text).strip()
    if not result:
        raise RuntimeError("离线翻译返回空结果")
    return result


# ---------------------------------------------------------------- 离线模型管理 (设置页用)


def argos_language_pairs() -> list:
    """已安装的 Argos 离线翻译语言对: [(from_code, from_name, to_code, to_name), ...]。"""
    import argostranslate.package as atp

    return [
        (p.from_code, p.from_name, p.to_code, p.to_name)
        for p in atp.get_installed_packages()
    ]


def install_argos_package(path: str) -> tuple:
    """从本地 .argosmodel 文件安装离线模型包, 返回新装语言对 (from_code, to_code)。

    用户在别处拿到模型文件后手动导入, 即可对该语言对完全离线翻译,
    无需依赖联网下载 argos 仓库。
    """
    import json
    import zipfile

    import argostranslate.package as atp

    _patch_argos_sentencizer()

    if not zipfile.is_zipfile(path):
        raise RuntimeError("不是有效的 Argos 模型文件 (需为 .argosmodel 压缩包)")
    with zipfile.ZipFile(path) as zf:
        # 真实 .argosmodel 顶层带包名目录 (如 translate-en_zh-1_9/),
        # 在任意层级找 metadata.json 以兼容不同来源的文件。
        meta_name = next(
            (n for n in zf.namelist() if n.endswith("metadata.json")), None
        )
        if not meta_name:
            raise RuntimeError("模型包缺少 metadata.json, 不是有效的 .argosmodel")
        with zf.open(meta_name) as f:
            meta = json.loads(f.read().decode("utf-8"))
    from_code = str(meta.get("from_code", ""))
    to_code = str(meta.get("to_code", ""))
    if not from_code or not to_code:
        raise RuntimeError("模型包缺少语言信息 (metadata.json 不完整)")

    atp.install_from_path(path)
    _ARGOS_TRANSLATORS.clear()  # 丢弃已加载的翻译器, 使新包立即可用

    installed = {(p.from_code, p.to_code) for p in atp.get_installed_packages()}
    if (from_code, to_code) not in installed:
        raise RuntimeError(
            "安装完成但未找到 %s→%s 语言对, 请确认文件完整" % (from_code, to_code)
        )
    return from_code, to_code


def uninstall_argos_package(from_code: str, to_code: str) -> None:
    """卸载指定语言对的离线模型包。"""
    import argostranslate.package as atp

    for p in atp.get_installed_packages():
        if p.from_code == from_code and p.to_code == to_code:
            atp.uninstall(p)
            _ARGOS_TRANSLATORS.clear()
            return
    raise RuntimeError("未找到已安装的 %s→%s 模型" % (from_code, to_code))


# ---------------------------------------------------------------- 统一入口


def translate(text: str, config) -> str:
    """按配置的引擎翻译, 目标语言对不上本地模型时自动降级。

    引擎:
      custom:XX  — 指定 AI 接口 (任何语言都能翻, 直接用它)
      argos      — 只用离线 (目标语言离线不支持/没装模型时明确报错)
      auto(默认) — 离线(仅当本地有该语言对模型) → 已配置的 AI → 在线 MyMemory
    """
    engine = config.get("translate_engine", "auto")
    if engine == "llm":
        engine = "auto"
    target_meta = resolve_target(config.get("target_lang", "zh-CN"))

    if isinstance(engine, str) and engine.startswith("custom:"):
        return _custom(text, config, engine[len("custom:"):], target_meta["llm"])

    if engine == "argos":
        return _argos_to(text, config, target_meta, allow_download=True)

    if engine != "auto":
        raise RuntimeError("未知翻译引擎: " + str(engine))

    errors = []
    # 1) 离线优先: 仅当目标语言有 argos 码, 且本地已装对应语言对
    if target_meta["argos"]:
        try:
            return _argos_to(text, config, target_meta, allow_download=False)
        except Exception as exc:
            errors.append("Argos离线: " + str(exc))
    # 2) 已配置的自定义 AI 接口 (任何语言都能翻)
    customs = config.get("custom_engines", []) or []
    if customs:
        name = str(customs[0].get("name", "")).strip()
        if name:
            try:
                return _custom(text, config, name, target_meta["llm"])
            except Exception as exc:
                errors.append("自定义AI: " + str(exc))
    # 3) 在线 MyMemory 兜底
    try:
        return _mymemory(text, target_meta["mymemory"])
    except Exception as exc:
        errors.append("MyMemory: " + str(exc))

    raise RuntimeError(
        "所有翻译方式均失败: " + "; ".join(errors[:4])
        + "。建议在 设置 → 翻译引擎 中添加自定义 AI 接口。"
    )


def open_search(text: str, engine: str = "bing"):
    url = SEARCH_URLS.get(engine, SEARCH_URLS["bing"]).format(urllib.parse.quote(text))
    webbrowser.open(url)
