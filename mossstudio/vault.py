from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"MOSSVLT1"
CHECK_TEXT = b"MOSS Studio Local vault password check v1"


def _derive(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode("utf-8"))


class VaultStore:
    """Password-derived AES-GCM albums; filenames and image metadata are encrypted too."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def album_ids(self) -> list[str]:
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and re.fullmatch(r"[0-9a-f]{32}", p.name) and (p / "album.seal").is_file())

    def create_album(self, name: str, password: str) -> "VaultAlbum":
        if len(password) < 8:
            raise ValueError("Passcode must contain at least 8 characters.")
        name = name.strip()
        if not name:
            raise ValueError("Enter a folder name.")
        album_id = uuid.uuid4().hex
        directory = self.root / album_id
        directory.mkdir()
        salt = secrets.token_bytes(16)
        key = _derive(password, salt)
        nonce = secrets.token_bytes(12)
        check = AESGCM(key).encrypt(nonce, CHECK_TEXT, ("check:" + album_id).encode())
        seal = {"version": 1, "salt": base64.b64encode(salt).decode(), "nonce": base64.b64encode(nonce).decode(), "check": base64.b64encode(check).decode()}
        (directory / "album.seal").write_text(json.dumps(seal), encoding="utf-8")
        album = VaultAlbum(directory, album_id, key)
        album._write_index({"name": name, "images": []})
        return album

    def unlock(self, album_id: str, password: str) -> "VaultAlbum":
        if not re.fullmatch(r"[0-9a-f]{32}", album_id):
            raise ValueError("Invalid folder identifier.")
        directory = self.root / album_id
        seal = json.loads((directory / "album.seal").read_text(encoding="utf-8"))
        salt = base64.b64decode(seal["salt"], validate=True)
        key = _derive(password, salt)
        try:
            check = AESGCM(key).decrypt(base64.b64decode(seal["nonce"], validate=True), base64.b64decode(seal["check"], validate=True), ("check:" + album_id).encode())
            if check != CHECK_TEXT:
                raise InvalidTag
        except (InvalidTag, ValueError):
            raise ValueError("Incorrect passcode or damaged folder data.") from None
        return VaultAlbum(directory, album_id, key)

    def delete_album(self, album_id: str, password: str) -> None:
        """Delete one encrypted album only after validating its passcode."""
        album = self.unlock(album_id, password)
        directory = album.directory.resolve()
        root = self.root.resolve()
        if directory.parent != root or not re.fullmatch(r"[0-9a-f]{32}", album_id):
            raise ValueError("Invalid protected folder location.")
        shutil.rmtree(directory)


class VaultAlbum:
    def __init__(self, directory: Path, album_id: str, key: bytes):
        self.directory = Path(directory)
        self.album_id = album_id
        self.key = key
        self._aes = AESGCM(key)

    @property
    def aad(self) -> bytes:
        return ("MOSS-vault:" + self.album_id).encode("ascii")

    def _read_index(self) -> dict:
        raw = (self.directory / "album.data").read_bytes()
        if not raw.startswith(MAGIC) or len(raw) < len(MAGIC) + 12 + 16:
            raise ValueError("Private folder data is incomplete or damaged.")
        nonce = raw[len(MAGIC):len(MAGIC) + 12]
        plain = self._aes.decrypt(nonce, raw[len(MAGIC) + 12:], self.aad + b":index")
        return json.loads(plain.decode("utf-8"))

    def _write_index(self, index: dict) -> None:
        nonce = secrets.token_bytes(12)
        plain = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        encrypted = MAGIC + nonce + self._aes.encrypt(nonce, plain, self.aad + b":index")
        tmp = self.directory / "album.data.tmp"
        tmp.write_bytes(encrypted)
        tmp.replace(self.directory / "album.data")

    @property
    def name(self) -> str:
        return self._read_index()["name"]

    def images(self) -> list[dict]:
        return list(self._read_index().get("images", []))

    def rename(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Enter a folder name.")
        index = self._read_index()
        index["name"] = name
        self._write_index(index)

    def add_image(self, data: bytes, original_name: str, details: dict | None = None) -> dict:
        if not data.startswith(b"\x89PNG\r\n\x1a\n") and not data.startswith(b"\xff\xd8\xff") and not data.startswith(b"RIFF"):
            raise ValueError("File is not a valid PNG, JPEG, or WebP image.")
        index = self._read_index()
        image_id = uuid.uuid4().hex
        nonce = secrets.token_bytes(12)
        aad = self.aad + b":image:" + image_id.encode("ascii")
        encrypted = MAGIC + nonce + self._aes.encrypt(nonce, data, aad)
        target = self.directory / (image_id + ".mossenc")
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(encrypted)
        tmp.replace(target)
        record = {"id": image_id, "file": target.name, "name": Path(original_name).name, "created": int(__import__("time").time()), **(details or {})}
        index.setdefault("images", []).append(record)
        try:
            self._write_index(index)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return record

    def read_image(self, image_id: str) -> bytes:
        if not re.fullmatch(r"[0-9a-f]{32}", image_id):
            raise ValueError("Invalid image identifier.")
        record = next((x for x in self.images() if x["id"] == image_id), None)
        if not record:
            raise ValueError("Image is not in this folder.")
        raw = (self.directory / record["file"]).read_bytes()
        if not raw.startswith(MAGIC) or len(raw) < len(MAGIC) + 12 + 16:
            raise ValueError("Encrypted image file is damaged.")
        nonce = raw[len(MAGIC):len(MAGIC) + 12]
        aad = self.aad + b":image:" + image_id.encode("ascii")
        try:
            return self._aes.decrypt(nonce, raw[len(MAGIC) + 12:], aad)
        except InvalidTag:
            raise ValueError("Could not decrypt the image; the file is damaged or belongs to another folder.") from None

    def delete_image(self, image_id: str) -> None:
        index = self._read_index()
        matches = [x for x in index.get("images", []) if x["id"] == image_id]
        if not matches:
            return
        for record in matches:
            (self.directory / record["file"]).unlink(missing_ok=True)
        index["images"] = [x for x in index.get("images", []) if x["id"] != image_id]
        self._write_index(index)
