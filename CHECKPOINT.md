# Project Checkpoint

## 2026-12-13 — Final Packaging & GitHub Pre-Release (`v1.0.0`)

- **Tests**: `.\.venv312\Scripts\python.exe -m unittest discover -s tests` passed **79/79** tests (including `tests/test_downloads_integrity.py`).
- **Distribution**: Built `dist/MOSSStudioLocal-v1.0-win-x64-Portable.zip` (`SHA-256: 3C282F7B090B5867607498DD775E95CF4188A76BD68C04CD95243D10D9145588`) and `dist/SHA256SUMS.txt`. (`ISCC.exe` / Inno Setup is not installed on this machine, so `MOSSStudioLocal-v1.0-Setup.exe` was not compiled locally.)
- **GitHub Publication**: Published `https://github.com/moshraheem-sudo/MOSSStudioLocal` and pre-release `https://github.com/moshraheem-sudo/MOSSStudioLocal/releases/tag/v1.0.0` with `MOSSStudioLocal-v1.0-win-x64-Portable.zip` and `SHA256SUMS.txt`.
- **Deferred**: End-to-end image/video inference validation is deferred to hardware with >= 8 GB VRAM / >= 16 GB free RAM.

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

## 2026-12-13 — GitHub distribution completion (v1.0.0 pre-release)

- Installer: reused local Inno Setup 6.7.4 (`C:\Users\alarabi\AppData\Local\Temp\InnoSetup6\ISCC.exe`) and the existing `installer.iss` + Patched build (`dist\MOSSStudioLocal-Patched\MOSSStudioLocal\*`, exe SHA-256 `5D303993…` matching `dist\SHA256SUMS.txt`). One distribution fix: `DefaultDirName` changed from hardcoded `D:\MOSSStudioLocal\App` to `{autopf}\MOSSStudioLocal` (same AppId, so upgrades keep working); app data still uses `D:\MOSSStudioLocal\data` by design (`mossstudio/storage.py` requires the D: data root — documented in README/INSTALL).
- Built `MOSSStudioLocal-v1.0-Setup.exe` (70,553,308 B, SHA-256 `A83FA1FF7AEC981BAC9886D67A474A27927944A45C4824BE2A8F18ACEFBD5A82`) in 80 s. Lifecycle test in isolated Temp dir PASS: silent install (exit 0, installed exe hash matches), GUI launch smoke (alive+responding after 12 s, then closed), reinstall-upgrade preserved a `data\user-marker.txt` marker, uninstall removed program files and preserved the marker/data dir; no autostart Run value created with tasks disabled; test dir cleaned. The launch smoke used the app's normal data root on this machine (by design).
- Runtime distribution: `runtime-catalog.json` generated from the official leejet/stable-diffusion.cpp latest release API at generation time (tag `master-1239-786ac39`): CPU `win-cpu-x64` (20,634,230 B, sha256 `10b9c149…`), CUDA12 `win-cuda12-x64` (443,918,864 B, `9aa6bce0…`) + cudart companion (563,452,046 B, `fe203668…`). `scripts/install_engine.py` already requires the API SHA-256 digest and verifies the zip + `sd-cli.exe` presence. Vulkan: upstream publishes `win-vulkan-x64` but the app offers only cpu|cuda — documented as not supported in v1.0 (no fabricated backend). Published as the `runtimes-v1` release (catalog/manifest only; no engine binaries redistributed) — https://github.com/moshraheem-sudo/MOSSStudioLocal/releases/tag/runtimes-v1
- Model management: extracted all 41 `MODEL_FILES` entries from `mossstudio/downloads.py` into `MODEL-MANIFEST.json/.md` (URL, revision — `main` except 2 pins at `aeef17d7…`, expected size, SHA-256 pins on 30/41, HEAD-check 2026-12-13). HEAD results: 40/41 HTTP 200; every pinned `expected_size` matched remote Content-Length. Exception: `pony_v6` (Civitai) 307→signed CDN, HEAD 403 (method-scoped signature) — not download-verified (no-large-downloads constraint); app enforces catalog SHA-256 at download. No weights bundled; downloads remain user-triggered with resume + integrity registration (existing behavior, unchanged).
- Repository presentation: description + 8 topics set; README gained an English overview (features, downloads, install/requirements, licensing) above the existing Arabic documentation, with screenshots; added `THIRD_PARTY_NOTICES.md` and `docs/INSTALL.md`, `docs/MODEL-MANIFEST.md`, `docs/runtime-catalog.json`. Committed-file review: no hardcoded credentials, no personal user paths in tracked files; token files are DPAPI-protected at runtime and now also covered by a new `*.token` .gitignore rule. Internal reports remain as project history (preserved).
- Release v1.0.0 (kept **pre-release**): added Setup exe, INSTALL.md, manifests and updated `SHA256SUMS.txt` (545 B, covers all 7 assets). Portable asset untouched (106,311,683 B, SHA-256 `3C282F7B…`). All uploaded asset sizes match local files exactly.
- Constraints honored: no large model downloads, no heavy inference (launch smoke only), no app rebuild (installer compiled from the existing Patched build), no GitHub Actions needed (local ISCC 6.7.4 was present and reused).
- Remaining limitation (unchanged): end-to-end image/video generation with real weights on target hardware is still unvalidated — hence pre-release status.
