# OCR 翻译助手

**简体中文** | [English](README_EN.md)

常驻系统托盘的截图 OCR 工具: 全局快捷键截图 → PaddleOCR 本地离线识别 → 弹出操作菜单 (翻译 / 联网搜索 / 复制 / 朗读)。

## 下载
- Release V1.0.0 安装包 https://ghfast.top/https://github.com/litt-s/OCRTranslate/releases/download/v1.0.0/OCRTranslate-Setup-1.0.0.exe （速度较慢，大小~434MB）
  - **注**：如果有代理或可以直连GitHub 请直接使用https://github.com/litt-s/OCRTranslate/releases/download/v1.0.0/OCRTranslate-Setup-1.0.0.exe
- 夸克网盘下载：https://pan.quark.cn/s/7c36060ab8b7?pwd=fn35 提取码：fn35

## 功能

- 全局快捷键截图, 支持拖拽框选区域 (Esc / 右键取消)
- PaddleOCR 本地离线识别, 支持 34 种语言 (中/英/日/韩/法/德/西/意/葡/越等; 部分语言首次使用需联网下载模型)
- OCR 后弹出操作菜单:
  - **翻译**: Argos 离线翻译 / 自定义 LLM API (DeepSeek 等) / 在线兜底, 自动择优
  - **联网搜索**: 必应 / 谷歌 / 百度, 用系统默认浏览器打开
  - **复制文本** / **朗读**
- 系统托盘常驻, 托盘菜单可设置 / 切换开机自启 / 退出
- 自定义全局快捷键 (录制式设置)
- 单实例运行

## 环境要求

- Windows 10/11, Python 3.10 ~ 3.12 (PaddlePaddle 目前支持到 3.12)
- 首次识别时会自动下载 OCR 模型 (约 10~20 MB), 之后完全离线; 新机器首次运行若模型缺失, 需先 `pip install modelscope aistudio-sdk` (见下方"轻量化说明")

## 安装与运行

```bash
# 1. 创建虚拟环境 (建议)
python -m venv .venv
.venv\Scripts\activate

# 2. 安装依赖 (CPU 版, 体积较大约 1GB)
pip install -r requirements.txt

# 3. 运行
python main.py
```

首次启动后按 `Ctrl+Shift+F1` 截图识别。托盘图标右键 → 设置, 可修改快捷键、翻译引擎、LLM 配置等, 配置保存在 `config.json`。

> **关于体积**: 虚拟环境约 0.9GB, 其中 PaddlePaddle (380MB) 和 OpenCV (120MB) 是 PaddleOCR 本地识别必需, 无法移除; Qt 部分已精简到最小组件。打包为 exe 后体积约 400~500MB。

## 轻量化说明 (重要)

本环境已做过体积精简 (虚拟环境由 1871MB 降到 885MB), 依赖 `pip check` 会报以下"缺依赖", 属**预期内**, 不要随意补装:

```
argostranslate 1.11.0 requires spacy, which is not installed.
argostranslate 1.11.0 requires stanza, which is not installed.
paddlex 3.7.2 requires aistudio-sdk, which is not installed.
paddlex 3.7.2 requires modelscope, which is not installed.
```

原因与配套改动:

1. **torch / stanza / spacy / thinc 等 (~700MB)**: 由 argostranslate 声明引入, 但应用运行时用自研切句器, 不依赖它们。已在 `.venv\Lib\site-packages\argostranslate\sbd.py` 把 `import stanza` 加保护 (`stanza=None` 降级), 请勿在没恢复该依赖前升级 argostranslate。
2. **modelscope / aistudio-sdk (~60MB)**: paddlex 仅用于"模型不存在时下载", OCR 模型已缓存到 `C:\Users\15163\.paddlex\official_models`, 运行时不需要。若日后**删除了模型缓存**, 需先 `pip install modelscope aistudio-sdk` 才能自动重新下载。对应补丁: `.venv\Lib\site-packages\paddlex\inference\utils\official_models.py`。
3. **PySide6 裁剪 (85MB)**: 仅保留 Core/Gui/Widgets, 删除了 Qml/Quick/Designer/Network/Sql/OpenGL 等用不到的模块与 opengl32sw.dll。被删文件的备份在 `C:\Users\15163\AppData\Local\Temp\opencode\pyside6_backup`, 确认稳定后可删除; 若日后需要 QtNetwork/Qml 等, 重新 `pip install PySide6-Essentials` 即可。

**注意**: `python -m pip install -r requirements.txt` 或 `pip install --upgrade` 会把这些依赖装回来 (体积回到 1.8GB), 属正常现象。

## LLM 翻译配置 (可选)

翻译引擎可在设置中选择:

- **自动选择 (默认)**: 离线 (仅当本地有该语言对的模型) → 已配置的自定义 AI 接口 → 在线 MyMemory 兜底, 自动择优
- **Argos 离线翻译**: 只用本地离线模型 (语言对受限, 见下方「离线翻译」)
- **自定义 LLM API (推荐)**: 翻译质量最高, 任意语言都能翻, 且国内可直连, 在设置中填写:

| 项目 | 说明 |
| --- | --- |
| Base URL | 如 DeepSeek: `https://api.deepseek.com/v1` |
| API Key | 你的密钥 |
| 模型 | 如 `deepseek-chat`, `gpt-4o-mini` 等 |

任何 OpenAI 兼容接口都可以用 (ChatGLM、通义、Moonshot 等)。

## 离线翻译 (Argos, 开源)

- **默认内置中文 ↔ 英文离线翻译包**, 完全离线可用 (中→英、英→中)。
- **想要离线翻译其他语言** (如日↔中、韩↔中): 需要下载 Argos 对应语言的模型文件 (`.argosmodel`), 然后在应用 **设置 → 离线翻译模型 → 安装模型** 导入, 导入后即可对该语言对完全离线翻译。
- 若目标语言没有对应离线模型, 会把翻译引擎设为「自动选择」时自动降级到 AI/在线接口。

## 打包为 exe 与一键安装

已配置好 PyInstaller spec 与 Inno Setup 脚本, 可直接产出可分发的离线安装包 (约 400MB, 内含 OCR 模型 + 中英互译离线包, 目标机器无需联网、无需装 Python):

```powershell
# 1. 构建 onedir 包 (dist\OCRTranslate, 约 1.1GB)
.venv\Scripts\python.exe -m PyInstaller OCRTranslate.spec --noconfirm --log-level ERROR

# 2. 验证打包产物 (OCR + 离线翻译自检, 结果写入 %TEMP%\OCRTranslate_selftest.log)
dist\OCRTranslate\OCRTranslate.exe --selftest

# 3. 编译一键安装包 (installer\OCRTranslate-Setup-1.0.0.exe)
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" OCRTranslate.iss
```

安装到其他电脑: 运行 `OCRTranslate-Setup-1.0.0.exe` 一路下一步即可 (无需管理员权限, 安装到 `%LOCALAPPDATA%\Programs\OCRTranslate`)。

**exe 版与源码版差异**:
- 配置位于 `%LOCALAPPDATA%\OCRTranslate\config.json` (源码版在项目目录)
- 首次启动自动把内置模型/翻译包复制到 `%LOCALAPPDATA%\OCRTranslate`, 并设置 `PADDLE_PDX_CACHE_HOME` / `ARGOS_PACKAGES_DIR`; 按需下载的 OCR 模型走 `HF_ENDPOINT=https://hf-mirror.com` 国内镜像
- 卸载一律全删, 无任何询问: 程序、`%LOCALAPPDATA%\OCRTranslate` 用户数据、开机自启注册表项一并清除; 安装永远是完整解压 (含内置模型/翻译包)

**打包注意 (踩坑记录)**:
- paddlex 依赖检查依赖 `importlib.metadata`, 必须用 `copy_metadata` 把 dist-info 打包, 否则报 `DependencyError`
- 双 OpenMP 冲突: paddle 自带旧版 `libiomp5md.dll` (缺 `_kmpc_end_masked`) 会导致 ctranslate2.dll 加载失败报「无法定位程序输入点」; 解决办法是剔除 paddle 旧版, 并把 ctranslate2 新版 (20250910) 放到 `_internal` 根目录 (静态依赖按 PATH 搜索, 子目录内的同名 DLL 找不到)
- 无控制台窗口下自检结果必须写日志文件, 不能依赖 stdout

## 项目结构

```
main.py                 入口
app/
  config.py             配置读写 (config.json)
  autostart.py          开机自启 (注册表)
  hotkey.py             全局快捷键 (pynput)
  overlay.py            全屏截图选区 + 提示气泡
  ocr_engine.py         PaddleOCR 封装 (兼容 2.x / 3.x)
  providers.py          翻译 (Argos 离线/自定义 AI/在线兜底) / 浏览器搜索 / 朗读
  result_window.py      翻译结果窗口
  menu.py               OCR 后操作菜单
  settings_dialog.py    设置界面 + 快捷键录制
  tray.py               系统托盘
```

## 常见问题

- **快捷键无效**: 检查是否被其他软件占用; 设置中重新录制。
- **识别不准确**: 截取区域大一些; 在设置中更换识别语言。
- **首次识别很慢**: 正在下载模型, 属正常现象。
- **翻译失败**: 免费网页翻译接口 (Google/Bing/百度) 可能被风控, 推荐在设置中配置 LLM API Key (如 DeepSeek)。
- **杀毒软件误报**: 打包后的 exe 如被误报, 添加信任即可 (开源代码, 无恶意行为)。
