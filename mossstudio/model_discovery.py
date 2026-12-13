from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import quote, urlsplit

import requests
from PySide6.QtCore import QThread, Signal

from mossstudio.model_manager import (
    ModelManagerError,
    validate_huggingface_file_path,
    validate_huggingface_repo_id,
    validate_huggingface_revision,
)


class HubDiscoveryError(ValueError):
    pass


@dataclass(frozen=True)
class HubFile:
    path: str
    size: int | None
    sha256: str | None
    git_oid: str | None = None


@dataclass(frozen=True)
class HubRepositoryManifest:
    repository: str
    requested_revision: str
    resolved_revision: str
    gated: bool
    private: bool
    license: str | None
    files: tuple[HubFile, ...]

    @property
    def requires_auth(self) -> bool:
        return self.gated or self.private

    @property
    def requires_license(self) -> bool:
        return self.gated


class HuggingFaceRepositoryClient:
    API_ROOT = "https://huggingface.co/api/models"

    def __init__(self, session: requests.Session | None = None, timeout: float = 20) -> None:
        self.session = session or requests.Session()
        self.timeout = timeout

    def discover(
        self,
        repository: str,
        revision: str = "main",
        token: str = "",
    ) -> HubRepositoryManifest:
        try:
            repo = validate_huggingface_repo_id(repository)
            requested = validate_huggingface_revision(revision)
        except ModelManagerError as exc:
            raise HubDiscoveryError(str(exc)) from exc
        headers = {"Accept": "application/json", "User-Agent": "MOSS-Studio-Local/1.0"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        repo_path = "/".join(quote(part, safe="") for part in repo.split("/"))
        info_url = f"{self.API_ROOT}/{repo_path}"
        info = self._get_json(info_url, headers, params={"revision": requested})
        resolved = info.get("sha")
        if not isinstance(resolved, str) or not resolved:
            raise HubDiscoveryError("Hugging Face did not return an immutable commit for this revision.")
        try:
            resolved_revision = validate_huggingface_revision(resolved)
        except ModelManagerError as exc:
            raise HubDiscoveryError("Hugging Face returned an invalid immutable revision.") from exc
        gated_value = info.get("gated", False)
        gated = gated_value is True or (isinstance(gated_value, str) and gated_value.casefold() not in ("", "false", "none"))
        private = bool(info.get("private", False))
        card_data = info.get("cardData")
        license_name = card_data.get("license") if isinstance(card_data, dict) else None
        files = self._list_files(repo_path, resolved, headers)
        return HubRepositoryManifest(
            repository=repo,
            requested_revision=requested,
            resolved_revision=resolved_revision,
            gated=gated,
            private=private,
            license=str(license_name) if license_name else None,
            files=tuple(files),
        )

    def _list_files(self, repo_path: str, revision: str, headers: dict[str, str]) -> list[HubFile]:
        url = f"{self.API_ROOT}/{repo_path}/tree/{quote(revision, safe='')}"
        params: dict[str, str] | None = {"recursive": "true", "expand": "true"}
        files: list[HubFile] = []
        visited: set[str] = set()
        while url:
            if url in visited:
                raise HubDiscoveryError("Hugging Face returned a repeated pagination link.")
            visited.add(url)
            response = self._request(url, headers, params)
            next_url = ""
            try:
                try:
                    payload = response.json()
                except (ValueError, requests.JSONDecodeError) as exc:
                    raise HubDiscoveryError("Hugging Face returned invalid repository file metadata.") from exc
                if not isinstance(payload, list):
                    raise HubDiscoveryError("Hugging Face returned an unexpected repository file listing.")
                for item in payload:
                    if not isinstance(item, dict) or item.get("type") != "file":
                        continue
                    path = item.get("path")
                    if not isinstance(path, str):
                        continue
                    try:
                        path = validate_huggingface_file_path(path)
                    except ModelManagerError:
                        continue
                    lfs = item.get("lfs")
                    raw_hash = lfs.get("sha256") if isinstance(lfs, dict) else None
                    if not raw_hash and isinstance(lfs, dict):
                        lfs_oid = lfs.get("oid")
                        if isinstance(lfs_oid, str):
                            raw_hash = lfs_oid.removeprefix("sha256:")
                    size = item.get("size")
                    git_oid = item.get("oid")
                    files.append(
                        HubFile(
                            path=path,
                            size=size if type(size) is int and size >= 0 else None,
                            sha256=raw_hash.casefold() if isinstance(raw_hash, str) and re.fullmatch(r"[0-9a-fA-F]{64}", raw_hash) else None,
                            git_oid=git_oid.casefold() if isinstance(git_oid, str) and re.fullmatch(r"[0-9a-fA-F]{40}", git_oid) else None,
                        )
                    )
                next_url = response.links.get("next", {}).get("url", "")
            finally:
                response.close()
            if next_url:
                parsed = urlsplit(next_url)
                if parsed.scheme != "https" or parsed.hostname != "huggingface.co":
                    raise HubDiscoveryError("Hugging Face pagination link left the official HTTPS host.")
                url, params = next_url, None
            else:
                url = ""
        return files

    def _get_json(self, url: str, headers: dict[str, str], params: dict[str, str]) -> dict[str, object]:
        response = self._request(url, headers, params)
        try:
            payload = response.json()
        except (ValueError, requests.JSONDecodeError) as exc:
            raise HubDiscoveryError("Hugging Face returned invalid repository metadata.") from exc
        finally:
            response.close()
        if not isinstance(payload, dict):
            raise HubDiscoveryError("Hugging Face returned an unexpected repository response.")
        return payload

    def _request(self, url: str, headers: dict[str, str], params: dict[str, str] | None):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname != "huggingface.co":
            raise HubDiscoveryError("Repository metadata requests are restricted to official Hugging Face HTTPS endpoints.")
        try:
            response = self.session.get(url, headers=headers, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise HubDiscoveryError(f"Could not reach Hugging Face repository metadata: {exc}") from exc
        if response.url:
            final = urlsplit(response.url)
            if final.scheme != "https" or final.hostname != "huggingface.co":
                response.close()
                raise HubDiscoveryError("Hugging Face metadata redirected outside its official HTTPS host.")
        if 300 <= response.status_code < 400:
            response.close()
            raise HubDiscoveryError("Hugging Face returned an unexpected metadata redirect.")
        if response.status_code in (401, 403):
            response.close()
            raise HubDiscoveryError("Repository access is denied. Sign in, accept its terms on Hugging Face, and retry.")
        if response.status_code == 404:
            response.close()
            raise HubDiscoveryError("Hugging Face repository or revision was not found.")
        try:
            response.raise_for_status()
        except requests.RequestException as exc:
            response.close()
            raise HubDiscoveryError(f"Hugging Face metadata request failed (HTTP {response.status_code}).") from exc
        return response


class HuggingFaceDiscoveryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, repository: str, revision: str, token: str = "") -> None:
        super().__init__()
        self.repository = repository
        self.revision = revision
        self.token = token

    def run(self) -> None:
        try:
            manifest = HuggingFaceRepositoryClient().discover(self.repository, self.revision, self.token)
        except HubDiscoveryError as exc:
            self.failed.emit(str(exc))
        else:
            self.completed.emit(manifest)
        finally:
            self.token = ""
