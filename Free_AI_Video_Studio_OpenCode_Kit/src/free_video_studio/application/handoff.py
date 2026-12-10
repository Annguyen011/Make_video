"""Google Flow manual handoff (V3 §3).

The app never automates Flow: no cookies, no private API, no quota bypass. It
prepares a package (prompt + ordered media + instructions), waits for the user,
then validates an imported result with real ffprobe/hash and records that the
provider claim is user-declared.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from ..config import AppConfig
from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import AssetKind, AssetRole, SourceType
from ..domain.scene import SceneInput
from ..infrastructure.db.models import Handoff
from ..infrastructure.db.session import Database
from ..infrastructure.storage.atomic import sha256_file
from ..infrastructure.storage.paths import WorkspaceLayout
from .assets import AssetDTO, AssetService

FLOW_URL = "https://labs.google/fx/tools/flow"

ROLE_ORDER = [
    AssetRole.START_IMAGE,
    AssetRole.END_IMAGE,
    AssetRole.SUBJECT_IMAGE,
    AssetRole.SOURCE_VIDEO,
    AssetRole.MOTION_VIDEO,
    AssetRole.REFERENCE_IMAGE,
    AssetRole.MASK,
]

INSTRUCTIONS_VI = [
    "1. Mở Google Flow bằng trình duyệt và đăng nhập tài khoản của bạn.",
    "2. Chọn chế độ phù hợp (text/image/first-last/references/video/extend) theo capability bạn thấy trong Flow.",
    "3. Copy prompt trong prompt.txt; thêm ảnh/video theo đúng thứ tự trong thư mục media/ nếu chế độ yêu cầu.",
    "4. Tạo clip trong Flow, kiểm tra credit trước khi chạy (miễn phí hay không tùy tài khoản của bạn).",
    "5. Tải clip về máy, rồi dùng 'Import kết quả' trong app để chọn đúng tệp cho đúng cảnh.",
    "App không tự động thao tác Flow, không đọc cookie và không gọi API riêng.",
]


@dataclass(frozen=True)
class HandoffPackage:
    package_dir: Path
    manifest_path: Path
    prompt_path: Path
    files: list[Path]


class HandoffService:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        config: AppConfig,
        assets: AssetService,
    ) -> None:
        self.db = db
        self.layout = layout
        self.config = config
        self.assets = assets

    def create_package(self, task) -> HandoffPackage:
        scene = SceneInput.model_validate(task.request_json["scene"])
        package_dir = self.layout.root / "handoffs" / task.id
        media_dir = package_dir / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        files: list[Path] = []
        media_manifest: list[dict] = []
        position = 0
        for role in ROLE_ORDER:
            for asset_id in scene.asset_roles.get(role, []):
                dto = self.assets.get(asset_id)
                position += 1
                name = f"{position:02d}_{role.value}{dto.absolute_path.suffix.lower()}"
                target = media_dir / name
                if not target.exists() or sha256_file(target) != dto.sha256:
                    shutil.copyfile(dto.absolute_path, target)
                files.append(target)
                media_manifest.append(
                    {
                        "order": position,
                        "role": role.value,
                        "file": f"media/{name}",
                        "sha256": dto.sha256,
                        "source_asset_id": dto.id,
                    }
                )
        prompt_text = self._compose_prompt(scene)
        prompt_path = package_dir / "prompt.txt"
        prompt_path.write_text(prompt_text, encoding="utf-8")
        manifest = {
            "schema_version": 1,
            "provider": "google_flow",
            "provider_claim": "google_flow_user_declared",
            "official_url": FLOW_URL,
            "task_id": task.id,
            "scene_id": scene.id,
            "mode": scene.mode.value,
            "aspect_ratio": scene.aspect_ratio,
            "requested_duration_ms": scene.requested_duration_ms,
            "media": media_manifest,
            "instructions_vi": INSTRUCTIONS_VI,
            "cost_note": (
                "Kiểm tra credit trong Flow. App không gọi API, không đọc cookie, "
                "không tạo tài khoản và không bảo đảm miễn phí."
            ),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        manifest_path = package_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        with self.db.session() as session:
            existing = session.scalars(select(Handoff).where(Handoff.task_id == task.id)).first()
            if existing is None:
                session.add(
                    Handoff(
                        task_id=task.id,
                        package_path=self.layout.relative(package_dir),
                        provider="google_flow",
                        mode=scene.mode.value,
                    )
                )
        return HandoffPackage(
            package_dir=package_dir,
            manifest_path=manifest_path,
            prompt_path=prompt_path,
            files=files,
        )

    @staticmethod
    def _compose_prompt(scene: SceneInput) -> str:
        lines = [scene.prompt.strip()]
        if scene.motion_prompt:
            lines += ["", "MOTION:", scene.motion_prompt.strip()]
        camera = (scene.settings_json or {}).get("camera_preset")
        if camera:
            lines += ["", f"CAMERA: {camera}"]
        if scene.negative_prompt:
            lines += ["", "NEGATIVE:", scene.negative_prompt.strip()]
        if scene.requested_duration_ms:
            lines += ["", f"DURATION: khoảng {scene.requested_duration_ms / 1000:.1f} giây"]
        lines += [
            "",
            "CONTINUITY: giữ nhất quán chủ thể, trang phục, bối cảnh và ánh sáng giữa các cảnh.",
        ]
        return "\n".join(lines) + "\n"

    def get(self, task_id: str) -> dict:
        with self.db.session() as session:
            row = session.scalars(select(Handoff).where(Handoff.task_id == task_id)).first()
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Không có handoff cho task này.")
            return {
                "id": row.id,
                "task_id": row.task_id,
                "package_path": row.package_path,
                "provider": row.provider,
                "mode": row.mode,
                "imported_asset_id": row.imported_asset_id,
                "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
            }

    def import_result(
        self,
        task_id: str,
        source: Path,
        *,
        provider_claim: str = "google_flow_user_declared",
    ) -> AssetDTO:
        with self.db.session() as session:
            row = session.scalars(select(Handoff).where(Handoff.task_id == task_id)).first()
            if row is None:
                raise err(ErrorCode.FLOW_IMPORT_INVALID, "Task chưa có handoff package.")
            if row.imported_asset_id:
                raise StudioError(
                    code=ErrorCode.STATE_CONFLICT,
                    message_vi="Kết quả đã được import cho task này.",
                    next_action="Tạo handoff mới nếu muốn thay kết quả.",
                )
        # Validate it is a real video BEFORE copying anything into the library.
        from ..infrastructure.media.probe import probe_media

        try:
            info = probe_media(source, ffprobe=self.config.ffprobe_path)
        except StudioError as exc:
            raise err(
                ErrorCode.FLOW_IMPORT_INVALID,
                "Tệp import không phải video hợp lệ.",
                "Chọn đúng clip MP4/WebM đã tải từ Flow.",
            ) from exc
        if info.video is None or "image" in info.format_name or info.format_name.startswith("png"):
            raise err(
                ErrorCode.FLOW_IMPORT_INVALID,
                "Tệp import không có luồng video hợp lệ.",
                "Chọn đúng clip MP4/WebM đã tải từ Flow.",
            )
        asset = self.assets.import_file(
            source,
            source_type=SourceType.EXTERNAL_MANUAL,
            origin_meta={
                "provider_claim": provider_claim,
                "handoff_task_id": task_id,
                "origin": SourceType.EXTERNAL_MANUAL.value,
            },
        )
        if asset.kind != AssetKind.VIDEO.value:
            raise err(
                ErrorCode.FLOW_IMPORT_INVALID,
                "Tệp import không phải video hợp lệ.",
                "Chọn đúng clip đã tải từ Flow.",
            )
        with self.db.session() as session:
            row = session.scalars(select(Handoff).where(Handoff.task_id == task_id)).first()
            if row is not None:
                row.imported_asset_id = asset.id
                row.reviewed_at = datetime.now(timezone.utc)
        return asset

    def complete_import(self, task_id: str, asset_id: str, queue) -> None:
        queue.complete(
            task_id,
            [(asset_id, "video", 0)],
            effective={
                "origin": SourceType.EXTERNAL_MANUAL.value,
                "provider_claim": "google_flow_user_declared",
                "reviewed": True,
            },
        )
