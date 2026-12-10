"""Task worker: claims durable tasks and executes typed handlers.

Runs off the UI thread. Every external call follows the V3 lifecycle:
persist submission intent -> submit once -> persist external id -> poll ->
download to .part -> verify -> postprocess -> commit outputs. Ambiguous
submission becomes RECONCILE_REQUIRED instead of a blind duplicate POST.
"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from ..config import AppConfig
from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import AssetKind, AssetRole, SourceType, TaskKind, TaskState
from ..domain.scene import SceneInput
from ..domain.voice import SpeechRequest
from ..infrastructure.db.models import TaskOutput
from ..infrastructure.db.session import Database
from ..infrastructure.logging import get_logger
from ..infrastructure.media.ffmpeg import normalize_video, validate_final
from ..infrastructure.media.probe import probe_media
from ..infrastructure.media.subtitles import (
    SubtitleSegment,
    chunk_text,
    clamp_segments,
    distribute_segments,
    offset_segments,
    parse_srt,
    render_srt,
)
from ..infrastructure.providers.base import ImageRequest, ResolvedVideoRequest
from ..infrastructure.providers.registry import ProviderRegistry
from ..infrastructure.storage.paths import WorkspaceLayout
from .assembly import AssemblyItemInput, AssemblyOptions, AssemblyService
from .assets import AssetService
from .queue import QueueService, TaskDTO

logger = get_logger("worker")

DEFAULT_EXPORT_SIZES = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}


class _Cancelled(Exception):
    pass


class TaskWorker:
    def __init__(
        self,
        *,
        db: Database,
        queue: QueueService,
        assets: AssetService,
        assembly: AssemblyService,
        providers: ProviderRegistry,
        config: AppConfig,
        layout: WorkspaceLayout,
        voice=None,
        handoff=None,
        export=None,
        worker_id: str | None = None,
        poll_seconds: float = 0.5,
    ) -> None:
        self.db = db
        self.queue = queue
        self.assets = assets
        self.assembly = assembly
        self.providers = providers
        self.config = config
        self.layout = layout
        self.voice = voice
        self.handoff = handoff
        self.export = export
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.poll_seconds = poll_seconds
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._handlers = {
            TaskKind.COMPOSE: self._handle_compose,
            TaskKind.QA: self._handle_qa,
            TaskKind.EXPORT: self._handle_export,
            TaskKind.VIDEO_PREP: self._handle_video_prep,
            TaskKind.SUBTITLE: self._handle_subtitle,
            TaskKind.VIDEO_GEN: self._handle_video_gen,
            TaskKind.IMAGE_GEN: self._handle_image_gen,
            TaskKind.TTS: self._handle_tts,
            TaskKind.FLOW_HANDOFF: self._handle_flow_handoff,
        }

    # -- lifecycle -----------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="task-worker", daemon=True)
        self._thread.start()

    def stop(self, wait: bool = True) -> None:
        self._stop.set()
        if wait and self._thread and self._thread.is_alive():
            self._thread.join(timeout=10)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                task = self.tick()
            except Exception:  # noqa: BLE001 - keep the worker alive, log real cause
                logger.exception("worker tick failed")
                task = None
            if task is None:
                self._stop.wait(self.poll_seconds)

    def tick(self) -> TaskDTO | None:
        """Claim and execute at most one task. Returns it (for tests)."""
        task = self.queue.claim_next(self.worker_id, lease_seconds=self.config.lease_seconds)
        if task is None:
            return None
        self.execute(task)
        return task

    def execute(self, task: TaskDTO) -> None:
        handler = self._handlers.get(TaskKind(task.kind))
        if handler is None:
            self.queue.fail(
                task.id,
                ErrorCode.UNSUPPORTED,
                f"Loại task chưa có handler: {task.kind}",
            )
            return
        try:
            handler(task)
        except _Cancelled:
            self._finish_cancel(task.id)
        except StudioError as exc:
            logger.warning("task %s failed: %s", task.id, exc.code.value)
            self.queue.fail(
                task.id, exc.code, exc.message_vi, retryable=exc.retryable
            )
        except Exception as exc:  # noqa: BLE001 - typed failure, never swallowed silently
            logger.exception("task %s crashed", task.id)
            self.queue.fail(
                task.id,
                ErrorCode.PROVIDER_ERROR,
                f"Lỗi nội bộ khi chạy task: {exc.__class__.__name__}",
            )

    # -- helpers -------------------------------------------------------
    def _work_dir(self, task_id: str) -> Path:
        path = self.layout.root / "jobs" / task_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _fresh(self, task_id: str) -> TaskDTO:
        return self.queue.get(task_id)

    def _transition(self, task_id: str, target: TaskState, **fields) -> TaskDTO:
        return self.queue.transition(task_id, target, **fields)

    def _check_cancel(self, task_id: str) -> None:
        task = self._fresh(task_id)
        if task.state == TaskState.CANCEL_REQUESTED.value:
            raise _Cancelled()

    def _finish_cancel(self, task_id: str) -> None:
        try:
            self._transition(task_id, TaskState.CANCELLED)
        except StudioError:
            pass

    def _heartbeat(self, task_id: str, *, progress=None, stage=None) -> None:
        self.queue.heartbeat(
            task_id,
            lease_seconds=self.config.lease_seconds,
            progress=progress,
            stage=stage,
        )

    def _output_asset(self, task_id: str | None, role: str | None = None) -> str | None:
        if not task_id:
            return None
        with self.db.session() as session:
            stmt = select(TaskOutput).where(TaskOutput.task_id == task_id)
            if role:
                stmt = stmt.where(TaskOutput.role == role)
            stmt = stmt.order_by(TaskOutput.ordinal).limit(1)
            row = session.scalars(stmt).first()
            return row.asset_id if row else None

    def _any_output(self, task_id: str | None) -> str | None:
        return self._output_asset(task_id, None)

    # -- COMPOSE -------------------------------------------------------
    def _handle_compose(self, task: TaskDTO) -> None:
        self._transition(task.id, TaskState.PREPARING)
        self._check_cancel(task.id)
        request = task.request_json
        export_cfg = request.get("export") or {}
        width, height = int(export_cfg.get("width", 1080)), int(export_cfg.get("height", 1920))
        fps = int(export_cfg.get("fps", 30))
        items: list[AssemblyItemInput] = []
        ordered_subs: list[tuple[int, str | None]] = []
        for scene in request.get("scenes", []):
            video_id = self._output_asset(scene.get("video_task"), "video")
            if not video_id:
                raise err(
                    ErrorCode.DEPENDENCY_FAILED,
                    f"Không có video cho cảnh {scene.get('ordinal')}.",
                )
            tts_id = self._output_asset(scene.get("tts_task"), "audio")
            sub_id = self._output_asset(scene.get("subtitle_task"), "subtitle")
            items.append(
                AssemblyItemInput(asset_id=video_id, narration_asset_id=tts_id)
            )
            ordered_subs.append((int(scene.get("ordinal", 0)), sub_id))
        self._transition(task.id, TaskState.POSTPROCESSING)
        options = AssemblyOptions(width=width, height=height, fps=fps)
        result = self.assembly.render(items, options)
        outputs: list[tuple[str, str, int]] = [(result.final_asset.id, "final", 0)]
        if result.no_music_asset:
            outputs.append((result.no_music_asset.id, "no_music", 0))

        merged_srt_id: str | None = None
        if any(sub for _, sub in ordered_subs):
            segments: list[SubtitleSegment] = []
            offset = 0
            for (ordinal, sub_id), clip_duration in zip(
                sorted(ordered_subs), result.clip_durations_ms
            ):
                if sub_id:
                    try:
                        text = self.assets.get(sub_id).absolute_path.read_text(encoding="utf-8")
                        scene_segments = clamp_segments(
                            offset_segments(parse_srt(text), offset),
                            max_end_ms=offset + clip_duration,
                        )
                        segments.extend(scene_segments)
                    except StudioError:
                        logger.warning("subtitle asset missing for scene %s", ordinal)
                offset += clip_duration
            if segments:
                srt_text = render_srt(segments, final_duration_ms=result.duration_ms)
                srt_path = result.manifest_path.parent / "subtitles.srt"
                srt_path.write_text(srt_text, encoding="utf-8")
                srt_asset = self.assets.register_generated_file(
                    srt_path, kind=AssetKind.SUBTITLE, source_type=SourceType.AI_GENERATED
                )
                merged_srt_id = srt_asset.id
                outputs.append((srt_asset.id, "subtitle", 0))
        self.queue.complete(
            task.id,
            outputs,
            effective={
                "assembly_id": result.assembly_id,
                "duration_ms": result.duration_ms,
                "width": result.info.width,
                "height": result.info.height,
                "fps": str(result.info.video.fps) if result.info.video else None,
                "clip_durations_ms": result.clip_durations_ms,
                "srt_asset_id": merged_srt_id,
                "manifest_path": self.layout.relative(result.manifest_path),
            },
        )

    # -- QA ------------------------------------------------------------
    def _handle_qa(self, task: TaskDTO) -> None:
        self._transition(task.id, TaskState.PREPARING)
        compose_task = task.request_json.get("compose_task")
        final_id = self._output_asset(compose_task, "final")
        if not final_id:
            raise err(ErrorCode.DEPENDENCY_FAILED, "Task compose chưa có video đầu ra.")
        asset = self.assets.get(final_id)
        info = validate_final(asset.absolute_path, ffmpeg=self.config.ffmpeg_path)
        report = {
            "final_asset_id": final_id,
            "sha256": asset.sha256,
            "duration_ms": info.duration_ms,
            "width": info.width,
            "height": info.height,
            "fps": str(info.video.fps) if info.video else None,
            "video_codec": info.video.codec_name if info.video else None,
            "audio_codec": info.audio.codec_name if info.audio else None,
            "has_audio": info.audio is not None,
            "decodable": True,
        }
        srt_id = self._output_asset(compose_task, "subtitle")
        if srt_id:
            text = self.assets.get(srt_id).absolute_path.read_text(encoding="utf-8")
            segments = parse_srt(text)
            try:
                render_srt(segments, final_duration_ms=info.duration_ms)
                report["srt_monotonic"] = True
                report["srt_last_ms"] = segments[-1].end_ms if segments else None
            except StudioError:
                report["srt_monotonic"] = False
                raise
        self.queue.complete(task.id, [], effective=report)

    # -- EXPORT --------------------------------------------------------
    def _handle_export(self, task: TaskDTO) -> None:
        if self.export is None:
            raise err(ErrorCode.UNSUPPORTED, "Dịch vụ xuất dự án chưa sẵn sàng.")
        self._transition(task.id, TaskState.PREPARING)
        request = task.request_json
        compose_task = request.get("compose_task")
        qa_task = request.get("qa_task")
        final_id = self._output_asset(compose_task, "final")
        if not final_id:
            raise err(ErrorCode.DEPENDENCY_FAILED, "Chưa có video cuối để xuất.")
        qa_effective = self._fresh(qa_task).effective_json if qa_task else {}
        self._transition(task.id, TaskState.POSTPROCESSING)
        result = self.export.export_project(
            project_snapshot=request.get("project") or {},
            final_asset_id=final_id,
            no_music_asset_id=self._output_asset(compose_task, "no_music"),
            srt_asset_id=self._output_asset(compose_task, "subtitle"),
            qa_report=qa_effective,
        )
        manifest_asset = self.assets.register_generated_file(
            result.manifest_path,
            kind=AssetKind.MANIFEST,
            source_type=SourceType.AI_GENERATED,
        )
        self.queue.complete(
            task.id,
            [(manifest_asset.id, "manifest", 0)],
            effective={
                "export_dir": result.export_dir_relative,
                "final_path": result.final_relative,
                "manifest_path": self.layout.relative(result.manifest_path),
            },
        )

    # -- VIDEO_PREP ----------------------------------------------------
    def _handle_video_prep(self, task: TaskDTO) -> None:
        self._transition(task.id, TaskState.PREPARING)
        self._check_cancel(task.id)
        request = task.request_json
        scene = SceneInput.model_validate(request["scene"])
        role_ids = request.get("asset_roles") or {}
        source_ids = role_ids.get(AssetRole.SOURCE_VIDEO.value) or role_ids.get(
            AssetRole.MOTION_VIDEO.value
        )
        if not source_ids:
            raise err(ErrorCode.INVALID_INPUT, "Không có video nguồn để chuẩn bị.")
        source = self.assets.get(source_ids[0])
        info = probe_media(source.absolute_path)
        width = info.width - (info.width % 2)
        height = info.height - (info.height % 2)
        target = self._work_dir(task.id) / "prepared.mp4"
        self._transition(task.id, TaskState.POSTPROCESSING)
        normalize_video(
            source.absolute_path,
            target,
            width=max(2, width),
            height=max(2, height),
            fps=30,
            ffmpeg=self.config.ffmpeg_path,
        )
        asset = self.assets.register_generated_file(
            target,
            kind=AssetKind.VIDEO,
            source_type=SourceType.USER_IMPORT,
            origin_meta={"derived_from": source.id, "prep": "normalize"},
        )
        self.queue.complete(
            task.id,
            [(asset.id, "prepared", 0)],
            effective={
                "source_asset_id": source.id,
                "width": info.width,
                "height": info.height,
                "mode": scene.mode.value,
            },
        )

    # -- SUBTITLE ------------------------------------------------------
    def _handle_subtitle(self, task: TaskDTO) -> None:
        self._transition(task.id, TaskState.PREPARING)
        request = task.request_json
        scene = SceneInput.model_validate(request["scene"])
        text = (scene.narration_text or "").strip()
        video_id = self._output_asset(request.get("video_task"), "video")
        tts_id = self._output_asset(request.get("tts_task"), "audio")
        if not text or not tts_id:
            self.queue.complete(task.id, [], effective={"skipped": "no narration"})
            return
        video_ms = self.assets.get(video_id).duration_ms if video_id else None
        speech_ms = self.assets.get(tts_id).duration_ms or 0
        duration = min(speech_ms, video_ms) if video_ms else speech_ms
        chunks = chunk_text(text)
        segments = distribute_segments(chunks, duration_ms=duration)
        srt_text = render_srt(segments, final_duration_ms=duration)
        srt_path = self.layout.asset_dir("subtitle") / f"{uuid.uuid4()}.srt"
        srt_path.write_text(srt_text, encoding="utf-8")
        asset = self.assets.register_generated_file(
            srt_path,
            kind=AssetKind.SUBTITLE,
            source_type=SourceType.AI_GENERATED,
            origin_meta={"speech_asset_id": tts_id, "video_asset_id": video_id},
        )
        self.queue.complete(
            task.id,
            [(asset.id, "subtitle", 0)],
            effective={"duration_ms": duration, "segments": len(segments)},
        )

    # -- VIDEO_GEN -----------------------------------------------------
    def _handle_video_gen(self, task: TaskDTO) -> None:
        request = task.request_json
        scene = SceneInput.model_validate(request["scene"])
        provider = self.providers.video_for(
            mode=scene.mode,
            profile_id=None if scene.provider_preference == "auto" else scene.provider_preference,
        )
        caps = provider.capabilities()
        self._transition(task.id, TaskState.PREPARING)
        self._check_cancel(task.id)
        role_paths: dict[str, list[Path]] = {}
        for role, ids in scene.asset_roles.items():
            role_paths[role.value] = [self.assets.get(i).absolute_path for i in ids]
        for role, dep_key in (request.get("input_from") or {}).items():
            asset_id = self._any_output(dep_key)
            if not asset_id:
                raise err(ErrorCode.DEPENDENCY_FAILED, f"Không có output cho {role}.")
            role_paths.setdefault(role, []).append(self.assets.get(asset_id).absolute_path)
        width, height = (1920, 1080) if scene.aspect_ratio == "16:9" else (
            (1080, 1080) if scene.aspect_ratio == "1:1" else (1080, 1920)
        )
        if caps.supported_resolutions:
            # Prefer a supported resolution matching requested aspect ratio.
            def _ratio(w: int, h: int) -> str:
                if w == h:
                    return "1:1"
                return "16:9" if w > h else "9:16"
            match = [tuple(r) for r in caps.supported_resolutions if len(r) == 2 and _ratio(r[0], r[1]) == scene.aspect_ratio]
            pick = match[0] if match else tuple(caps.supported_resolutions[0])
            width, height = int(pick[0]), int(pick[1])
        duration = scene.requested_duration_ms
        if caps.supported_video_durations_ms:
            if duration is not None and duration not in caps.supported_video_durations_ms:
                options = ", ".join(str(d) for d in caps.supported_video_durations_ms)
                raise err(
                    ErrorCode.UNSUPPORTED_SETTING,
                    f"Thời lượng {duration} ms không được hỗ trợ. Các giá trị hợp lệ: {options} ms.",
                    "Chọn một thời lượng trong danh sách hỗ trợ.",
                )
            duration = duration or caps.supported_video_durations_ms[0]
        resolved = ResolvedVideoRequest(
            mode=scene.mode,
            prompt=scene.prompt,
            negative_prompt=scene.negative_prompt,
            width=width,
            height=height,
            fps=caps.supported_fps[0] if caps.supported_fps else 30.0,
            duration_ms=duration,
            seed=scene.seed,
            asset_paths=role_paths,
            profile_id=provider.provider_id,
        )
        provider.validate(resolved)
        self._transition(task.id, TaskState.SUBMITTING)
        intent = {
            "provider_id": provider.provider_id,
            "mode": scene.mode.value,
            "prompt_sha256": __import__("hashlib")
            .sha256(scene.prompt.encode("utf-8"))
            .hexdigest(),
            "input_asset_ids": sorted(
                i for ids in scene.asset_roles.values() for i in ids
            ),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.queue.record_submission_intent(task.id, intent)
        try:
            submission = provider.submit(resolved, work_dir=self._work_dir(task.id))
        except StudioError as exc:
            if exc.code in (ErrorCode.SUBMISSION_UNKNOWN, ErrorCode.NETWORK_TRANSIENT):
                self._transition(task.id, TaskState.RECONCILE_REQUIRED)
                return
            raise
        self.queue.set_external_id(task.id, submission.external_id, intent)
        if submission.ambiguous:
            self._transition(task.id, TaskState.RECONCILE_REQUIRED)
            return
        self._transition(task.id, TaskState.GENERATING)
        snapshot = self._poll(provider, task.id, submission.external_id)
        self._transition(task.id, TaskState.DOWNLOADING)
        result = provider.fetch_result(
            submission.external_id, self._work_dir(task.id) / "result"
        )
        if not result.files:
            raise err(ErrorCode.PROVIDER_OUTPUT_MISSING, "Provider không trả về tệp nào.")
        raw = result.files[0]
        if raw.suffix == ".part" or not raw.is_file():
            raise err(ErrorCode.PROVIDER_OUTPUT_MISSING, "Tệp provider không hợp lệ.")
        self._transition(task.id, TaskState.VERIFYING)
        info = validate_final(raw, decode=False, ffmpeg=self.config.ffmpeg_path)
        asset = self.assets.register_generated_file(
            raw,
            kind=AssetKind.VIDEO,
            source_type=SourceType.AI_GENERATED,
            origin_meta={
                "provider_id": provider.provider_id,
                "profile_id": caps.provider_id,
                "model_revision": caps.model_revision,
                "external_id": submission.external_id,
                **result.metadata,
            },
        )
        self._transition(task.id, TaskState.POSTPROCESSING)
        self.queue.complete(
            task.id,
            [(asset.id, "video", 0)],
            effective={
                "provider_id": provider.provider_id,
                "model_revision": caps.model_revision,
                "external_id": submission.external_id,
                "native_width": info.width,
                "native_height": info.height,
                "native_duration_ms": info.duration_ms,
                "fps": str(info.video.fps) if info.video else None,
                "seed": scene.seed,
                "snapshot": snapshot.outputs,
                "origin": SourceType.AI_GENERATED.value,
                **submission.effective,
            },
        )

    def _poll(self, provider, task_id: str, external_id: str):
        delay = self.config.poll_initial_seconds
        deadline = time.monotonic() + self.config.job_timeout_seconds
        while True:
            if time.monotonic() > deadline:
                raise err(
                    ErrorCode.RATE_LIMIT,
                    "Quá thời gian chờ provider.",
                    "Kiểm tra engine hoặc thử lại sau.",
                    retryable=True,
                )
            self._check_cancel(task_id)
            snapshot = provider.status(external_id)
            if snapshot.state == "completed":
                return snapshot
            if snapshot.state in ("failed", "cancelled"):
                raise err(
                    ErrorCode.GENERATION_FAILED,
                    f"Provider báo lỗi: {snapshot.message or snapshot.state}",
                )
            self._heartbeat(
                task_id,
                progress=snapshot.progress,
                stage=snapshot.stage or snapshot.state,
            )
            time.sleep(min(delay, self.config.poll_max_seconds))
            delay = min(delay * 1.5, self.config.poll_max_seconds)

    # -- IMAGE_GEN -----------------------------------------------------
    def _handle_image_gen(self, task: TaskDTO) -> None:
        request = task.request_json
        scene = SceneInput.model_validate(request["scene"])
        provider = self.providers.image_for(scene.image_profile)
        caps = provider.capabilities()
        self._transition(task.id, TaskState.PREPARING)
        width, height = (1024, 1024)
        if caps.supported_resolutions:
            width, height = caps.supported_resolutions[0]
        self._transition(task.id, TaskState.SUBMITTING)
        self._transition(task.id, TaskState.GENERATING)
        result = provider.generate(
            ImageRequest(
                prompt=request.get("prompt") or scene.prompt,
                negative_prompt=request.get("negative_prompt"),
                width=width,
                height=height,
                seed=request.get("seed") if request.get("seed") is not None else scene.seed,
                profile_id=scene.image_profile,
            ),
            work_dir=self._work_dir(task.id),
        )
        self._transition(task.id, TaskState.POSTPROCESSING)
        asset = self.assets.register_generated_file(
            result.path,
            kind=AssetKind.IMAGE,
            source_type=SourceType.AI_GENERATED,
            origin_meta={
                "provider_id": provider.provider_id,
                "model_revision": caps.model_revision,
                "width": result.width,
                "height": result.height,
                **result.metadata,
            },
        )
        self.queue.complete(
            task.id,
            [(asset.id, "image", 0)],
            effective={
                "provider_id": provider.provider_id,
                "model_revision": caps.model_revision,
                "width": result.width,
                "height": result.height,
                "origin": SourceType.AI_GENERATED.value,
            },
        )

    # -- TTS -----------------------------------------------------------
    def _handle_tts(self, task: TaskDTO) -> None:
        request = task.request_json
        provider = self.providers.speech_for()
        self._transition(task.id, TaskState.PREPARING)
        if self.voice is not None:
            self.voice.assert_can_synthesize(request.get("voice_profile_id"))
        # For Voicebox preset voices, request stores the remote voice/profile id in preset_id.
        # For cloned voices, prefer the local reference asset path when available.
        ref_path = None
        if request.get("reference_asset_id"):
            try:
                ref_path = str(self.assets.get(request["reference_asset_id"]).absolute_path)
            except Exception:
                ref_path = None
        speech = SpeechRequest(
            text=request["text"],
            preset_id=request.get("preset_id"),
            voice_profile_id=request.get("voice_profile_id"),
            engine_profile=provider.provider_id,
            reference_asset_id=ref_path,
            transcript=request.get("transcript"),
        )
        self._transition(task.id, TaskState.SUBMITTING)
        self._transition(task.id, TaskState.GENERATING)
        result = provider.synthesize(speech, work_dir=self._work_dir(task.id))
        self._transition(task.id, TaskState.POSTPROCESSING)
        asset = self.assets.register_generated_file(
            result.path,
            kind=AssetKind.AUDIO,
            source_type=SourceType.AI_GENERATED,
            origin_meta={
                "provider_id": provider.provider_id,
                "preset_id": result.preset_id,
                "voice_profile_id": result.voice_profile_id,
                **result.metadata,
            },
        )
        self.queue.complete(
            task.id,
            [(asset.id, "audio", 0)],
            effective={
                "provider_id": provider.provider_id,
                "duration_ms": result.duration_ms,
                "preset_id": result.preset_id,
                "voice_profile_id": result.voice_profile_id,
                "origin": SourceType.AI_GENERATED.value,
            },
        )

    # -- FLOW_HANDOFF --------------------------------------------------
    def _handle_flow_handoff(self, task: TaskDTO) -> None:
        if self.handoff is None:
            raise err(ErrorCode.UNSUPPORTED, "Dịch vụ handoff chưa sẵn sàng.")
        self._transition(task.id, TaskState.PREPARING)
        self._transition(task.id, TaskState.SUBMITTING)
        package = self.handoff.create_package(task)
        self._transition(task.id, TaskState.WAITING_EXTERNAL, stage="Chờ bạn tạo clip trong Google Flow")
        logger.info("handoff package ready: %s", package.package_dir)
