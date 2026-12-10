"""ComfyUI HTTP client (documented routes only).

Routes follow the official ComfyUI server docs (verified against the installed
server version at integration time):
  GET  /system_stats, /object_info, /history/{prompt_id}, /queue, /view
  POST /upload/image, /prompt, /queue, /interrupt
No cookies, no browser session, no arbitrary command execution on the server.
"""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ...domain.errors import ErrorCode, StudioError, err


def validate_engine_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise err(
            ErrorCode.PROVIDER_UNREACHABLE,
            "URL engine không hợp lệ (cần http/https + host).",
            "Nhập ví dụ http://127.0.0.1:8188",
        )
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise err(ErrorCode.PATH_UNSAFE, "URL engine chứa thành phần không được phép.")
    host = parsed.hostname
    if host in {"0.0.0.0", "metadata.google.internal"}:
        raise err(ErrorCode.PATH_UNSAFE, "Host engine không được phép.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise err(ErrorCode.PATH_UNSAFE, "Không kết nối địa chỉ link-local/metadata.")
    except ValueError:
        pass
    return url.rstrip("/")


@dataclass
class ComfyUIClient:
    base_url: str = "http://127.0.0.1:8188"
    timeout: float = 30.0
    submit_timeout: float = 60.0
    max_download_mib: int = 1024
    client_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def __post_init__(self) -> None:
        self.base_url = validate_engine_url(self.base_url)

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            timeout=httpx.Timeout(timeout or self.timeout),
            follow_redirects=False,
        )

    @staticmethod
    def _map_transport(exc: httpx.HTTPError) -> StudioError:
        if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
            return err(
                ErrorCode.PROVIDER_UNREACHABLE,
                "Không kết nối được ComfyUI (timeout/mạng).",
                "Kiểm tra ComfyUI đang chạy và URL trong AI Models.",
                retryable=True,
            )
        return err(ErrorCode.PROVIDER_UNREACHABLE, f"Lỗi HTTP tới ComfyUI: {exc.__class__.__name__}")

    # -- read ----------------------------------------------------------
    def system_stats(self) -> dict:
        try:
            with self._client(timeout=5.0) as client:
                resp = client.get(self._url("system_stats"))
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code != 200:
            raise err(ErrorCode.PROVIDER_UNREACHABLE, f"ComfyUI trả HTTP {resp.status_code}.")
        try:
            return resp.json()
        except json.JSONDecodeError:
            return {}

    def object_info(self, class_type: str | None = None) -> dict:
        path = f"object_info/{class_type}" if class_type else "object_info"
        try:
            with self._client() as client:
                resp = client.get(self._url(path))
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code != 200:
            raise err(ErrorCode.PROVIDER_UNREACHABLE, f"object_info HTTP {resp.status_code}.")
        return resp.json()

    def queue(self) -> dict:
        try:
            with self._client() as client:
                resp = client.get(self._url("queue"))
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code != 200:
            raise err(ErrorCode.PROVIDER_UNREACHABLE, f"queue HTTP {resp.status_code}.")
        return resp.json()

    def history(self, prompt_id: str) -> dict:
        try:
            with self._client() as client:
                resp = client.get(self._url(f"history/{prompt_id}"))
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code != 200:
            raise err(ErrorCode.PROVIDER_UNREACHABLE, f"history HTTP {resp.status_code}.")
        data = resp.json()
        return data.get(prompt_id, {})

    # -- write ---------------------------------------------------------
    def upload_image(self, path: Path, *, name: str | None = None) -> dict:
        path = Path(path)
        if not path.is_file():
            raise err(ErrorCode.FILE_MISSING, f"Không thấy ảnh để upload: {path.name}")
        upload_name = name or f"{uuid.uuid4().hex}{path.suffix.lower()}"
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            with self._client(timeout=120.0) as client:
                with open(path, "rb") as fh:
                    resp = client.post(
                        self._url("upload/image"),
                        files={"image": (upload_name, fh, mime)},
                        data={"type": "input", "overwrite": "false"},
                    )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code != 200:
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Upload ảnh thất bại (HTTP {resp.status_code}).",
                "Kiểm tra ComfyUI và tên tệp.",
            )
        data = resp.json()
        name_out = data.get("name")
        if not name_out:
            raise err(ErrorCode.WORKFLOW_INVALID, "ComfyUI không trả về tên ảnh đã upload.")
        return {
            "name": name_out,
            "subfolder": data.get("subfolder", ""),
            "type": data.get("type", "input"),
        }

    def submit_prompt(self, graph: dict) -> str:
        payload = {"prompt": graph, "client_id": self.client_id}
        try:
            with self._client(timeout=self.submit_timeout) as client:
                resp = client.post(self._url("prompt"), json=payload)
        except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.WriteTimeout) as exc:
            # The server may have accepted the prompt: never blind-resubmit.
            raise StudioError(
                code=ErrorCode.SUBMISSION_UNKNOWN,
                message_vi="Không rõ ComfyUI đã nhận prompt hay chưa (timeout).",
                next_action="Đối chiếu /queue và /history trước khi gửi lại.",
            ) from exc
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if resp.status_code == 400:
            detail = ""
            try:
                data = resp.json()
                node_errors = data.get("node_errors") or {}
                detail = "; ".join(
                    f"{node}: {', '.join(e.get('message', '') for e in errs.get('errors', []))}"
                    for node, errs in list(node_errors.items())[:3]
                ) or str(data.get("error", ""))[:300]
            except json.JSONDecodeError:
                detail = "HTTP 400"
            raise StudioError(
                code=ErrorCode.WORKFLOW_INVALID,
                message_vi=f"ComfyUI từ chối workflow: {detail}",
                next_action="Kiểm tra binding/model/node trong AI Models.",
            )
        if resp.status_code != 200:
            raise err(
                ErrorCode.PROVIDER_UNREACHABLE, f"POST /prompt trả HTTP {resp.status_code}."
            )
        data = resp.json()
        if data.get("node_errors"):
            summary = "; ".join(
                f"{node}: {len(errs.get('errors', []))} lỗi"
                for node, errs in list(data["node_errors"].items())[:3]
            )
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Workflow có node lỗi: {summary}",
                "Sửa binding hoặc model rồi thử lại.",
            )
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            raise err(ErrorCode.WORKFLOW_INVALID, "ComfyUI không trả prompt_id.")
        return str(prompt_id)

    def download_view(
        self,
        filename: str,
        *,
        subfolder: str = "",
        type_: str = "output",
        target: Path,
    ) -> Path:
        if not filename or filename.startswith("/") or ".." in Path(filename).parts:
            raise err(ErrorCode.PATH_UNSAFE, "Tên tệp output không hợp lệ.")
        if subfolder and ".." in Path(subfolder).parts:
            raise err(ErrorCode.PATH_UNSAFE, "Subfolder output không hợp lệ.")
        params = {"filename": filename, "subfolder": subfolder, "type": type_}
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f".{target.name}.part")
        limit = self.max_download_mib * 1024 * 1024
        total = 0
        try:
            with self._client(timeout=300.0) as client:
                with client.stream("GET", self._url("view"), params=params) as resp:
                    if resp.status_code != 200:
                        raise err(
                            ErrorCode.PROVIDER_OUTPUT_MISSING,
                            f"Không tải được output (HTTP {resp.status_code}).",
                        )
                    with open(part, "wb") as fh:
                        for chunk in resp.iter_bytes(1024 * 256):
                            total += len(chunk)
                            if total > limit:
                                raise err(
                                    ErrorCode.MEDIA_INVALID,
                                    f"Output vượt giới hạn tải {self.max_download_mib} MiB.",
                                )
                            fh.write(chunk)
        except httpx.HTTPError as exc:
            part.unlink(missing_ok=True)
            raise self._map_transport(exc) from exc
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        if total == 0:
            part.unlink(missing_ok=True)
            raise err(ErrorCode.PROVIDER_OUTPUT_MISSING, "Output rỗng.")
        os.replace(part, target)
        return target

    def delete_queue_items(self, prompt_ids: list[str]) -> bool:
        if not prompt_ids:
            return False
        try:
            with self._client() as client:
                resp = client.post(self._url("queue"), json={"delete": prompt_ids})
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        return resp.status_code == 200

    def interrupt(self) -> None:
        """Global interrupt: only call for a dedicated app-owned engine."""
        try:
            with self._client() as client:
                client.post(self._url("interrupt"))
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
