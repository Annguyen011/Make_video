"""Task DAG planning and cycle-safe topological ordering (V3 §7).

Pure functions build a plan for a scene/project; persistence is done atomically
by :class:`~free_video_studio.application.queue.QueueService`.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..domain.errors import ErrorCode, StudioError, err
from ..domain.models import AssetRole, AudioMode, TaskKind, VisualMode
from ..domain.project import ProjectInput
from ..domain.scene import SceneInput


def topological_order(edges: Mapping[str, Iterable[str]]) -> list[str]:
    """Deterministic Kahn ordering of ``node -> prerequisites``.

    Raises CYCLE_DETECTED when the graph is not acyclic and NOT_FOUND when a
    prerequisite is unknown.
    """
    nodes: set[str] = set(edges)
    for deps in edges.values():
        for dep in deps:
            if dep not in nodes:
                raise err(ErrorCode.NOT_FOUND, f"Phụ thuộc không tồn tại: {dep}")
    children: dict[str, list[str]] = {n: [] for n in nodes}
    indegree: dict[str, int] = {n: 0 for n in nodes}
    for node, deps in edges.items():
        for dep in deps:
            if dep not in nodes:
                raise err(ErrorCode.NOT_FOUND, f"Phụ thuộc không tồn tại: {dep}")
            indegree[node] += 1
            children[dep].append(node)
    ready = sorted(n for n in nodes if indegree[n] == 0)
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
        ready.sort()
    if len(order) != len(nodes):
        raise StudioError(
            code=ErrorCode.CYCLE_DETECTED,
            message_vi="Đồ thị công việc có chu trình phụ thuộc.",
            next_action="Sửa lại quan hệ phụ thuộc trước khi chạy.",
        )
    return order


@dataclass
class PlanEntry:
    key: str
    kind: TaskKind
    request: dict = field(default_factory=dict)
    deps: tuple[str, ...] = ()
    project_id: str | None = None
    scene_id: str | None = None
    scene_revision: int | None = None
    batch_id: str | None = None
    provider_profile: str | None = None
    cache_key: str | None = None
    resource_class: str = "io"
    consent_refs: tuple[str, ...] = ()
    effective: dict = field(default_factory=dict)

    def as_enqueue_dict(self) -> dict:
        return {
            "key": self.key,
            "kind": self.kind,
            "request": self.request,
            "deps": self.deps,
            "project_id": self.project_id,
            "scene_id": self.scene_id,
            "scene_revision": self.scene_revision,
            "batch_id": self.batch_id,
            "provider_profile": self.provider_profile,
            "cache_key": self.cache_key,
            "resource_class": self.resource_class,
            "consent_refs": self.consent_refs,
            "effective": self.effective,
        }


def _scene_snapshot(scene: SceneInput) -> dict:
    return scene.model_dump(mode="json")


def _plan_scene(
    scene: SceneInput,
    *,
    project_id: str | None,
    scene_id: str | None,
    scene_revision: int | None,
    prefix: str,
    supported_modes: set[VisualMode],
    speech_available: bool,
) -> tuple[list[PlanEntry], str | None, str | None, str | None]:
    """Return (entries, video_key, tts_key, subtitle_key)."""
    entries: list[PlanEntry] = []
    common = dict(
        project_id=project_id,
        scene_id=scene_id,
        scene_revision=scene_revision,
    )
    snapshot = _scene_snapshot(scene)
    video_key: str | None = None
    tts_key: str | None = None
    subtitle_key: str | None = None

    if scene.mode not in supported_modes:
        raise StudioError(
            code=ErrorCode.UNSUPPORTED_MODE,
            message_vi=f"Chưa có profile đã xác minh cho mode {scene.mode.value}.",
            next_action="Thiết lập workflow profile tương ứng trong AI Models.",
        )

    if scene.mode == VisualMode.AUTO_I2V:
        image_key = f"{prefix}:image"
        entries.append(
            PlanEntry(
                key=image_key,
                kind=TaskKind.IMAGE_GEN,
                request={
                    "scene": snapshot,
                    "prompt": scene.image_prompt or scene.prompt,
                    "negative_prompt": scene.negative_prompt,
                    "seed": scene.seed,
                },
                **common,
            )
        )
        video_key = f"{prefix}:video"
        entries.append(
            PlanEntry(
                key=video_key,
                kind=TaskKind.VIDEO_GEN,
                deps=(image_key,),
                request={
                    "scene": snapshot,
                    "input_from": {AssetRole.START_IMAGE.value: image_key},
                },
                **common,
            )
        )
    elif scene.mode == VisualMode.T2I:
        entries.append(
            PlanEntry(
                key=f"{prefix}:image",
                kind=TaskKind.IMAGE_GEN,
                request={
                    "scene": snapshot,
                    "prompt": scene.prompt,
                    "negative_prompt": scene.negative_prompt,
                    "seed": scene.seed,
                },
                **common,
            )
        )
    else:
        prep_key: str | None = None
        if scene.mode in (VisualMode.V2V, VisualMode.MOTION_TRANSFER, VisualMode.EXTEND):
            prep_key = f"{prefix}:prep"
            entries.append(
                PlanEntry(
                    key=prep_key,
                    kind=TaskKind.VIDEO_PREP,
                    request={
                        "scene": snapshot,
                        "asset_roles": {
                            role.value: ids for role, ids in scene.asset_roles.items()
                        },
                    },
                    **common,
                )
            )
        video_key = f"{prefix}:video"
        entries.append(
            PlanEntry(
                key=video_key,
                kind=TaskKind.VIDEO_GEN,
                deps=(prep_key,) if prep_key else (),
                request={"scene": snapshot},
                **common,
            )
        )

    if scene.audio_mode != AudioMode.NONE:
        if not speech_available:
            raise StudioError(
                code=ErrorCode.NO_SPEECH_ENGINE,
                message_vi="Chưa có engine giọng đọc local nào sẵn sàng.",
                next_action="Thiết lập VieNeu-TTS trong Cài đặt hoặc tắt giọng đọc.",
            )
        tts_key = f"{prefix}:tts"
        entries.append(
            PlanEntry(
                key=tts_key,
                kind=TaskKind.TTS,
                request={
                    "scene": snapshot,
                    "text": scene.narration_text,
                    "voice_profile_id": scene.voice_profile_id,
                    "audio_mode": scene.audio_mode.value,
                    "narration_asset_id": scene.narration_asset_id,
                },
                consent_refs=(scene.voice_profile_id,) if scene.voice_profile_id else (),
                **common,
            )
        )
    if tts_key:
        subtitle_key = f"{prefix}:subtitle"
        entries.append(
            PlanEntry(
                key=subtitle_key,
                kind=TaskKind.SUBTITLE,
                deps=(tts_key,) + ((video_key,) if video_key else ()),
                request={
                    "scene": snapshot,
                    "video_task": f"$task:{video_key}" if video_key else None,
                    "tts_task": f"$task:{tts_key}",
                },
                **common,
            )
        )
    return entries, video_key, tts_key, subtitle_key


def plan_project(
    project: ProjectInput,
    *,
    supported_modes: set[VisualMode],
    speech_available: bool,
    project_id: str | None = None,
    scene_ids: dict[int, str] | None = None,
) -> list[PlanEntry]:
    """Full project plan: per-scene generation -> subtitles -> compose -> QA -> export."""
    scene_ids = scene_ids or {}
    entries: list[PlanEntry] = []
    video_keys: list[str] = []
    tts_keys: list[str] = []
    subtitle_keys: list[str] = []
    compose_scenes: list[dict] = []
    for scene in project.ordered_scenes():
        prefix = f"s{scene.ordinal}"
        sid = scene_ids.get(scene.ordinal)
        scene_entries, video_key, tts_key, subtitle_key = _plan_scene(
            scene,
            project_id=project_id,
            scene_id=sid,
            scene_revision=scene.revision,
            prefix=prefix,
            supported_modes=supported_modes,
            speech_available=speech_available,
        )
        entries.extend(scene_entries)
        if video_key:
            video_keys.append(video_key)
        if tts_key:
            tts_keys.append(tts_key)
        if subtitle_key:
            subtitle_keys.append(subtitle_key)
        compose_scenes.append(
            {
                "ordinal": scene.ordinal,
                "video_task": f"$task:{video_key}" if video_key else None,
                "tts_task": f"$task:{tts_key}" if tts_key else None,
                "subtitle_task": f"$task:{subtitle_key}" if subtitle_key else None,
                "narration_text": scene.narration_text,
                "audio_timing": scene.audio_timing,
            }
        )
    compose_key = "compose"
    entries.append(
        PlanEntry(
            key=compose_key,
            kind=TaskKind.COMPOSE,
            deps=tuple(video_keys + subtitle_keys),
            project_id=project_id,
            request={
                "project": project.model_dump(mode="json"),
                "scenes": compose_scenes,
                "export": project.export.model_dump(mode="json"),
            },
        )
    )
    qa_key = "qa"
    entries.append(
        PlanEntry(
            key=qa_key,
            kind=TaskKind.QA,
            deps=(compose_key,),
            project_id=project_id,
            request={"compose_task": f"$task:{compose_key}"},
        )
    )
    entries.append(
        PlanEntry(
            key="export",
            kind=TaskKind.EXPORT,
            deps=(qa_key,),
            project_id=project_id,
            request={
                "project": project.model_dump(mode="json"),
                "compose_task": f"$task:{compose_key}",
                "qa_task": f"$task:{qa_key}",
            },
        )
    )
    return entries


def plan_single_clip(
    scene: SceneInput,
    *,
    supported_modes: set[VisualMode],
    speech_available: bool,
    project_id: str | None = None,
    scene_id: str | None = None,
    prefix: str = "clip",
) -> list[PlanEntry]:
    entries, _video, _tts, _sub = _plan_scene(
        scene,
        project_id=project_id,
        scene_id=scene_id,
        scene_revision=scene.revision,
        prefix=prefix,
        supported_modes=supported_modes,
        speech_available=speech_available,
    )
    return entries


def resolve_placeholders(value: Any, mapping: dict[str, str]) -> Any:
    """Replace ``$task:<plan-key>`` placeholders with persisted task ids."""
    if isinstance(value, str) and value.startswith("$task:"):
        key = value[len("$task:") :]
        if key not in mapping:
            raise err(ErrorCode.INVALID_INPUT, f"Placeholder trỏ tới task chưa tồn tại: {key}")
        return mapping[key]
    if isinstance(value, dict):
        return {k: resolve_placeholders(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_placeholders(v, mapping) for v in value]
    return value


def new_local_id() -> str:
    return str(uuid.uuid4())
