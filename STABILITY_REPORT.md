# MOSS Studio Local — Phase 02 Stability Report

## Result

The existing PySide6 application launches in the isolated Python 3.12 environment. The verified CPU engine is installed, application data and caches are on D:, and the existing unit suite passes. A real generation test could not be run because no model weights are present.

## Verified environment

- Windows 10 build 19045; Intel CPU, 15.9 GB RAM.
- NVIDIA Quadro K3100M, 4 GB VRAM; `nvidia-smi` reports CUDA 10.1. The installer requires CUDA 12, so CUDA was not selected.
- Python 3.12.15 at `.venv312\Scripts\python.exe`. The running application process was confirmed to use this venv.
- Official stable-diffusion.cpp Windows CPU release `master-1213-4e1f8e1` (commit `4e1f8e1ff73a15e4fb40bbc8af42483440f5ab5c`) installed at `engine\sd-cli.exe`. The release archive SHA-256 was verified as `1718ABA4DFEF34BBFB2916AE848C918DAC0F5FBD50C6BE0DBF6D9EF8843959BD`; installed executable SHA-256 is `6092CBC070D564D3BE3B894CA81A6F5D8F3067C1513D2CEFC7B024569068FD31`.
- UI inspection confirmed the model folder `D:\MOSSStudioLocal\data\models`, output library under `D:\MOSSStudioLocal\data\library`, and engine path `D:\App Window\NSFW-main\engine\sd-cli.exe`. System Monitor reports the engine Ready and 0/35 model files present.
- No legacy C: application-data folder was present to migrate. Storage migration is covered by a test that verifies copying and preserving the source.

## Tests and checks

| Check | Result |
|---|---|
| `python -m unittest discover -s tests -v` | Passed: 6 tests |
| `py_compile` on changed Python modules | Passed |
| Engine `sd-cli.exe --help` | Exit code 0 |
| GUI launch and Create Images / Models Engine / System Monitor inspection | Passed |
| `pip check` | Reports missing `spacy` and `stanza` required by optional Argos translation metadata; `argostranslate` imports successfully. Offline translation itself was not tested. |
| Image generation | Not run: no model weights available; none were downloaded. |

Model entries and download controls populate, but the existing hardware compatibility gates disable downloads for models whose minimum VRAM exceeds the detected 4 GB. No download was started. Removing GPU/VRAM restrictions from authorized downloads remains a follow-up; this phase did not change that policy or introduce the independent validation architecture.

## Changes

Created:
- `mossstudio/storage.py` — D:-only data/cache paths and non-destructive legacy-data migration.
- `scripts/install_engine.py` — official runtime selection, release size/SHA-256 verification, and safe installation.
- `tests/test_storage.py` — storage migration and D: enforcement tests.
- `STABILITY_REPORT.md` — this report.

Modified:
- `app.py`
- `install.bat`
- `install_cuda.bat`
- `scripts/install_cuda.py`
- `scripts/install_cuda.ps1`
- `run.bat`
- `build.bat`
- `installer.iss`
- `tests/test_model_families.py`
- `README.md`

Installed outside source control:
- `.venv312\` — isolated Python 3.12 environment and project dependencies.
- `engine\` — verified CPU runtime payload.
- `D:\MOSSStudioLocal\data\` and `D:\MOSSStudioLocal\cache\` — application data and cache roots.

## Remaining blockers

1. **No generation smoke test:** no compatible model weights are installed. Downloading large weights was intentionally avoided.
2. **Model downloads gated by hardware:** the current 4 GB VRAM detection disables some model-download buttons. This does not meet the planned GPU-independent download behavior.
3. **CUDA unavailable:** the installed NVIDIA driver reports CUDA 10.1, below the installer's CUDA 12 requirement; the verified runtime is CPU-only.
4. **Optional translation dependencies:** `pip check` flags Argos metadata dependencies `spacy` and `stanza`; translation packages and translation behavior were not verified.
5. **Packaged build unavailable:** `scripts/build_all.py` references a missing `MOSSStudioLocal.spec`. This did not block the source application or unit tests.
6. **No Git checkpoint:** the workspace is not a Git repository.
