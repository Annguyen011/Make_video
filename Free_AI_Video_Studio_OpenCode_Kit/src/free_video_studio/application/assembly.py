"""Compose/assembly: order, trim and concatenate clips into a final MP4.

Real FFmpeg work only. No AI badge is attached to imported or FFmpeg output.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from ..config import AppConfig
from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import AssetKind, SourceType
from ..infrastructure.db.session import Database
from ..infrastructure.media.ffmpeg import (
    concat_audio,
    concat_videos,
    create_silence_wav,
    mix_music,
    mux_narration,
    pad_audio,
    trim_video,
    validate_final,
)
from ..infrastructure.media.probe import MediaInfo, probe_media
from ..infrastructure.storage.manifest import AssetManifest, SceneManifest, write_manifest
from ..infrastructure.storage.paths import WorkspaceLayout
from .assets import AssetDTO, AssetService


@dataclass
class AssemblyItemInput:
    asset_id: str
    in_ms: int = 0
    out_ms: int | None = None
    narration_asset_id: str | None = None


@dataclass
class AssemblyOptions:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    narration_asset_id: str | None = None
    music_asset_id: str | None = None
    music_rights_approved: bool = False
    music_volume: float = 0.15
    subtitles_srt: str | None = None
    title: str = "Assembly"


@dataclass
class AssemblyResult:
    assembly_id: str
    final_asset: AssetDTO
    no_music_asset: AssetDTO | None
    srt_asset: AssetDTO | None
    duration_ms: int
    clip_durations_ms: list[int]
    manifest_path: Path
    info: MediaInfo


class AssemblyService:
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

    def render(
        self,
        items: list[AssemblyItemInput],
        options: AssemblyOptions,
    ) -> AssemblyResult:
        if not items:
            raise err(ErrorCode.INVALID_INPUT, "Chưa chọn clip nào để ghép.")
        assembly_id = str(uuid.uuid4())
        work = self.layout.root / "assemblies" / assembly_id
        work.mkdir(parents=True, exist_ok=True)
        clips = [self.assets.get(item.asset_id) for item in items]
        for clip in clips:
            if clip.kind != AssetKind.VIDEO.value:
                raise err(
                    ErrorCode.MEDIA_INVALID,
                    f"Asset {clip.id} không phải video.",
                    "Chỉ ghép các clip video.",
                )
        prepared: list[Path] = []
        clip_durations: list[int] = []
        narrations: list[str | None] = []
        for idx, (item, clip) in enumerate(zip(items, clips)):
            info = probe_media(clip.absolute_path)
            in_ms = max(0, item.in_ms)
            out_ms = item.out_ms if item.out_ms is not None else info.duration_ms
            if not (0 <= in_ms < out_ms <= info.duration_ms + 50):
                raise err(
                    ErrorCode.INVALID_INPUT,
                    f"Trim không hợp lệ cho clip {idx + 1} ({in_ms}–{out_ms} ms).",
                )
            target = work / f"clip_{idx:03d}.mp4"
            trim_video(
                clip.absolute_path,
                target,
                in_ms=in_ms,
                out_ms=min(out_ms, info.duration_ms),
                ffmpeg=self.config.ffmpeg_path,
            )
            clip_duration = probe_media(target).duration_ms
            clip_durations.append(clip_duration)
            narrations.append(item.narration_asset_id)
            prepared.append(target)
        clean = concat_videos(
            prepared,
            work / "clean.mp4",
            width=options.width,
            height=options.height,
            fps=options.fps,
            ffmpeg=self.config.ffmpeg_path,
        )
        clean_info = validate_final(clean)
        duration_ms = clean_info.duration_ms

        # Build one narration track aligned to actual clip durations so each
        # scene's speech starts exactly when its clip starts.
        voice_track: Path | None = None
        if any(narrations):
            segments: list[Path] = []
            for idx, (narration_id, clip_duration) in enumerate(
                zip(narrations, clip_durations)
            ):
                if narration_id:
                    narration = self.assets.get(narration_id)
                    narration_info = probe_media(narration.absolute_path)
                    if narration_info.duration_ms > clip_duration + 250:
                        raise StudioError(
                            code=ErrorCode.SPEECH_TOO_LONG,
                            message_vi=(
                                f"Giọng đọc cảnh {idx + 1} dài hơn clip "
                                f"({narration_info.duration_ms} ms > {clip_duration} ms). Không tự cắt lời."
                            ),
                            next_action="Rút ngắn lời đọc, kéo dài clip hoặc đổi tốc độ trong giới hạn cho phép.",
                        )
                    segments.append(
                        pad_audio(
                            narration.absolute_path,
                            work / f"voice_{idx:03d}.wav",
                            duration_ms=clip_duration,
                            ffmpeg=self.config.ffmpeg_path,
                        )
                    )
                else:
                    segments.append(
                        create_silence_wav(
                            work / f"voice_{idx:03d}.wav", duration_ms=clip_duration
                        )
                    )
            voice_track = concat_audio(
                segments, work / "narration_track.wav", ffmpeg=self.config.ffmpeg_path
            )

        narration_path: Path | None = voice_track
        if options.narration_asset_id:
            if narration_path is not None:
                raise err(
                    ErrorCode.INVALID_INPUT,
                    "Không thể vừa có giọng đọc từng cảnh vừa có giọng đọc tổng.",
                )
            narration = self.assets.get(options.narration_asset_id)
            narration_info = probe_media(narration.absolute_path)
            if narration_info.duration_ms > duration_ms + 250:
                raise StudioError(
                    code=ErrorCode.SPEECH_TOO_LONG,
                    message_vi=(
                        f"Giọng đọc dài hơn video ({narration_info.duration_ms} ms > "
                        f"{duration_ms} ms). Không tự cắt lời."
                    ),
                    next_action="Rút ngắn lời đọc, kéo dài video hoặc đổi tốc độ trong giới hạn cho phép.",
                )
            narration_path = narration.absolute_path

        voiced = clean
        if narration_path is not None:
            voiced = mux_narration(
                clean,
                narration_path,
                work / "voiced.mp4",
                video_duration_ms=duration_ms,
                ffmpeg=self.config.ffmpeg_path,
            )

        final = voiced
        no_music = voiced
        if options.music_asset_id:
            if not options.music_rights_approved:
                raise StudioError(
                    code=ErrorCode.AUDIO_RIGHTS_UNVERIFIED,
                    message_vi="Nhạc chưa được duyệt quyền sử dụng.",
                    next_action="Duyệt quyền trong mục Âm thanh hoặc xuất bản không nhạc.",
                )
            music = self.assets.get(options.music_asset_id)
            final = mix_music(
                voiced,
                music.absolute_path,
                work / "with_music.mp4",
                music_volume=options.music_volume,
                ffmpeg=self.config.ffmpeg_path,
            )
        final_info = validate_final(final)
        validate_final(no_music)

        srt_asset: AssetDTO | None = None
        if options.subtitles_srt:
            srt_path = work / "subtitles.srt"
            srt_path.write_text(options.subtitles_srt, encoding="utf-8")
            srt_asset = self.assets.register_generated_file(
                srt_path, kind=AssetKind.SUBTITLE, source_type=SourceType.AI_GENERATED
            )

        final_asset = self.assets.register_generated_file(
            final,
            kind=AssetKind.VIDEO,
            source_type=SourceType.USER_IMPORT,
            mime="video/mp4",
        )
        no_music_asset = None
        if final != no_music:
            no_music_asset = self.assets.register_generated_file(
                no_music,
                kind=AssetKind.VIDEO,
                source_type=SourceType.USER_IMPORT,
                origin_meta={"no_music": True},
            )
        manifest = AssetManifest(
            origin="compose",
            export_mode="assembly",
            scenes=[
                SceneManifest(
                    scene_id=clip.id,
                    ordinal=i,
                    mode="compose",
                    origin=clip.source_type,
                    native_width=clip.width,
                    native_height=clip.height,
                    native_duration_ms=clip.duration_ms,
                    output_sha256=clip.sha256,
                )
                for i, clip in enumerate(clips)
            ],
            final_sha256=final_asset.sha256,
            final_width=final_info.width,
            final_height=final_info.height,
            final_duration_ms=final_info.duration_ms,
            narration_sha256=(
                self.assets.get(options.narration_asset_id).sha256
                if options.narration_asset_id
                else None
            ),
            srt_sha256=srt_asset.sha256 if srt_asset else None,
            rights_summary={
                "music": "approved" if options.music_asset_id and options.music_rights_approved else "none",
                "narration": "user_supplied" if options.narration_asset_id else "none",
            },
        )
        manifest_path = write_manifest(work / "manifest.json", manifest)
        return AssemblyResult(
            assembly_id=assembly_id,
            final_asset=final_asset,
            no_music_asset=no_music_asset,
            srt_asset=srt_asset,
            duration_ms=final_info.duration_ms,
            clip_durations_ms=clip_durations,
            manifest_path=manifest_path,
            info=final_info,
        )
