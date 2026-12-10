"""Voice profiles and consent gating (V3 §8.3).

Cloning without attested consent is impossible. Revocation blocks queued
syntheses, invalidates the profile and cancels pending clone tasks.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select

from ..config import AppConfig
from ..domain.errors import ErrorCode, err
from ..domain.models import TaskState, VoiceProfileKind, VoiceProfileState
from ..infrastructure.db.models import Task, VoiceConsent, VoiceProfile
from ..infrastructure.db.session import Database
from ..infrastructure.media.probe import probe_media
from ..infrastructure.providers.registry import ProviderRegistry
from ..infrastructure.storage.paths import WorkspaceLayout
from .assets import AssetService


@dataclass(frozen=True)
class VoiceProfileDTO:
    id: str
    kind: str
    engine_profile_id: str
    preset_id: str | None
    reference_asset_id: str | None
    consent_id: str | None
    state: str
    revision: int
    checksum: str | None
    transcript: str | None


@dataclass(frozen=True)
class ConsentDTO:
    id: str
    scope: str
    owner_label: str | None
    attested_by_user: bool
    allowed_use: str
    granted_at: datetime
    revoked_at: datetime | None
    retention_days: int | None


class VoiceService:
    def __init__(
        self,
        db: Database,
        layout: WorkspaceLayout,
        config: AppConfig,
        providers: ProviderRegistry,
        assets: AssetService,
    ) -> None:
        self.db = db
        self.layout = layout
        self.config = config
        self.providers = providers
        self.assets = assets

    # -- consents ------------------------------------------------------
    def create_consent(
        self,
        *,
        scope: str,
        allowed_use: str,
        attested_by_user: bool,
        owner_label: str | None = None,
        evidence_asset_id: str | None = None,
        retention_days: int | None = None,
    ) -> ConsentDTO:
        if not attested_by_user:
            raise err(
                ErrorCode.VOICE_CONSENT_REQUIRED,
                "Cần xác nhận bạn có quyền sử dụng giọng nói này.",
                "Chỉ clone giọng của bạn hoặc người đã đồng ý rõ ràng.",
            )
        if not scope.strip() or not allowed_use.strip():
            raise err(ErrorCode.INVALID_INPUT, "Consent cần phạm vi và mục đích sử dụng.")
        with self.db.session() as session:
            row = VoiceConsent(
                scope=scope.strip(),
                owner_label=owner_label,
                attested_by_user=True,
                allowed_use=allowed_use.strip(),
                evidence_asset_id=evidence_asset_id,
                retention_days=retention_days,
            )
            session.add(row)
            session.flush()
            return ConsentDTO(
                id=row.id,
                scope=row.scope,
                owner_label=row.owner_label,
                attested_by_user=row.attested_by_user,
                allowed_use=row.allowed_use,
                granted_at=row.granted_at,
                revoked_at=None,
                retention_days=row.retention_days,
            )

    def revoke_consent(self, consent_id: str) -> int:
        revoked_profiles = 0
        with self.db.session() as session:
            consent = session.get(VoiceConsent, consent_id)
            if consent is None:
                raise err(ErrorCode.NOT_FOUND, "Consent không tồn tại.")
            consent.revoked_at = datetime.now(timezone.utc)
            profiles = list(
                session.scalars(select(VoiceProfile).where(VoiceProfile.consent_id == consent_id))
            )
            for profile in profiles:
                profile.state = VoiceProfileState.REVOKED.value
                revoked_profiles += 1
            terminal = [
                TaskState.SUCCEEDED.value,
                TaskState.FAILED.value,
                TaskState.CANCELLED.value,
            ]
            pending = list(
                session.scalars(select(Task).where(Task.kind == "TTS", Task.state.notin_(terminal)))
            )
            profile_ids = {p.id for p in profiles}
            for task in pending:
                if (task.request_json or {}).get("voice_profile_id") in profile_ids:
                    task.state = TaskState.CANCELLED.value
                    task.version += 1
        self._invalidate_cache(profile_ids)
        return revoked_profiles

    def _invalidate_cache(self, profile_ids: set[str]) -> None:
        cache_root = self.layout.root / "voice" / "cache"
        if not cache_root.exists():
            return
        for path in cache_root.rglob("*"):
            if path.is_file() and any(pid in path.name for pid in profile_ids):
                path.unlink(missing_ok=True)

    # -- profiles ------------------------------------------------------
    def create_preset_profile(self, engine_profile_id: str, preset_id: str) -> VoiceProfileDTO:
        if not preset_id.strip():
            raise err(ErrorCode.INVALID_INPUT, "Thiếu preset giọng đọc.")
        with self.db.session() as session:
            row = VoiceProfile(
                kind=VoiceProfileKind.PRESET.value,
                engine_profile_id=engine_profile_id,
                preset_id=preset_id,
                state=VoiceProfileState.APPROVED.value,
            )
            session.add(row)
            session.flush()
            return _profile_dto(row)

    def create_clone_profile(
        self,
        *,
        engine_profile_id: str,
        reference_asset_id: str,
        consent_id: str,
        transcript: str | None = None,
    ) -> VoiceProfileDTO:
        reference = self.assets.get(reference_asset_id)
        if reference.kind != "audio":
            raise err(ErrorCode.VOICE_SAMPLE_INVALID, "Mẫu giọng phải là tệp audio.")
        info = probe_media(reference.absolute_path)
        if info.audio is None:
            raise err(ErrorCode.VOICE_SAMPLE_INVALID, "Mẫu giọng không có luồng audio hợp lệ.")
        if info.duration_ms < 1000:
            raise err(
                ErrorCode.VOICE_SAMPLE_INVALID,
                f"Mẫu giọng quá ngắn ({info.duration_ms} ms). Cần tối thiểu 1 giây.",
                "Ghi lại đoạn nói rõ ràng 3–8 giây, không tạp âm.",
            )
        if info.duration_ms > 60_000:
            raise err(
                ErrorCode.VOICE_SAMPLE_INVALID,
                "Mẫu giọng quá dài (tối đa 60 giây).",
                "Cắt một đoạn sạch 3–8 giây.",
            )
        with self.db.session() as session:
            consent = session.get(VoiceConsent, consent_id)
            if consent is None or not consent.attested_by_user:
                raise err(
                    ErrorCode.VOICE_CONSENT_REQUIRED,
                    "Thiếu consent hợp lệ cho mẫu giọng.",
                )
            if consent.revoked_at is not None:
                raise err(ErrorCode.VOICE_CONSENT_REVOKED, "Consent đã bị thu hồi.")
            row = VoiceProfile(
                kind=VoiceProfileKind.CLONE.value,
                engine_profile_id=engine_profile_id,
                reference_asset_id=reference_asset_id,
                transcript=transcript,
                consent_id=consent_id,
                checksum=reference.sha256,
                state=VoiceProfileState.PENDING_APPROVAL.value,
            )
            session.add(row)
            session.flush()
            return _profile_dto(row)

    def approve_profile(self, profile_id: str) -> VoiceProfileDTO:
        with self.db.session() as session:
            row = session.get(VoiceProfile, profile_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Voice profile không tồn tại.")
            if row.kind == VoiceProfileKind.CLONE.value and row.consent_id:
                consent = session.get(VoiceConsent, row.consent_id)
                if consent is None or consent.revoked_at is not None:
                    raise err(ErrorCode.VOICE_CONSENT_REVOKED, "Consent đã thu hồi.")
            row.state = VoiceProfileState.APPROVED.value
            row.revision += 1
            session.flush()
            return _profile_dto(row)

    def revoke_profile(self, profile_id: str) -> None:
        with self.db.session() as session:
            row = session.get(VoiceProfile, profile_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Voice profile không tồn tại.")
            consent_id = row.consent_id
        if consent_id:
            self.revoke_consent(consent_id)
        with self.db.session() as session:
            row = session.get(VoiceProfile, profile_id)
            if row is not None:
                row.state = VoiceProfileState.REVOKED.value
                row.revision += 1

    def get_profile(self, profile_id: str) -> VoiceProfileDTO:
        with self.db.session() as session:
            row = session.get(VoiceProfile, profile_id)
            if row is None:
                raise err(ErrorCode.NOT_FOUND, "Voice profile không tồn tại.")
            return _profile_dto(row)

    def list_profiles(self) -> list[VoiceProfileDTO]:
        with self.db.session() as session:
            return [_profile_dto(r) for r in session.scalars(select(VoiceProfile))]

    def list_consents(self) -> list[ConsentDTO]:
        with self.db.session() as session:
            return [
                ConsentDTO(
                    id=r.id,
                    scope=r.scope,
                    owner_label=r.owner_label,
                    attested_by_user=r.attested_by_user,
                    allowed_use=r.allowed_use,
                    granted_at=r.granted_at,
                    revoked_at=r.revoked_at,
                    retention_days=r.retention_days,
                )
                for r in session.scalars(select(VoiceConsent))
            ]

    # -- execution gate ------------------------------------------------
    def assert_can_synthesize(self, profile_id: str | None) -> None:
        if not profile_id:
            return
        with self.db.session() as session:
            profile = session.get(VoiceProfile, profile_id)
            if profile is None:
                raise err(ErrorCode.NOT_FOUND, "Voice profile không tồn tại.")
            if profile.state == VoiceProfileState.REVOKED.value:
                raise err(ErrorCode.VOICE_CONSENT_REVOKED, "Voice profile đã bị thu hồi.")
            if profile.state != VoiceProfileState.APPROVED.value:
                raise err(
                    ErrorCode.VOICE_CONSENT_REQUIRED,
                    "Voice profile chưa được duyệt.",
                    "Nghe thử và duyệt profile trước khi dùng.",
                )
            if profile.kind == VoiceProfileKind.CLONE.value:
                consent = (
                    session.get(VoiceConsent, profile.consent_id) if profile.consent_id else None
                )
                if consent is None or consent.revoked_at is not None:
                    raise err(
                        ErrorCode.VOICE_CONSENT_REVOKED,
                        "Consent của profile đã bị thu hồi.",
                    )


def _profile_dto(row: VoiceProfile) -> VoiceProfileDTO:
    return VoiceProfileDTO(
        id=row.id,
        kind=row.kind,
        engine_profile_id=row.engine_profile_id,
        preset_id=row.preset_id,
        reference_asset_id=row.reference_asset_id,
        consent_id=row.consent_id,
        state=row.state,
        revision=row.revision,
        checksum=row.checksum,
        transcript=row.transcript,
    )
