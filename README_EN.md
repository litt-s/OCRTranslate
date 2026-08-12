# OCR Translate Assistant

[简体中文](README.md) | **English**

A screenshot OCR translation tool that lives in the Windows system tray: global hotkey → select a region → PaddleOCR recognizes text **locally & offline** → an action menu pops up (translate / web search / copy / read aloud).

## Features

- Global hotkey screenshot with drag-to-select region (Esc / right-click to cancel)
- **PaddleOCR local offline recognition** — 34 languages (zh / en / ja / ko / fr / de / es / it / pt / vi …; a few languages need a one-time model download on first use)
- Action menu after OCR:
  - **Translate** — Argos offline / custom LLM API (DeepSeek etc.) / online fallback, auto-picks the best path
  - **Web search** — Bing / Google / Baidu, opens in your default browser
  - **Copy text** / **Read aloud** (Windows SAPI5 TTS)
- System tray resident; tray menu for settings / auto-start / quit
- Custom global hotkey (record-style)
- Single-instance

## Requirements

- Windows 10/11, Python 3.10–3.12 (PaddlePaddle currently supports up to 3.12)
- First recognition downloads OCR models (~10–20 MB) if not already cached; fully offline afterwards

## Install & Run (from source)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Press `Ctrl+Shift+F1` (default) to capture. Right-click the tray icon → **Settings** to change the hotkey, translation engine, LLM config, etc. Configuration is stored in `config.json`.

> Note: the virtual environment is ~0.9 GB (PaddlePaddle ~380 MB + OpenCV ~120 MB are required for local OCR; Qt is already trimmed to the minimal set). The packaged exe is ~430 MB.

## Offline Translation (Argos, open source)

- **Chinese ↔ English** is bundled and works **fully offline** (zh→en and en→zh).
- **Other language pairs** (e.g. ja↔zh, ko↔zh): download the corresponding Argos model file (`.argosmodel`), then import it in the app via **Settings → Offline Models → Install model**. After import, that pair works fully offline.
- If the target language has no offline model, the engine automatically falls back to a configured AI / online interface when the engine is set to **Auto**.

## LLM Translation (optional)

Engines available in Settings:

- **Auto (default)**: offline (only when a local model exists for the pair) → configured custom AI → online MyMemory fallback
- **Argos offline**: local models only (language pairs limited)
- **Custom LLM API (recommended)**: best quality, any language, reachable from mainland China. Fill in:

| Item | Description |
| --- | --- |
| Base URL | e.g. DeepSeek: `https://api.deepseek.com/v1` |
| API Key | your key |
| Model | e.g. `deepseek-chat`, `gpt-4o-mini` |

Any OpenAI-compatible endpoint works (ChatGLM, Qwen, Moonshot, etc.).

## Build the Installer

PyInstaller spec + Inno Setup script are included. They produce a fully offline installer (~430 MB, contains OCR models + zh↔en offline translation; the target machine needs **no network and no Python**):

```powershell
# 1. Build onedir package (dist\OCRTranslate, ~1.1 GB)
.venv\Scripts\python.exe -m PyInstaller OCRTranslate.spec --noconfirm --log-level ERROR

# 2. Verify the build (OCR + offline translation self-test, log at %TEMP%\OCRTranslate_selftest.log)
dist\OCRTranslate\OCRTranslate.exe --selftest

# 3. Compile the one-click installer (installer\OCRTranslate-Setup-1.0.0.exe)
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" OCRTranslate.iss
```

Run `OCRTranslate-Setup-1.0.0.exe` and click through (no admin rights; installs to `%LOCALAPPDATA%\Programs\OCRTranslate`).

**Packaged vs source differences**:
- Packaged config lives in `%LOCALAPPDATA%\OCRTranslate\config.json` (source: project directory)
- First launch copies the bundled models / translation packages into `%LOCALAPPDATA%\OCRTranslate`, and sets `PADDLE_PDX_CACHE_HOME` / `ARGOS_PACKAGES_DIR`; on-demand OCR models are downloaded via the `HF_ENDPOINT=https://hf-mirror.com` mirror
- Uninstall removes everything: program, user data, and the auto-start registry entry — no dialogs

## Project Structure

```
main.py                 entry point
app/
  config.py             config read/write (config.json)
  autostart.py          auto-start (registry)
  hotkey.py             global hotkey (pynput)
  overlay.py            fullscreen capture region + toast
  ocr_engine.py         PaddleOCR wrapper (v2/v3 compatible)
  providers.py          translation (Argos offline / custom AI / online fallback), web search, read-aloud
  result_window.py      translation result window
  menu.py               action menu after OCR
  settings_dialog.py    settings UI + hotkey recording
  tray.py               system tray
```

## FAQ

- **Hotkey not working**: it may be taken by another program; re-record it in Settings.
- **Recognition inaccurate**: capture a larger region; switch the recognition language in Settings.
- **First recognition is slow**: it is downloading the model — normal.
- **Translation fails**: the language pair has no offline model, or a network issue. Configure an LLM API key, or import the offline model.
- **Antivirus false positive**: add the exe to the trusted list (this is open source, no malicious behavior).
