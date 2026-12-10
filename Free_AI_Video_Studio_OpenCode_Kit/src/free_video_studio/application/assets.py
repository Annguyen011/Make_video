"""Asset import, validation, hashing, storage and library queries.

Files are copied into the workspace under generated UUID names. The user's
original file is never modified. Deduplication is by SHA256 + kind and only
when the stored file still exists and matches.
"""

from __future__ import annotations

import mimetypes
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from ..config import AppConfig
from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import AssetKind, SourceType
from ..infrastructure.db.models import Asset
from ..infrastructure.db.session import Database
from ..infrastructure.media.images import normalize_image_file
from ..infrastructure.media.probe import MediaInfo, probe_media
from ..infrastructure.storage.atomic import sha256_file
from ..infrastructure.storage.paths import WorkspaceLayout

VIDEO_SUFFIXES = {".mp4", ".webm", ".mov", ".mkv", ".m4v"}
AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"}


@dataclass(frozen=True)
class AssetDTO:
    id: str
    kind: str
    relative_path: str
    absolute_path: Path
    sha256: str
    size_bytes: int
    mime: str
    width: int | None
    height: int | None
    duration_ms: int | None
    source_type: str
    origin_meta: dict
    created_at: datetime

    @classmethod
    def from_row(cls, row: Asset, root: Path) -> "AssetDTO":
        return cls(
            id=row.id,
            kind=row.kind,
            relative_path=row.relative_path,
            absolute_path=root / row.relative_path,
            sha256=row.sha256,
            size_bytes=row.size_bytes,
            mime=row.mime,
            width=row.width,
            height=row.height,
            duration_ms=row.duration_ms,
            source_type=row.source_type,
            origin_meta=row.origin_meta or {},
            created_at=row.created_at,
        )


def _sniff_kind(path: Path, probe: MediaInfo | None) -> AssetKind:
    suffix = path.suffix.lower()
    if probe is not None and probe.video_streams:
        return AssetKind.VIDEO
    if suffix in VIDEO_SUFFIXES:
        return AssetKind.VIDEO
    if suffix in AUDIO_SUFFIXES:
        return AssetKind.AUDIO
    # Content-based fallback: images open with Pillow.
    try:
        from PIL import Image

        with Image.open(path) as img:
            img.verify()
        return AssetKind.IMAGE
    except Exception:  # noqa: BLE001 - not an image
        pass
    if probe is not None and probe.audio_streams:
        return AssetKind.AUDIO
    raise err(
        ErrorCode.MEDIA_INVALID,
        f"Không nhận diện được loại tệp: {path.name}",
        "Chọn ảnh JPG/PNG/WebP, video MP4/WebM/MOV hoặc audio WAV/MP3.",
    )


class AssetService:
    def __init__(self, db: Database, layout: WorkspaceLayout, config: AppConfig) -> None:
        self.db = db
        self.layout = layout
        self.config = config

    # -- queries -------------------------------------------------------
    def get(self, asset_id: str) -> AssetDTO:
        with self.db.session() as session:
            row = session.get(Asset, asset_id)
            if row is None or row.deleted_at is not None:
                raise err(ErrorCode.NOT_FOUND, f"Không tìm thấy asset {asset_id}.")
            dto = AssetDTO.from_row(row, self.layout.root)
        if not dto.absolute_path.is_file():
            raise err(
                ErrorCode.FILE_MISSING,
                f"Tệp asset không còn trên đĩa: {dto.relative_path}",
                "Import lại hoặc render lại.",
            )
        return dto

    def list_assets(self, kind: str | None = None, limit: int = 200) -> list[AssetDTO]:
        with self.db.session() as session:
            stmt = select(Asset).where(Asset.deleted_at.is_(None))
            if kind:
                stmt = stmt.where(Asset.kind == kind)
            stmt = stmt.order_by(Asset.created_at.desc()).limit(limit)
            rows = list(session.scalars(stmt))
            return [AssetDTO.from_row(r, self.layout.root) for r in rows]

    def find_by_hash(self, sha256: str, kind: str) -> AssetDTO | None:
        with self.db.session() as session:
            row = session.scalars(
                select(Asset)
                .where(Asset.sha256 == sha256, Asset.kind == kind, Asset.deleted_at.is_(None))
                .limit(1)
            ).first()
            if row is None:
                return None
            dto = AssetDTO.from_row(row, self.layout.root)
        if dto.absolute_path.is_file() and sha256_file(dto.absolute_path) == sha256:
            return dto
        return None

    # -- import --------------------------------------------------------
    def import_file(
        self,
        source: Path | str,
        *,
        source_type: SourceType = SourceType.USER_IMPORT,
        origin_meta: dict | None = None,
    ) -> AssetDTO:
        source = Path(source).expanduser()
        if not source.is_file():
            raise err(ErrorCode.FILE_MISSING, f"Không tìm thấy tệp: {source.name}")
        if source.is_symlink():
            raise err(ErrorCode.PATH_UNSAFE, "Không nhập tệp qua symlink.")
        metadata = dict(origin_meta or {})
        metadata.setdefault("original_filename", source.name)
        suffix = source.suffix.lower()
        probe: MediaInfo | None = None
        if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            probe = probe_media(source, ffprobe=self.config.ffprobe_path)
        kind = _sniff_kind(source, probe)
        if kind == AssetKind.IMAGE:
            return self._import_image(source, source_type, metadata)
        if kind == AssetKind.VIDEO:
            return self._import_media(source, AssetKind.VIDEO, probe, source_type, metadata)
        return self._import_media(source, AssetKind.AUDIO, probe, source_type, metadata)

    def _import_image(
        self, source: Path, source_type: SourceType, origin_meta: dict
    ) -> AssetDTO:
        normalized = normalize_image_file(
            source,
            max_mib=self.config.max_image_mib,
            max_pixels=self.config.max_image_pixels,
        )
        digest = __import__("hashlib").sha256(normalized.data).hexdigest()
        existing = self.find_by_hash(digest, AssetKind.IMAGE.value)
        if existing is not None:
            return existing
        asset_id = str(uuid.uuid4())
        target = self.layout.asset_dir("image") / f"{asset_id}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(normalized.data)
        meta = dict(origin_meta)
        meta.update({"original_format": normalized.original_format, "normalized": "png"})
        return self._register(
            asset_id=asset_id,
            kind=AssetKind.IMAGE,
            path=target,
            sha256=digest,
            mime="image/png",
            width=normalized.width,
            height=normalized.height,
            duration_ms=None,
            source_type=source_type,
            origin_meta=meta,
        )

    def _import_media(
        self,
        source: Path,
        kind: AssetKind,
        probe: MediaInfo | None,
        source_type: SourceType,
        origin_meta: dict,
    ) -> AssetDTO:
        probe = probe or probe_media(source, ffprobe=self.config.ffprobe_path)
        digest = sha256_file(source)
        existing = self.find_by_hash(digest, kind.value)
        if existing is not None:
            return existing
        suffix = source.suffix.lower()
        if suffix not in VIDEO_SUFFIXES | AUDIO_SUFFIXES:
            suffix = ".mp4" if kind == AssetKind.VIDEO else ".wav"
        asset_id = str(uuid.uuid4())
        target = self.layout.asset_dir("video" if kind == AssetKind.VIDEO else "audio") / (
            asset_id + suffix
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        import shutil

        shutil.copyfile(source, target)
        if sha256_file(target) != digest:
            target.unlink(missing_ok=True)
            raise err(ErrorCode.HASH_MISMATCH, "Bản sao asset không khớp hash nguồn.")
        mime = mimetypes.guess_type(target.name)[0] or (
            "video/mp4" if kind == AssetKind.VIDEO else "audio/wav"
        )
        stream = probe.video if kind == AssetKind.VIDEO else probe.audio
        if kind == AssetKind.VIDEO and stream is None:
            target.unlink(missing_ok=True)
            raise err(ErrorCode.MEDIA_INVALID, "Tệp video không có luồng video hợp lệ.")
        return self._register(
            asset_id=asset_id,
            kind=kind,
            path=target,
            sha256=digest,
            mime=mime,
            width=stream.width if stream else None,
            height=stream.height if stream else None,
            duration_ms=probe.duration_ms,
            source_type=source_type,
            origin_meta={
                **origin_meta,
                "format": probe.format_name,
                "has_audio": bool(probe.audio_streams),
            },
        )

    def register_generated_file(
        self,
        path: Path | str,
        *,
        kind: AssetKind,
        source_type: SourceType = SourceType.AI_GENERATED,
        origin_meta: dict | None = None,
        mime: str | None = None,
    ) -> AssetDTO:
        """Register a file already written inside the workspace."""
        path = Path(path)
        if not path.is_file():
            raise err(ErrorCode.FILE_MISSING, f"Không thấy tệp để đăng ký: {path}")
        relative = self.layout.relative(path)
        digest = sha256_file(path)
        width = height = duration = None
        if kind in (AssetKind.VIDEO, AssetKind.AUDIO):
            probe = probe_media(path, ffprobe=self.config.ffprobe_path)
            duration = probe.duration_ms
            if kind == AssetKind.VIDEO:
                stream = probe.video
                if stream is None:
                    raise err(ErrorCode.MEDIA_INVALID, "Tệp video không có luồng video.")
                width, height = stream.width, stream.height
        with self.db.session() as session:
            existing = session.scalars(
                select(Asset).where(
                    Asset.relative_path == relative, Asset.deleted_at.is_(None)
                )
            ).first()
            if existing is not None:
                return AssetDTO.from_row(existing, self.layout.root)
            row = Asset(
                id=str(uuid.uuid4()),
                kind=kind.value,
                relative_path=relative,
                sha256=digest,
                size_bytes=path.stat().st_size,
                mime=mime or mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                width=width,
                height=height,
                duration_ms=duration,
                source_type=source_type.value,
                origin_meta=origin_meta or {},
            )
            session.add(row)
            session.flush()
            return AssetDTO.from_row(row, self.layout.root)

    def _register(
        self,
        *,
        asset_id: str,
        kind: AssetKind,
        path: Path,
        sha256: str,
        mime: str,
        width: int | None,
        height: int | None,
        duration_ms: int | None,
        source_type: SourceType,
        origin_meta: dict,
    ) -> AssetDTO:
        with self.db.session() as session:
            row = Asset(
                id=asset_id,
                kind=kind.value,
                relative_path=self.layout.relative(path),
                sha256=sha256,
                size_bytes=path.stat().st_size,
                mime=mime,
                width=width,
                height=height,
                duration_ms=duration_ms,
                source_type=source_type.value,
                origin_meta=origin_meta,
            )
            session.add(row)
            session.flush()
            return AssetDTO.from_row(row, self.layout.root)

    # -- deletion ------------------------------------------------------
    def delete(self, asset_id: str) -> None:
        from ..infrastructure.db.models import AssemblyItem, SceneAsset, TaskOutput, VoiceProfile

        with self.db.session() as session:
            row = session.get(Asset, asset_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Asset không tồn tại.")
            refs = 0
            refs += session.query(TaskOutput).filter_by(asset_id=asset_id).count()
            refs += session.query(SceneAsset).filter_by(asset_id=asset_id).count()
            refs += session.query(AssemblyItem).filter_by(video_asset_id=asset_id).count()
            refs += session.query(VoiceProfile).filter_by(reference_asset_id=asset_id).count()
            if refs:
                raise StudioError(
                    code=ErrorCode.STATE_CONFLICT,
                    message_vi=f"Asset đang được tham chiếu ({refs} chỗ), không thể xóa.",
                    next_action="Xóa các tham chiếu trước hoặc giữ nguyên asset.",
                )
            path = self.layout.root / row.relative_path
            row.deleted_at = datetime.now().astimezone()
            session.flush()
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            pass
