from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _protect(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != "nt":
        raise OSError("Telegram credentials are protected with Windows DPAPI and this feature requires Windows.")
    source_buffer = ctypes.create_string_buffer(data)
    source = _DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_byte)))
    output = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if decrypt:
        function=crypt32.CryptUnprotectData
        function.argtypes=[ctypes.POINTER(_DataBlob),ctypes.POINTER(wintypes.LPWSTR),ctypes.POINTER(_DataBlob),wintypes.LPVOID,wintypes.LPVOID,wintypes.DWORD,ctypes.POINTER(_DataBlob)]
        function.restype=wintypes.BOOL
        ok = function(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output))
    else:
        function=crypt32.CryptProtectData
        function.argtypes=[ctypes.POINTER(_DataBlob),wintypes.LPCWSTR,ctypes.POINTER(_DataBlob),wintypes.LPVOID,wintypes.LPVOID,wintypes.DWORD,ctypes.POINTER(_DataBlob)]
        function.restype=wintypes.BOOL
        ok = function(ctypes.byref(source), "MOSS Studio Local Credential", None, None, None, 0, ctypes.byref(output))
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        local_free=kernel32.LocalFree
        local_free.argtypes=[wintypes.HLOCAL]
        local_free.restype=wintypes.HLOCAL
        local_free(output.pbData)


def store_token(path: Path, token: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    protected = _protect(token.strip().encode("utf-8"))
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_bytes(protected)
    temp.replace(target)


def load_token(path: Path) -> str:
    return _protect(Path(path).read_bytes(), decrypt=True).decode("utf-8")


def clear_token(path: Path) -> None:
    Path(path).unlink(missing_ok=True)
