from __future__ import annotations
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP_DIST = DIST / "MOSSStudioLocal-Patched" / "MOSSStudioLocal"
ISCC_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
)
ISCC = next((candidate for candidate in ISCC_CANDIDATES if candidate.is_file()), ISCC_CANDIDATES[-1])

def run(cmd, check=True):
    print(f"\n[RUNNING] {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    res = subprocess.run(cmd, cwd=str(ROOT), check=check)
    return res.returncode

def main():
    print("=== Step 1: Building PyInstaller executable ===")
    pyinstaller = ROOT / ".venv312" / "Scripts" / "pyinstaller.exe"
    if not pyinstaller.is_file():
        pyinstaller = "pyinstaller"
    run([
        str(pyinstaller), "--noconfirm",
        "--distpath", str(DIST / "MOSSStudioLocal-Patched"),
        "--workpath", str(BUILD / "MOSSStudioLocal-Patched"),
        str(ROOT / "MOSSStudioLocal.spec"),
    ])

    print("\n=== Step 2: Bundling engine files into dist ===")
    engine_src = ROOT / "engine"
    engine_dst = APP_DIST / "engine"
    if engine_src.is_dir():
        print(f"Copying {engine_src} -> {engine_dst} ...")
        if engine_dst.exists():
            shutil.rmtree(engine_dst, ignore_errors=True)
        shutil.copytree(engine_src, engine_dst, dirs_exist_ok=True)
        print("Engine files copied successfully!")
    else:
        print("WARNING: engine folder not found at project root!")

    print("\n=== Step 3: Creating Portable ZIP Package ===")
    shutil.copy2(ROOT / "README.md", APP_DIST / "README.md")
    portable_zip = DIST / "MOSSStudioLocal-Portable-Patched.zip"
    if portable_zip.exists():
        portable_zip.unlink(missing_ok=True)
    print(f"Compressing {APP_DIST} into {portable_zip} ...")
    with zipfile.ZipFile(portable_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in APP_DIST.rglob("*"):
            if file_path.is_file():
                arcname = file_path.relative_to(DIST)
                zf.write(file_path, arcname)
    print(f"Portable archive created: {portable_zip} ({portable_zip.stat().st_size / (1024*1024):.1f} MB)")
    std_zip = DIST / "MOSSStudioLocal-Portable.zip"
    shutil.copy2(portable_zip, std_zip)
    print(f"Standard portable copy updated: {std_zip}")

    print("\n=== Step 4: Compiling Inno Setup Installer ===")
    installer_dir = DIST / "Installer"
    installer_dir.mkdir(parents=True, exist_ok=True)
    if not ISCC.is_file():
        raise FileNotFoundError(f"Inno Setup compiler ISCC.exe not found. Looked at: {', '.join(str(p) for p in ISCC_CANDIDATES)}")
    run([str(ISCC), str(ROOT / "installer.iss")])
    setup_exe = installer_dir / "MOSSStudioLocal-Setup.exe"
    if not setup_exe.is_file():
        raise FileNotFoundError(f"ISCC completed but installer was not created: {setup_exe}")
    print(f"\n>>> SUCCESS! Inno Setup Installer created at:\n{setup_exe} ({setup_exe.stat().st_size / (1024*1024):.1f} MB)")

    print("\n=== BUILD PROCESS COMPLETED SUCCESSFULLY! ===")

if __name__ == "__main__":
    main()

