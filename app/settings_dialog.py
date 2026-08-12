from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import autostart, providers
from app.config import OCR_LANG_REQUIRES_DOWNLOAD, OCR_LANGS
from app.hotkey import GlobalHotkey

_MOD_KEYS = (
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Meta,
)

_QT_KEY_NAMES = {
    Qt.Key.Key_Space: "space",
    Qt.Key.Key_Return: "enter",
    Qt.Key.Key_Enter: "enter",
    Qt.Key.Key_Tab: "tab",
    Qt.Key.Key_Backspace: "backspace",
    Qt.Key.Key_Delete: "delete",
    Qt.Key.Key_Insert: "insert",
    Qt.Key.Key_Home: "home",
    Qt.Key.Key_End: "end",
    Qt.Key.Key_PageUp: "page_up",
    Qt.Key.Key_PageDown: "page_down",
    Qt.Key.Key_CapsLock: "caps_lock",
    Qt.Key.Key_Escape: "esc",
}


def qt_key_name(key: Qt.Key) -> str | None:
    """Qt 键码 → pynput 风格按键名 (None 表示无法作为快捷键主键)。"""
    name = _QT_KEY_NAMES.get(key)
    if name:
        return name
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F35:
        return "f" + str(key - Qt.Key.Key_F1 + 1)
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return chr(ord("0") + (key - Qt.Key.Key_0))
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return chr(ord("a") + (key - Qt.Key.Key_A))
    return None


class RecorderDialog(QDialog):
    """录制全局快捷键 (使用 Qt 原生按键事件, 无需全局钩子)。"""

    def __init__(self, current: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("录制快捷键")
        self.setModal(True)
        self._combo = ""
        self._locked = False

        self._label = QLabel("请按下新的快捷键组合")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setMinimumWidth(280)
        self._label.setStyleSheet("font-size: 18px; padding: 20px;")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        self._ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(buttons)

    def _reset(self):
        self._combo = ""
        self._locked = False
        self._update()

    def keyPressEvent(self, event):
        event.accept()
        if self._locked:
            if event.key() == Qt.Key.Key_Escape:
                self._reset()
            return
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self._reset()
            return
        if key in _MOD_KEYS or key == Qt.Key.Key_unknown:
            return
        name = qt_key_name(key)
        if name is None:
            return
        parts = []
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("<ctrl>")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("<shift>")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("<alt>")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("<cmd>")
        if name == "esc":
            self._reset()
            return
        parts.append("<" + name + ">" if len(name) > 1 else name)
        self._combo = "+".join(parts)
        self._locked = True
        self._update()

    def keyReleaseEvent(self, event):
        event.accept()

    def _update(self):
        if self._combo:
            hint = "\n(已记录, 松开按键后点击确定)" if self._locked else ""
            self._label.setText(self._combo + hint)
            self._ok.setEnabled(GlobalHotkey.validate(self._combo))
            self._ok.setText("确定")
        else:
            self._label.setText("请按下新的快捷键组合")
            self._ok.setEnabled(False)

    def get_hotkey(self) -> str:
        return self._combo


class CustomEngineDialog(QDialog):
    """新增/编辑一个自定义翻译接口 (OpenAI 兼容的翻译 API)。"""

    def __init__(self, name="", base_url="", api_key="", model="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("自定义接口")
        self._name_edit = QLineEdit(name)
        self._url_edit = QLineEdit(base_url)
        self._url_edit.setPlaceholderText("https://api.example.com/v1")
        self._key_edit = QLineEdit(api_key)
        self._key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._model_edit = QLineEdit(model)
        self._model_edit.setPlaceholderText("如 deepseek-chat / glm-4-plus / gpt-4o")

        form = QFormLayout()
        form.addRow("引擎名称:", self._name_edit)
        form.addRow("接口地址:", self._url_edit)
        form.addRow("API Key:", self._key_edit)
        form.addRow("模型:", self._model_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _on_accept(self):
        name = self._name_edit.text().strip()
        url = self._url_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "自定义接口", "请填写引擎名称")
            return
        if not url:
            QMessageBox.warning(self, "自定义接口", "请填写接口地址")
            return
        self._result = {
            "name": name,
            "base_url": url,
            "api_key": self._key_edit.text().strip(),
            "model": self._model_edit.text().strip(),
        }
        self.accept()


class CustomEngineManager(QDialog):
    """管理自定义翻译接口列表, 修改后立即保存到配置。"""

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("管理自定义接口")
        self._config = config
        self._engines = list(config.get("custom_engines", []) or [])

        self._list = QListWidget()
        self._refresh()

        btn_add = QPushButton("添加")
        btn_edit = QPushButton("编辑")
        btn_del = QPushButton("删除")
        btn_add.clicked.connect(self._add)
        btn_edit.clicked.connect(self._edit)
        btn_del.clicked.connect(self._delete)

        btns = QVBoxLayout()
        btns.addWidget(btn_add)
        btns.addWidget(btn_edit)
        btns.addWidget(btn_del)
        btns.addStretch()

        row = QHBoxLayout()
        row.addWidget(self._list, 1)
        row.addLayout(btns)

        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.clicked.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(close)

    def _refresh(self):
        self._list.clear()
        for eng in self._engines:
            self._list.addItem(str(eng.get("name", "(未命名)")))

    def _save(self):
        self._config.set("custom_engines", self._engines)
        self._config.save()

    def _selected_index(self) -> int:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._engines):
            return -1
        return row

    def _add(self):
        dialog = CustomEngineDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._engines.append(dialog._result)
            self._save()
            self._refresh()
            self._list.setCurrentRow(len(self._engines) - 1)

    def _edit(self):
        row = self._selected_index()
        if row < 0:
            return
        eng = self._engines[row]
        dialog = CustomEngineDialog(
            eng.get("name", ""),
            eng.get("base_url", ""),
            eng.get("api_key", ""),
            eng.get("model", ""),
            self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._engines[row] = dialog._result
            self._save()
            self._refresh()
            self._list.setCurrentRow(row)

    def _delete(self):
        row = self._selected_index()
        if row < 0:
            return
        name = self._engines[row].get("name", "")
        answer = QMessageBox.question(
            self, "删除自定义接口", "确定删除「%s」吗?" % name
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        del self._engines[row]
        self._save()
        self._refresh()


class ArgosModelManager(QDialog):
    """管理 Argos 离线翻译模型包: 从本地 .argosmodel 文件安装 / 卸载。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("管理离线翻译模型")
        self.resize(460, 360)

        self._list = QListWidget()
        self._refresh()

        btn_install = QPushButton("安装模型 (.argosmodel)…")
        btn_del = QPushButton("删除选中模型")
        btn_close = QPushButton("关闭")
        btn_install.clicked.connect(self._install)
        btn_del.clicked.connect(self._delete)
        btn_close.clicked.connect(self.accept)

        btns = QVBoxLayout()
        btns.addWidget(btn_install)
        btns.addWidget(btn_del)
        btns.addStretch()
        btns.addWidget(btn_close)

        row = QHBoxLayout()
        row.addWidget(self._list, 1)
        row.addLayout(btns)

        hint = QLabel(
            "已安装的离线翻译模型, 用于本地离线翻译 (默认仅内置中英互译)。\n"
            "其他语言可在别处下载 .argosmodel 文件 (如 argosopentech 官网模型),\n"
            "然后点「安装模型」导入, 即可完全离线翻译该语言对。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #888;")

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(row)

    def _refresh(self):
        self._list.clear()
        try:
            pairs = providers.argos_language_pairs()
        except Exception as exc:
            self._list.addItem("读取模型列表失败: %s" % exc)
            return
        if not pairs:
            self._list.addItem("(无已安装的离线翻译模型)")
        for from_code, from_name, to_code, to_name in pairs:
            self._list.addItem(
                "%s (%s) → %s (%s)"
                % (from_name or from_code, from_code, to_name or to_code, to_code)
            )

    def _install(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Argos 模型文件", "", "Argos 模型 (*.argosmodel)"
        )
        if not path:
            return
        try:
            added = providers.install_argos_package(path)
            QMessageBox.information(
                self,
                "离线翻译模型",
                "已安装 %s→%s 模型, 可立即用于本地翻译。" % (added[0], added[1]),
            )
        except Exception as exc:
            QMessageBox.critical(self, "离线翻译模型", "安装失败: %s" % exc)
        self._refresh()

    def _delete(self):
        row = self._list.currentRow()
        pairs = providers.argos_language_pairs()
        if row < 0 or row >= len(pairs):
            QMessageBox.information(self, "离线翻译模型", "请先选中要删除的模型")
            return
        from_code, from_name, to_code, to_name = pairs[row]
        answer = QMessageBox.question(
            self,
            "删除离线翻译模型",
            "确定删除 %s→%s 模型吗?" % (from_name or from_code, to_name or to_code),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            providers.uninstall_argos_package(from_code, to_code)
        except Exception as exc:
            QMessageBox.critical(self, "离线翻译模型", "删除失败: %s" % exc)
        self._refresh()


class SettingsDialog(QDialog):
    """开始/结束录制快捷键的信号 (供主程序临时停用/恢复全局热键)。"""

    recording_started = Signal()
    recording_finished = Signal()

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self._config = config

        self._hotkey_edit = QLineEdit(config.get("hotkey", ""))
        self._hotkey_edit.setReadOnly(True)
        btn_record = QPushButton("录制…")
        btn_record.clicked.connect(self._record_hotkey)

        hotkey_row = QWidget()
        hotkey_layout = QHBoxLayout(hotkey_row)
        hotkey_layout.setContentsMargins(0, 0, 0, 0)
        hotkey_layout.addWidget(self._hotkey_edit, 1)
        hotkey_layout.addWidget(btn_record)

        self._lang_combo = QComboBox()
        for code, name in OCR_LANGS.items():
            label = name + " (需联网)" if code in OCR_LANG_REQUIRES_DOWNLOAD else name
            self._lang_combo.addItem(label, code)
        index = self._lang_combo.findData(config.get("ocr_lang", "ch"))
        self._lang_combo.setCurrentIndex(max(0, index))

        self._engine_combo = QComboBox()
        self._engine_combo.addItem("自动选择 (推荐)", "auto")
        self._engine_combo.addItem("Argos 离线翻译 (开源)", "argos")
        self._reload_custom_engines()
        index = self._engine_combo.findData(config.get("translate_engine", "auto"))
        self._engine_combo.setCurrentIndex(max(0, index))

        btn_custom = QPushButton("管理自定义接口…")
        btn_custom.clicked.connect(self._manage_custom_engines)

        engine_row = QWidget()
        engine_layout = QHBoxLayout(engine_row)
        engine_layout.setContentsMargins(0, 0, 0, 0)
        engine_layout.addWidget(self._engine_combo, 1)
        engine_layout.addWidget(btn_custom)

        btn_argos = QPushButton("管理离线模型…")
        btn_argos.clicked.connect(self._manage_argos_models)

        self._target_combo = QComboBox()
        self._target_combo.setEditable(True)
        for _code, _name, *_rest in providers.TARGET_LANGUAGES:
            self._target_combo.addItem("%s (%s)" % (_name, _code), _code)
        _cur_target = config.get("target_lang", "zh-CN")
        _idx = self._target_combo.findData(_cur_target)
        if _idx < 0:
            _idx = self._target_combo.findData(providers.resolve_target(_cur_target)["code"])
        if _idx >= 0:
            self._target_combo.setCurrentIndex(_idx)
        else:
            self._target_combo.setEditText(_cur_target)
        self._search_combo = QComboBox()
        self._search_combo.addItem("必应 Bing", "bing")
        self._search_combo.addItem("谷歌 Google", "google")
        self._search_combo.addItem("百度", "baidu")
        index = self._search_combo.findData(config.get("search_engine", "bing"))
        self._search_combo.setCurrentIndex(max(0, index))

        self._autostart = QComboBox()
        self._autostart.addItem("否", False)
        self._autostart.addItem("是", True)
        self._autostart.setCurrentIndex(0 if not autostart.is_enabled() else 1)

        form = QFormLayout()
        form.addRow("全局快捷键:", hotkey_row)
        form.addRow("识别语言:", self._lang_combo)
        form.addRow("翻译引擎:", engine_row)
        form.addRow("离线翻译模型:", btn_argos)
        form.addRow("目标语言:", self._target_combo)
        form.addRow("搜索引擎:", self._search_combo)
        form.addRow("开机自启:", self._autostart)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _reload_custom_engines(self):
        for i in range(self._engine_combo.count() - 1, -1, -1):
            if str(self._engine_combo.itemData(i)).startswith("custom:"):
                self._engine_combo.removeItem(i)
        for eng in self._config.get("custom_engines", []) or []:
            name = str(eng.get("name", "")).strip()
            if name:
                self._engine_combo.addItem("自定义: " + name, "custom:" + name)

    def _manage_custom_engines(self):
        dialog = CustomEngineManager(self._config, self)
        dialog.exec()
        self._reload_custom_engines()

    def _manage_argos_models(self):
        ArgosModelManager(self).exec()

    def _record_hotkey(self):
        self.recording_started.emit()
        try:
            dialog = RecorderDialog(self._hotkey_edit.text(), self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                hotkey = dialog.get_hotkey()
                if hotkey:
                    self._hotkey_edit.setText(hotkey)
        finally:
            self.recording_finished.emit()

    def _on_accept(self):
        cfg = self._config
        hotkey = GlobalHotkey.normalize(self._hotkey_edit.text().strip())
        if not GlobalHotkey.validate(hotkey):
            QMessageBox.warning(self, "OCR 翻译助手", "快捷键格式无效, 请点击「录制…」重新设置")
            return
        cfg.set("hotkey", hotkey)
        cfg.set("ocr_lang", self._lang_combo.currentData())
        cfg.set("translate_engine", self._engine_combo.currentData() or "auto")
        _target_text = self._target_combo.currentText().strip() or "zh-CN"
        _target_idx = self._target_combo.findText(_target_text)
        _target_data = self._target_combo.itemData(_target_idx) if _target_idx >= 0 else None
        cfg.set("target_lang", _target_data or _target_text)
        cfg.set("search_engine", self._search_combo.currentData())
        auto_start = self._autostart.currentData()
        if auto_start:
            autostart.enable()
        else:
            autostart.disable()
        cfg.set("auto_start", auto_start)
        cfg.save()
        self.accept()
