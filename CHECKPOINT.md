# Project Checkpoint

## 2026-12-13 — Model recovery, compatibility verification, and executable rebuild

- Recovered complete Wan 2.2 I2V GGUF model files (`umt5-xxl-encoder-Q3_K_S.gguf`, `Wan2.2-I2V-A14B-HighNoise-Q2_K.gguf`, `Wan2.2-I2V-A14B-LowNoise-Q2_K.gguf`) from `models/video/wan22_i2v/` into `D:\MOSSStudioLocal\data\models\video\wan22_i2v\`, replacing 1-byte placeholder files.
- Verified `mossstudio.compat.engine_capabilities('engine/sd-cli.exe')` (`available=True`, `stable-diffusion.cpp version unknown, commit 4e1f8e1`, CPU-only `gpu_devices=()`) and `mossstudio.hardware.hardware_inventory()` (Windows 10, 4c/8t, 16 GB RAM, Quadro K3100M 4 GB VRAM, driver `427.60`).
- Preserved previous executable at `_checkpoints/MOSSStudioLocal.exe.2026-12-13_1747.bak`.
- Rebuilt `dist/MOSSStudioLocal-Patched/MOSSStudioLocal/MOSSStudioLocal.exe` via PyInstaller (`MOSSStudioLocal.spec`) after fixing the 1-byte file guard in `mossstudio/downloads.py` (rejecting `< 1024`-byte files when `expected_size`/hash are unset).
- Limit: No complete local image models are present on disk (existing GGUF image models in `D:\MOSSStudioLocal\data\models\` are 1-byte placeholders), and `wan22_i2v` (14B) was not executed on CPU with ~3.9 GB free RAM to avoid system instability.

## 2026-12-12 — Image creation and model UI

- Reordered the Create Images form so prompt entry comes first, source-image selection follows, and model/quality controls appear before generation settings.
- Moved Ideogram options into the generation card and made them collapsed by default. Clarified the selected model/package and disabled unrelated sampling and MOSS-specific controls when Ideogram is selected.
- Model management remains grouped by model family with status and download actions; no download, model execution, or generation was performed.
- Changed file: `app.py` — SHA-256 `1404a799530fd17b69321e1099e4cbbb9f4f36a702d558424be06ff07fa26d30`.
- Verification: Python 3.12 `py_compile app.py` passed. Offscreen PySide6 window smoke passed: Ideogram options are visible for Ideogram and collapsed by default; unrelated steps are disabled for Ideogram and enabled again for MOSS.
- Limit: no model files/runtime were loaded and no generated image was produced.
- Next action: review the updated UI interactively on the target display and adjust spacing if needed.
