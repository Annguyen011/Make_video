"""Batch CSV/JSON import: row-by-row validation, then atomic enqueue.

No partial enqueue unless the user explicitly selects valid rows. Voice sample
paths are never accepted: only approved voice profile IDs.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path


from ..config import AppConfig
from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import (
    ASPECT_RATIOS,
    AssetRole,
    AudioMode,
    VisualMode,
    required_roles,
)
from ..domain.scene import SceneInput
from ..infrastructure.db.models import Batch, VoiceProfile
from ..infrastructure.db.session import Database
from ..infrastructure.providers.registry import ProviderRegistry
from ..infrastructure.storage.paths import WorkspaceLayout, resolve_import_path
from .assets import AssetService
from .dag import PlanEntry, plan_single_clip
from .queue import QueueService

V3_CSV_COLUMNS = [
    "scene_name",
    "mode",
    "prompt",
    "start_image",
    "end_image",
    "subject_image",
    "background_image",
    "source_video",
    "motion_video",
    "reference_images_json",
    "narration_text",
    "voice_profile_id",
    "provider",
    "aspect_ratio",
    "duration_ms",
    "seed",
]
LEGACY_CSV_COLUMNS = [
    "image",
    "prompt",
    "negative_prompt",
    "mode",
    "provider_id",
    "aspect_ratio",
    "preset",
    "native_duration_ms",
    "seed",
    "export_preset",
]
_ROLE_FIELDS = {
    "start_image": AssetRole.START_IMAGE,
    "end_image": AssetRole.END_IMAGE,
    "subject_image": AssetRole.SUBJECT_IMAGE,
    "background_image": AssetRole.REFERENCE_IMAGE,
    "source_video": AssetRole.SOURCE_VIDEO,
    "motion_video": AssetRole.MOTION_VIDEO,
}


@dataclass
class BatchRow:
    index: int
    raw: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    role_paths: dict[AssetRole, list[str]] = field(default_factory=dict)
    parsed: dict = field(default_factory=dict)
    import_root: Path | None = None

    @property
    def valid(self) -> bool:
        return not self.errors

    @property
    def summary(self) -> str:
        if self.errors:
            return "; ".join(self.errors)
        return f"{self.parsed.get('mode')} – {str(self.parsed.get('prompt', ''))[:40]}"


@dataclass
class BatchDTO:
    id: str
    name: str
    status: str
    task_ids: list[str]
    rows_total: int
    rows_valid: int


class BatchService:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        queue: QueueService,
        providers: ProviderRegistry,
        assets: AssetService,
        config: AppConfig,
    ) -> None:
        self.db = db
        self.layout = layout
        self.queue = queue
        self.providers = providers
        self.assets = assets
        self.config = config

    @property
    def supported_modes(self) -> set[VisualMode]:
        return self.providers.supported_modes()

    # -- preview -------------------------------------------------------
    def preview_csv(self, text: str, import_root: Path) -> list[BatchRow]:
        reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
        if reader.fieldnames is None:
            raise err(ErrorCode.INVALID_INPUT, "CSV không có header.")
        fields = [f.strip() for f in reader.fieldnames]
        if "scene_name" in fields and "mode" in fields:
            rows = list(reader)
            parsed = [self._parse_v3_row(i, row, import_root) for i, row in enumerate(rows)]
        elif "image" in fields and "prompt" in fields:
            rows = list(reader)
            parsed = [self._parse_legacy_row(i, row, import_root) for i, row in enumerate(rows)]
        else:
            raise err(
                ErrorCode.INVALID_INPUT,
                "Header CSV không hợp lệ. Cần cột V3 (scene_name,mode,prompt,...) hoặc legacy (image,prompt,...).",
            )
        if len(parsed) > self.config.max_batch_size:
            raise err(
                ErrorCode.INVALID_INPUT,
                f"Lô vượt quá {self.config.max_batch_size} dòng.",
                "Chia nhỏ tệp hoặc tăng giới hạn có xác nhận.",
            )
        for row in parsed:
            row.import_root = Path(import_root)
        return parsed

    def preview_json(self, text: str, import_root: Path) -> list[BatchRow]:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise err(ErrorCode.INVALID_INPUT, f"JSON không hợp lệ: {exc.msg}") from exc
        if isinstance(data, dict) and "scenes" in data:
            items = data["scenes"]
        elif isinstance(data, list):
            items = data
        else:
            raise err(ErrorCode.INVALID_INPUT, "JSON phải là mảng scene hoặc object có 'scenes'.")
        if len(items) > self.config.max_batch_size:
            raise err(ErrorCode.INVALID_INPUT, f"Lô vượt quá {self.config.max_batch_size} dòng.")
        if any(isinstance(i, dict) and "assets" in i for i in items):
            parsed = [self._parse_project_scene_row(i, item, import_root) for i, item in enumerate(items)]
        else:
            parsed = [self._parse_v3_row(i, item, import_root) for i, item in enumerate(items)]
        for row in parsed:
            row.import_root = Path(import_root)
        return parsed

    def preview_file(self, path: Path, import_root: Path) -> list[BatchRow]:
        text = Path(path).read_text(encoding="utf-8-sig")
        if Path(path).suffix.lower() == ".json":
            return self.preview_json(text, import_root)
        return self.preview_csv(text, import_root)

    # -- row parsers ---------------------------------------------------
    def _base_checks(self, row: BatchRow) -> None:
        mode_raw = (row.raw.get("mode") or "").strip()
        if not mode_raw:
            row.errors.append("Thiếu mode")
            return
        try:
            mode = VisualMode(mode_raw)
        except ValueError:
            row.errors.append(f"Mode không hợp lệ: {mode_raw}")
            return
        prompt = (row.raw.get("prompt") or "").strip()
        if not prompt:
            row.errors.append("Thiếu prompt")
        elif len(prompt) > 8000:
            row.errors.append("Prompt vượt 8000 ký tự")
        aspect = (row.raw.get("aspect_ratio") or "9:16").strip()
        if aspect not in ASPECT_RATIOS:
            row.errors.append(f"aspect_ratio không hợp lệ: {aspect}")
        duration = self._int_or_none(row.raw.get("duration_ms"), "duration_ms", row)
        seed = self._int_or_none(row.raw.get("seed"), "seed", row)
        if duration is not None and duration <= 0:
            row.errors.append("duration_ms phải > 0")
        if seed is not None and seed < 0:
            row.errors.append("seed phải >= 0")
        row.parsed.update(
            {
                "mode": mode_raw,
                "prompt": prompt,
                "aspect_ratio": aspect,
                "duration_ms": duration,
                "seed": seed,
                "negative_prompt": (row.raw.get("negative_prompt") or None),
                "provider": (row.raw.get("provider") or row.raw.get("provider_id") or "auto"),
                "scene_name": row.raw.get("scene_name") or f"Dòng {row.index + 1}",
            }
        )
        missing = [r.value for r in required_roles(mode) if r not in row.role_paths]
        if missing:
            row.errors.append(f"Mode {mode_raw} thiếu asset: {', '.join(missing)}")

    def _resolve_role(
        self, row: BatchRow, role: AssetRole, value: str, import_root: Path
    ) -> None:
        value = (value or "").strip()
        if not value:
            return
        try:
            path = resolve_import_path(import_root, value)
        except StudioError as exc:
            row.errors.append(f"{role.value}: {exc.message_vi}")
            return
        if not path.is_file():
            row.errors.append(f"{role.value}: thiếu tệp {value}")
            return
        row.role_paths.setdefault(role, []).append(value)

    def _voice_check(self, row: BatchRow, value: str | None) -> None:
        if not value:
            return
        try:
            uuid.UUID(value)
        except ValueError:
            row.errors.append("voice_profile_id phải là UUID của profile đã duyệt (không nhận đường dẫn mẫu giọng).")
            return
        with self.db.session() as session:
            profile = session.get(VoiceProfile, value)
        if profile is None:
            row.errors.append("voice_profile_id không tồn tại")
        elif profile.state != "approved":
            row.errors.append("voice profile chưa được duyệt")

    def _parse_v3_row(self, index: int, raw: dict, import_root: Path) -> BatchRow:
        if any(v is None for v in raw.values()):
            row = BatchRow(index=index, raw={k: (v or "") for k, v in raw.items()})
            row.errors.append("Dòng thiếu cột so với header")
            return row
        row = BatchRow(index=index, raw={k: (v if v is not None else "") for k, v in raw.items()})
        for field_name, role in _ROLE_FIELDS.items():
            self._resolve_role(row, role, str(row.raw.get(field_name) or ""), import_root)
        refs_raw = row.raw.get("reference_images_json")
        if refs_raw:
            try:
                refs = json.loads(refs_raw) if isinstance(refs_raw, str) else refs_raw
                if not isinstance(refs, list):
                    raise ValueError
            except (json.JSONDecodeError, ValueError):
                row.errors.append("reference_images_json phải là mảng JSON đường dẫn")
                refs = []
            for ref in refs:
                self._resolve_role(row, AssetRole.REFERENCE_IMAGE, str(ref), import_root)
        self._voice_check(row, (row.raw.get("voice_profile_id") or "").strip() or None)
        self._base_checks(row)
        return row

    def _parse_legacy_row(self, index: int, raw: dict, import_root: Path) -> BatchRow:
        mapped = dict(raw)
        mapped.setdefault("mode", "i2v")
        mapped["duration_ms"] = mapped.get("native_duration_ms")
        row = BatchRow(index=index, raw={k: (v if v is not None else "") for k, v in mapped.items()})
        self._resolve_role(row, AssetRole.START_IMAGE, str(mapped.get("image") or ""), import_root)
        self._base_checks(row)
        return row

    def _parse_project_scene_row(self, index: int, item: dict, import_root: Path) -> BatchRow:
        flat = {
            "scene_name": item.get("name"),
            "mode": item.get("mode"),
            "prompt": item.get("prompt"),
            "negative_prompt": item.get("negative_prompt"),
            "narration_text": item.get("narration_text"),
            "voice_profile_id": item.get("voice_profile_id"),
            "provider": item.get("provider"),
            "aspect_ratio": item.get("aspect_ratio"),
            "duration_ms": item.get("duration_ms"),
            "seed": item.get("seed"),
        }
        row = BatchRow(index=index, raw=flat)
        for role_name, paths in (item.get("assets") or {}).items():
            role = {
                "start_image": AssetRole.START_IMAGE,
                "end_image": AssetRole.END_IMAGE,
                "subject_image": AssetRole.SUBJECT_IMAGE,
                "background_image": AssetRole.REFERENCE_IMAGE,
                "source_video": AssetRole.SOURCE_VIDEO,
                "motion_video": AssetRole.MOTION_VIDEO,
                "reference_images": AssetRole.REFERENCE_IMAGE,
                "mask": AssetRole.MASK,
            }.get(role_name)
            if role is None:
                row.errors.append(f"Asset role không hỗ trợ: {role_name}")
                continue
            for path in paths:
                self._resolve_role(row, role, str(path), import_root)
        self._voice_check(row, flat.get("voice_profile_id") or None)
        self._base_checks(row)
        return row

    @staticmethod
    def _int_or_none(value, field_name: str, row: BatchRow) -> int | None:
        if value is None or str(value).strip() == "":
            return None
        try:
            return int(str(value).strip())
        except ValueError:
            row.errors.append(f"{field_name} phải là số nguyên")
            return None

    # -- enqueue -------------------------------------------------------
    def enqueue(self, name: str, rows: list[BatchRow]) -> BatchDTO:
        valid = [r for r in rows if r.valid]
        if not valid:
            raise err(ErrorCode.INVALID_INPUT, "Không có dòng hợp lệ để chạy.")
        for row in valid:
            mode = VisualMode(row.parsed["mode"])
            if mode not in self.supported_modes:
                raise StudioError(
                    code=ErrorCode.UNSUPPORTED_MODE,
                    message_vi=f"Dòng {row.index + 1}: chưa có engine cho mode {mode.value}.",
                    next_action="Thiết lập workflow profile tương ứng hoặc bỏ dòng này.",
                )
        batch_id = str(uuid.uuid4())
        entries: list[PlanEntry] = []
        with self.db.session() as session:
            session.add(
                Batch(
                    id=batch_id,
                    name=name,
                    mode="batch",
                    defaults_json={},
                    status="QUEUED",
                    paused=False,
                )
            )
            session.flush()
        for row in valid:
            roles: dict[AssetRole, list[str]] = {}
            for role, paths in row.role_paths.items():
                if row.import_root is None:
                    raise err(ErrorCode.INVALID_INPUT, "Thiếu import root cho batch.")
                roles[role] = [
                    self.assets.import_file(resolve_import_path(row.import_root, p)).id
                    for p in paths
                ]
            scene = SceneInput(
                ordinal=row.index,
                mode=VisualMode(row.parsed["mode"]),
                prompt=row.parsed["prompt"],
                negative_prompt=row.parsed.get("negative_prompt"),
                asset_roles=roles,
                requested_duration_ms=row.parsed.get("duration_ms"),
                aspect_ratio=row.parsed["aspect_ratio"],
                seed=row.parsed.get("seed"),
                provider_preference=row.parsed.get("provider") or "auto",
                narration_text=(row.raw.get("narration_text") or None),
                voice_profile_id=(row.raw.get("voice_profile_id") or None),
                audio_mode=(
                    AudioMode.PRESET
                    if (row.raw.get("narration_text") or "").strip()
                    and (row.raw.get("voice_profile_id") or "").strip()
                    else AudioMode.NONE
                ),
                settings_json={"display_name": row.parsed.get("scene_name")},
            )
            planned = plan_single_clip(
                scene,
                supported_modes=self.supported_modes,
                speech_available=bool(self.providers.speech),
                prefix=f"r{row.index}",
            )
            for entry in planned:
                entry.batch_id = batch_id
            entries.extend(planned)
        created = self.queue.enqueue_plan([e.as_enqueue_dict() for e in entries])
        return BatchDTO(
            id=batch_id,
            name=name,
            status="QUEUED",
            task_ids=[dto.id for dto in created.values()],
            rows_total=len(rows),
            rows_valid=len(valid),
        )
