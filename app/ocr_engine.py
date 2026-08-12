import threading

import numpy as np
from PySide6.QtGui import QImage

from app.config import OCR_LANG_REQUIRES_DOWNLOAD


def qimage_to_numpy(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    width, height = image.width(), image.height()
    bpl = image.bytesPerLine()
    buf = bytes(image.bits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape((height, bpl))
    return arr[:, : width * 3].reshape((height, width, 3)).copy()


class OCREngine:
    """PaddleOCR 本地离线识别引擎, 懒加载 + 线程安全。"""

    def __init__(self, config):
        self._config = config
        self._ocr = None
        self._is_v3 = False
        self._lang = None
        self._lock = threading.Lock()

    def _load(self):
        lang = self._config.get("ocr_lang", "ch")
        with self._lock:
            if self._ocr is not None and lang == self._lang:
                return
            from paddleocr import PaddleOCR
            import paddleocr as paddleocr_module

            version = getattr(paddleocr_module, "__version__", "") or getattr(
                paddleocr_module, "VERSION", ""
            )
            self._ocr = None
            try:
                if version.startswith("3"):
                    # onnxruntime 引擎: CPU 推理约 8 倍于默认 paddle 引擎
                    # (默认 enable_mkldnn=True 在本机 paddle 上会崩溃, 且 mkldnn 关闭后极慢)
                    kwargs = dict(
                        lang=lang,
                        use_doc_orientation_classify=False,
                        use_doc_unwarping=False,
                        use_textline_orientation=False,
                        engine="onnxruntime",
                    )
                    if lang in OCR_LANG_REQUIRES_DOWNLOAD:
                        # 韩/俄/阿/印地/泰等语言: 用语言专属识别模型 (PP-OCRv5,
                        # 已随包内置或首次联网下载) + 内置 PP-OCRv6 多语言检测
                        # (检测框不区分语言)。避免下载较大的 PP-OCRv5_server_det。
                        try:
                            _det, _rec = PaddleOCR._get_ocr_model_names(None, lang, None)
                            if _rec:
                                kwargs["text_detection_model_name"] = "PP-OCRv6_medium_det"
                                kwargs["text_recognition_model_name"] = _rec
                        except Exception:
                            pass  # 解析失败则退回 PaddleOCR 默认行为
                    self._ocr = PaddleOCR(**kwargs)
                    self._is_v3 = True
                else:
                    self._ocr = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)
                    self._is_v3 = False
            except Exception as exc:
                self._ocr = None
                if lang in OCR_LANG_REQUIRES_DOWNLOAD:
                    # 独立模型 (PP-OCRv5) 按需加载: 首次使用需联网下载, 离线会失败
                    raise RuntimeError(
                        "识别语言「%s」的专用模型未安装且无法联网下载"
                        "(首次使用该语言需联网)。详情: %s" % (lang, exc)
                    ) from exc
                raise
            self._lang = lang

    def warmup(self):
        """后台预热: 仅加载模型 (含首次 ONNX 导出), 不进行推理。"""
        try:
            self._load()
        except Exception as exc:
            print("[OCRTranslate] OCR 预热失败:", exc, flush=True)

    def recognize(self, image: QImage) -> str:
        """在工作线程中调用, 返回按行拼接的识别文本。"""
        self._load()
        array = qimage_to_numpy(image)
        with self._lock:
            if self._is_v3:
                results = self._ocr.predict(array)
                lines = []
                for doc in results:
                    for key in ("rec_texts", "texts"):
                        if key in doc:
                            lines.extend(doc[key])
                            break
                return "\n".join(lines)
            results = self._ocr.ocr(array, cls=True)
            lines = [line[1][0] for line in (results[0] or [])]
            return "\n".join(lines)
