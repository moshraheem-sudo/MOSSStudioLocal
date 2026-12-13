# RECOVERY GUIDE — MOSS Studio Local

Complete remote preservation & reproducible-recovery instructions. Written 2026-12-13
after the GitHub backup pass. Everything needed to resume development on another
Windows computer is in GitHub — **no model weights, venv, or build outputs are required
to be kept locally** (see `docs/LOCAL-INVENTORY.md` for the local inventory and the
safe-deletion list).

## 0. Where everything lives

| What | Location |
| --- | --- |
| Public source repo | https://github.com/moshraheem-sudo/MOSSStudioLocal |
| Private backup repo (checkpoints, bundles, private-only files) | https://github.com/moshraheem-sudo/MOSSStudioLocal-Backup (private — owner access only) |
| Public release v1.0.0 (pre-release) | Setup exe, Portable zip, `SHA256SUMS.txt`, `INSTALL.md`, `runtime-catalog.json`, `MODEL-MANIFEST.json/.md` |
| Backup release `backup-v1.0.0` (private repo) | Full-history git bundle, checkpoint archives, `SHA256SUMS-backup.txt` |
| This guide | `RECOVERY-GUIDE.md` (public repo root; copy in private backup root) |

Secrets are **never** in GitHub: `*.token` DPAPI files, Telegram/HF/Ideogram tokens,
settings/history/logs and user data under `D:\MOSSStudioLocal\data` stay local to each
machine and must be re-issued/re-entered after a move (DPAPI files are bound to the
original Windows user profile and cannot be migrated).

## 1. Restore the project from GitHub

```powershell
gh auth login                                   # or configure a git credential helper / SSH key
git clone https://github.com/moshraheem-sudo/MOSSStudioLocal.git D:\MOSSStudioLocal\src
cd D:\MOSSStudioLocal\src
```

Keep the checkout on drive **D:** — the app's data root is `D:\MOSSStudioLocal\data`
and all dev caches default to `D:\MOSSStudioLocal\cache` (see §3).

## 2. Restore Git history & checkpoints (private backup)

The private backup repo is a mirror of the public history plus private-only material
under `private-backup/` (`_checkpoints` source snapshots, phase recovery zips,
`app.py.broken-backup`, inventories). Clone it the same way (requires owner access):

```powershell
git clone https://github.com/moshraheem-sudo/MOSSStudioLocal-Backup.git D:\MOSSStudioLocal\backup
```

Offline/air-gapped alternative — the full-history bundle in the backup repo's
`backup-v1.0.0` release:

```powershell
git bundle verify MOSSStudioLocal-full-history.bundle
git clone MOSSStudioLocal-full-history.bundle MOSSStudioLocal
```

Checkpoint snapshots (source-only, no `__pycache__`, no binaries):
`private-backup/_checkpoints-source.zip` (project `_checkpoints/` before-compat-fix and
before-ui-fix snapshots) and `private-backup/recovery-source-checkpoints/`
(phase04/05/06 zips from `D:\MOSSStudioLocal\recovery\`). The one excluded binary,
`MOSSStudioLocal.exe.2026-12-13_1747.bak` (7,808,146 B), is an older reproducible build;
its SHA-256 (`d5a907fc00776c3c3d79c12a6cdc2700004abbe56326bb3e66e12601d4b9bb17`) is
recorded in `private-backup/EXCLUDED.md` for provenance.

## 3. Recreate the Python environment (reproducible, D: by default)

Exact pins are in **`requirements-lock.txt`** (pip freeze of the working venv):
CPython **3.12.15 AMD64 (64-bit)**, pip bootstrap 26.3, **PyInstaller 6.22.3**,
**PySide6 6.8.3**, onnxruntime 1.32.0, cryptography 46.0.7, ctranslate2 4.9.2, etc.
(`requirements.txt` keeps the looser upstream ranges for fresh installs).

```powershell
# 1) Install CPython 3.12.x 64-bit from python.org if `py -3.12` is unavailable.
# 2) From the project root:
Restore-Environment.bat        # or: powershell -ExecutionPolicy Bypass -File .\Restore-Environment.ps1
```

The script creates `.venv312` in the project, puts pip/temp/pycache under
`D:\MOSSStudioLocal\cache`, upgrades pip, installs the lock file exactly, and verifies
imports/versions. Use `-Recreate` to rebuild a broken venv, `-CacheRoot` to relocate caches.
External tool also needed for §7: **Inno Setup 6.7.4+** (`ISCC.exe`).

## 4. Install compatible inference engines

- **CPU (bundled in Setup/Portable):** official stable-diffusion.cpp Windows CPU build.
  From source: `install.bat` (creates venv + installs deps + engine), engine files in
  `engine\` at project root (copied into builds by `scripts/build_all.py`).
- **CUDA 12 (optional):** `install_cuda.bat` → downloads the official
  `win-cuda12-x64` + `cudart` zips from leejet/stable-diffusion.cpp, **verifies the
  GitHub-API SHA-256 digest**, extracts to `engine\cuda\`. Requires an NVIDIA GPU
  detected by the app (`nvidia-smi`) and a CUDA 12-capable driver; compute-capability
  gates live in `mossstudio/hardware.py`.
- **Vulkan:** upstream publishes a build, but the app offers **no Vulkan backend in
  v1.0** — do not wire it manually without code changes + `--help` probe validation.
- Exact upstream URLs/sizes/digests at backup time: `docs/runtime-catalog.json`
  (also in the `runtimes-v1` and v1.0.0 releases).
- Without CUDA this machine profile: CPU engine only — generation will be slow; that is
  expected, not a defect.

## 5. Download required models (never bundled)

Models are **not** in git and not in the release artifacts. In the app: Models tab →
download one family → integrity (SHA-256 where pinned) + size verified → registered;
Ready additionally requires a matching successful engine run.
Catalog truth: `docs/MODEL-MANIFEST.md` (human) / release `MODEL-MANIFEST.json`
(machine): 41 entries, official HF/Civitai/Argos URLs, revisions (`main` or pinned),
expected sizes, hash types, licenses. Start with one Q4 GGUF family; Q8/Q5 variants and
Turbo diffusers need substantially more RAM/VRAM.
Local-model status at backup time: **every** local weight file (project `models/` Wan
2.2 set; `data\models\` FLUX.2 Klein set) is a catalog entry — see
`docs/LOCAL-INVENTORY.md` for the byte-exact list. There are no unique unrecoverable
local models.

## 6. Rebuild the executable & portable package

```bat
build.bat
REM = pip install -r requirements.txt, then scripts\build_all.py:
REM   1. PyInstaller (MOSSStudioLocal.spec) -> dist\MOSSStudioLocal-Patched\
REM   2. copy engine\ into the app dist
REM   3. portable zip -> dist\MOSSStudioLocal-Portable-Patched.zip (+ MOSSStudioLocal-Portable.zip copy)
REM   4. Inno Setup via ISCC -> dist\Installer\MOSSStudioLocal-Setup.exe (see §7)
```

Release naming used for v1.0.0 (rename build outputs, then record hashes):
`MOSSStudioLocal-Portable-Patched.zip` → `MOSSStudioLocal-v1.0-win-x64-Portable.zip`;
`MOSSStudioLocal-Setup.exe` → `MOSSStudioLocal-v1.0-Setup.exe`. Preserve published
release assets — never overwrite them in place; publish corrections as new releases.

## 7. Rebuild the Windows installer

Install Inno Setup 6.7.4+ from https://jrsoftware.org/isdl.php and either:

- use `build.bat` (Step 4; `scripts/build_all.py` looks for ISCC under
  `C:\Program Files (x86)\Inno Setup 6`, `C:\Program Files\Inno Setup 6`, or `\Inno Setup 7`), or
- compile directly (works for any ISCC location, e.g. a per-user install):

```powershell
& "C:\path\to\InnoSetup6\ISCC.exe" installer.iss
# -> dist\Installer\MOSSStudioLocal-Setup.exe  (installer.iss: OutputDir dist\Installer)
```

`installer.iss` defaults to per-user Program Files (`{autopf}\MOSSStudioLocal`);
app data stays in `D:\MOSSStudioLocal\data` and is preserved across upgrade/uninstall.
Lightweight check after building: silent install to a Temp `/DIR=`, launch smoke,
reinstall (upgrade), uninstall — data marker must survive upgrade and uninstall.

## 8. Run the regression tests

```powershell
.venv312\Scripts\python.exe -m unittest discover -s tests -v
```

10 test modules (downloads integrity, catalog, discovery, families, manager, registry,
providers, resources, storage, compat). No model downloads or inference are needed.
GUI smoke: `.venv312\Scripts\python.exe app.py` — check window opens/responds, then close.

## 9. Resume development with another AI coding agent

1. Read `CHECKPOINT.md` first (latest section = current state/gates), then this guide.
2. Standing rules that must not regress: no weights/venvs/build outputs in git;
   `*.token` never committed; models download only on user request with integrity
   verification before registration; "Ready" requires integrity **and** a recorded
   successful engine run; unsupported combos labeled, never silently substituted;
   data root stays `D:\MOSSStudioLocal\data`; keep v1.0.0 a pre-release until real
   inference is validated on suitable hardware with real weights.
3. Presence of `AGENTS.md`/agent instruction files: none in repo at backup time — this
   section + `CHECKPOINT.md` are the handover contract.
4. After any verified fix: run §8 tests, rebuild only affected artifacts, update
   `CHECKPOINT.md`, push, and mirror to the private backup repo.

## 10. Backup verification record (2026-12-13)

- Public repo HEAD and private backup mirror: see `private-backup/EXCLUDED.md` and the
  backup release notes for commit IDs, asset sizes and SHA-256 sums
  (`SHA256SUMS-backup.txt`).
- Public v1.0.0 assets re-verified by download: Setup `A83FA1FF…`, Portable `3C282F7B…`.
- Local files intentionally **not** backed up anywhere: token/DPAPI files, settings,
  history, logs, library (`D:\MOSSStudioLocal\data`), `.venv312`, `build/`, `dist/`
  binaries (all reproducible from this guide), model weights (catalog-recoverable).
