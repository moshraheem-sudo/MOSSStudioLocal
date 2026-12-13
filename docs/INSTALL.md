# MOSS Studio Local v1.0.0 — Installation Guide

MOSS Studio Local is a local Windows desktop app (PySide6) that manages GGUF/Safetensors
models and runs them through `stable-diffusion.cpp` (`sd-cli.exe`). It is provided as a
**pre-release**: real image/video inference still needs validation on the target hardware
with the target weights before calling any configuration fully supported.

## Option A — Setup installer (recommended)

1. Download `MOSSStudioLocal-v1.0-Setup.exe` from the v1.0.0 release.
2. Run it. Windows x64 is required. The installer defaults to per-user Program Files
   (`MOSSStudioLocal`) but you can choose another folder in the wizard.
3. Optional tasks: desktop shortcut; autostart with the Telegram bot at Windows logon
   (adds an HKCU `Run` entry; removed on uninstall).
4. Launch **MOSS Studio Local** from the Start menu.

Upgrading: run a newer Setup over the existing installation — settings, models, runtimes
and user data are preserved (the installer never deletes the data folder). Uninstalling
removes the program files but keeps `D:\MOSSStudioLocal\data` (models, history, logs).

## Option B — Portable zip

1. Download `MOSSStudioLocal-v1.0-win-x64-Portable.zip` and `SHA256SUMS.txt`.
2. Verify the zip hash against `SHA256SUMS.txt`.
3. Extract anywhere and run `MOSSStudioLocal\MOSSStudioLocal.exe`.

"Portable" refers to the program files only: application data still lives in
`D:\MOSSStudioLocal\data` (see below).

## Data location (important)

Application data, settings, logs, history and generated images are stored in
**`D:\MOSSStudioLocal\data`**; cache in `D:\MOSSStudioLocal\cache`. The app requires a
`D:` drive for its data root (`mossstudio/storage.py`, `require_d_drive`). On first run,
legacy `%LOCALAPPDATA%\MOSSStudioLocal` data is copied to `D:` (original kept).
If you have no D: drive, the app cannot use its default storage — see Troubleshooting.

## First run

1. Open the **Models & Engine** tab.
2. Confirm/chose the CPU engine (`sd-cli.exe`, bundled) — or install the CUDA runtime.
3. Download **one** model family (e.g. a Q4 GGUF set) — downloads support pause/resume and
   verify SHA-256 where the source publishes a digest (`MODEL-MANIFEST.json` lists every
   entry, URL, pinned size and integrity type). No weights are bundled in Setup/Portable.
4. A file is shown **Ready** only after integrity checks pass *and* a matching successful
   engine run is recorded; file presence alone never marks Ready.

## Runtime backends

| Backend | In-app install | Source (official) | Requirements |
| --- | --- | --- | --- |
| CPU | Bundled; `install.bat` reinstalls | stable-diffusion.cpp GitHub release (`win-cpu-x64`) | Windows x64 |
| CUDA 12 | `install_cuda.bat` (or in-app flow) | stable-diffusion.cpp GitHub release (`win-cuda12-x64` + `cudart` companion) | NVIDIA GPU detected via `nvidia-smi`, CUDA 12-capable driver, sufficient compute capability (checked in `mossstudio/hardware.py`) |
| Vulkan | **Not offered in v1.0** | Upstream publishes `win-vulkan-x64`, but the app has no Vulkan install/select path yet | — |

Exact asset URLs, sizes and SHA-256 digests at generation time: `runtime-catalog.json`.
The engine installer queries the latest upstream release, requires the API-published
SHA-256 digest, verifies the zip, and checks `sd-cli.exe` exists afterwards.

## Hardware guidance

- Windows 10/11 x64, a D: drive with space for models (individual checkpoints are
  ~2.5 GB–13 GB; see `MODEL-MANIFEST.json`), and enough RAM/VRAM for the chosen family.
- The app probes RAM/VRAM free space and warns before generation; warnings are guidance,
  not proof of compatibility. Some listed families are planning-only (e.g. P-H3 W4A8
  needs a ComfyUI path this engine cannot load) — the UI labels them unsupported.
- No generation-time or speed promise is made for any GPU; results depend on weights,
  resolution, drivers and other load.

## Troubleshooting

- **App refuses to start / storage error:** ensure a `D:` drive exists and
  `D:\MOSSStudioLocal` is writable; check `D:\MOSSStudioLocal\data\logs`.
- **CUDA engine not offered:** run `nvidia-smi` — the app needs an NVIDIA GPU and a
  CUDA 12-capable driver; then re-run `install_cuda.bat` and select `engine\cuda\sd-cli.exe`.
- **Download fails or hash mismatch:** resume the download (partial files are kept and
  resumed by HTTP Range where the server supports it); a size/hash mismatch is rejected
  and never registered as a usable model. Check disk space first (the app pre-checks).
- **Civitai model (Pony V6 XL):** the direct link redirects to a short-lived signed CDN
  URL; if it expires mid-download, restart the download in the app.
- **Slow generation:** CPU builds and CPU-offload (auto-enabled for some Turbo configs on
  <16 GB VRAM GPUs) are much slower than native CUDA; lower resolution/steps first.

## Verifying downloads

Compare each file's SHA-256 with `SHA256SUMS.txt` (release assets). Runtime zip digests
are in `runtime-catalog.json`; model digests/sizes are in `MODEL-MANIFEST.json`.
