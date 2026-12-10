"""Workflow profile registry and safe graph binding (V3 §8, baseline §12.3).

A profile is only usable for production when:
  * it is not a template, is enabled, and has a matching graph hash;
  * every node class in the graph is declared in ``required_node_classes``
    (an explicit allowlist) and no partner/cloud API node pattern appears;
  * required bindings exist and point to real node inputs;
  * the model license status is verified for the intended use;
  * output node ids exist in the graph.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ...domain.errors import ErrorCode, StudioError, err
from ...domain.models import AssetRole, VisualMode
from ..resources import resource_root

_SUSPICIOUS_NODE = re.compile(
    r"(api|cloud|partner|kling|runway|luma|pika|hailuo|minimax|google|openai|stability[_-]?api|comfy[_-]?api)",
    re.IGNORECASE,
)

REQUIRED_BINDINGS: dict[VisualMode, tuple[str, ...]] = {
    VisualMode.T2I: ("positive_prompt",),
    VisualMode.T2V: ("positive_prompt",),
    VisualMode.I2V: ("positive_prompt", "image"),
    VisualMode.AUTO_I2V: ("positive_prompt", "image"),
    VisualMode.V2V: ("positive_prompt", "source_video"),
    VisualMode.MOTION_TRANSFER: ("positive_prompt", "subject_image", "motion_video"),
    VisualMode.REFERENCE_TO_VIDEO: ("positive_prompt", "reference_image"),
    VisualMode.FIRST_LAST: ("positive_prompt", "start_image", "end_image"),
    VisualMode.EXTEND: ("positive_prompt", "source_video"),
}

ROLE_BINDING_NAMES = {
    "image": AssetRole.START_IMAGE,
    "start_image": AssetRole.START_IMAGE,
    "end_image": AssetRole.END_IMAGE,
    "subject_image": AssetRole.SUBJECT_IMAGE,
    "source_video": AssetRole.SOURCE_VIDEO,
    "motion_video": AssetRole.MOTION_VIDEO,
    "background_image": AssetRole.REFERENCE_IMAGE,
    "reference_image": AssetRole.REFERENCE_IMAGE,
    "mask": AssetRole.MASK,
}


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    input_name: str
    value_type: Literal["string", "integer", "float", "boolean", "image", "video"]


class NativePreset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_ms: int = Field(gt=0)
    fps: float = Field(gt=0)
    frames: int | None = None


class ModelFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str
    filename: str
    revision: str | None = None
    license_ref: str | None = None


class WorkflowProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_only: bool = False
    enabled: bool = False
    profile_id: str
    provider_id: str
    mode: VisualMode
    graph_sha256: str | None = None
    runtime_revision: str | None = None
    model_revision: str | None = None
    license_reference: str | None = None
    license_status: Literal["verified_for_intended_use", "unknown", "restricted"] = "unknown"
    required_node_classes: list[str] = Field(default_factory=list)
    model_files: list[ModelFile] = Field(default_factory=list)
    native_presets: list[NativePreset] = Field(default_factory=list)
    bindings: dict[str, Binding] = Field(default_factory=dict)
    output_node_ids: list[str] = Field(default_factory=list)
    output_kind: Literal["video", "image", "audio", "frames"] = "video"
    notes: str = ""

    @field_validator("profile_id")
    @classmethod
    def _safe_id(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", value):
            raise ValueError("profile_id chỉ gồm chữ/số/._-")
        return value


def canonical_graph_hash(graph: dict) -> str:
    return hashlib.sha256(
        json.dumps(graph, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class WorkflowInstance:
    def __init__(self, profile: WorkflowProfile, graph: dict | None, directory: Path) -> None:
        self.profile = profile
        self.graph = graph or {}
        self.directory = directory

    @property
    def profile_id(self) -> str:
        return self.profile.profile_id

    def actual_graph_hash(self) -> str | None:
        return canonical_graph_hash(self.graph) if self.graph else None

    # -- validation ----------------------------------------------------
    def validate_production(self) -> None:
        p = self.profile
        if p.template_only:
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Profile {p.profile_id} chỉ là template, chưa chạy được.",
                "Export workflow API thật từ ComfyUI và điền binding chính xác.",
            )
        if not p.enabled:
            raise err(ErrorCode.MODEL_MISSING, f"Profile {p.profile_id} đang tắt.")
        if not self.graph:
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Profile {p.profile_id} thiếu workflow_api.json.",
            )
        if not p.graph_sha256 or p.graph_sha256 != self.actual_graph_hash():
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Graph hash không khớp cho {p.profile_id}.",
                "Kiểm tra lại graph đã export và hash trong profile.json.",
            )
        for cls_name in self.node_classes():
            if _SUSPICIOUS_NODE.search(cls_name):
                raise err(
                    ErrorCode.PAID_BLOCKED,
                    f"Graph chứa node nghi vấn API/partner: {cls_name}.",
                    "FREE_ONLY không cho chạy node cloud/partner.",
                )
            if cls_name not in p.required_node_classes:
                raise err(
                    ErrorCode.WORKFLOW_INVALID,
                    f"Node class chưa được khai báo: {cls_name}.",
                    "Khai báo đầy đủ required_node_classes sau khi review graph.",
                )
        for key in REQUIRED_BINDINGS[p.mode]:
            if key not in p.bindings:
                raise err(
                    ErrorCode.WORKFLOW_INVALID,
                    f"Thiếu binding bắt buộc '{key}' cho mode {p.mode.value}.",
                )
        for binding in p.bindings.values():
            self._node_input(binding.node_id, binding.input_name)
        for output_id in p.output_node_ids:
            if output_id not in self.graph:
                raise err(
                    ErrorCode.WORKFLOW_INVALID,
                    f"output_node_id {output_id} không có trong graph.",
                )
        if p.license_status != "verified_for_intended_use":
            raise err(
                ErrorCode.MODEL_LICENSE_UNVERIFIED,
                f"License của model/profile {p.profile_id} chưa được xác minh cho mục đích sử dụng.",
                "Kiểm tra license weights + code và ghi license_reference trước khi xuất bản.",
            )
        for preset in p.native_presets:
            if preset.width % 2 or preset.height % 2:
                raise err(
                    ErrorCode.WORKFLOW_INVALID, f"Preset {preset.name} có kích thước lẻ."
                )

    def node_classes(self) -> set[str]:
        return {
            str(node.get("class_type"))
            for node in self.graph.values()
            if isinstance(node, dict)
        }

    def _node_input(self, node_id: str, input_name: str) -> Any:
        node = self.graph.get(str(node_id))
        if not isinstance(node, dict):
            raise err(
                ErrorCode.WORKFLOW_INVALID, f"Binding trỏ node không tồn tại: {node_id}."
            )
        inputs = node.get("inputs") or {}
        if input_name not in inputs:
            raise err(
                ErrorCode.WORKFLOW_INVALID,
                f"Node {node_id} không có input '{input_name}'.",
                "Kiểm tra lại binding trong profile.json.",
            )
        return inputs[input_name]

    # -- binding -------------------------------------------------------
    def bind(self, values: dict[str, Any]) -> dict:
        """Return a deep-copied graph with only declared bindings modified."""
        graph = copy.deepcopy(self.graph)
        for key, value in values.items():
            if value is None:
                continue
            binding = self.profile.bindings.get(key)
            if binding is None:
                continue
            node = graph[str(binding.node_id)]
            current = node["inputs"].get(binding.input_name)
            _check_type(binding.value_type, value, key, current)
            node["inputs"][binding.input_name] = value
        return graph

    def supports(self, key: str) -> bool:
        return key in self.profile.bindings

    def preset_for(
        self, *, width: int | None, height: int | None, duration_ms: int | None
    ) -> NativePreset:
        presets = self.profile.native_presets
        if not presets:
            raise err(
                ErrorCode.UNSUPPORTED_SETTING,
                f"Profile {self.profile_id} chưa khai báo native preset.",
            )
        for preset in presets:
            if width and preset.width != width:
                continue
            if height and preset.height != height:
                continue
            if duration_ms and abs(preset.duration_ms - duration_ms) > 500:
                continue
            return preset
        if width or height or duration_ms:
            options = ", ".join(
                f"{p.width}x{p.height}@{p.duration_ms}ms" for p in presets
            )
            raise err(
                ErrorCode.UNSUPPORTED_SETTING,
                f"Cấu hình {width}x{height}, {duration_ms} ms không có trong preset. Hỗ trợ: {options}.",
                "Chọn preset hợp lệ hoặc để trống dùng mặc định.",
            )
        return presets[0]


def _check_type(value_type: str, value: Any, key: str, current: Any) -> None:
    ok = True
    if value_type == "string":
        ok = isinstance(value, str)
    elif value_type == "integer":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif value_type == "float":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif value_type == "boolean":
        ok = isinstance(value, bool)
    elif value_type in ("image", "video"):
        ok = isinstance(value, str)
    if not ok:
        raise err(
            ErrorCode.INVALID_INPUT,
            f"Giá trị binding '{key}' sai kiểu {value_type}: {type(value).__name__}.",
        )
    if isinstance(current, list):
        raise err(
            ErrorCode.WORKFLOW_INVALID,
            f"Binding '{key}' trỏ vào graph link, cần profile rewrite rõ ràng.",
            "Chọn đúng input dạng widget hoặc khai báo rewrite đã kiểm chứng.",
        )


def default_workflows_dir(workspace: Path) -> Path:
    env = os.environ.get("FREE_VIDEO_STUDIO_WORKFLOWS")
    if env:
        return Path(env).expanduser()
    candidate = workspace / "workflows"
    if candidate.is_dir():
        return candidate
    repo = resource_root() / "workflows"
    if repo.is_dir():
        return repo
    return candidate


def load_profiles(root: Path) -> list[WorkflowInstance]:
    root = Path(root)
    instances: list[WorkflowInstance] = []
    if not root.is_dir():
        return instances
    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        profile_path = directory / "profile.json"
        if not profile_path.is_file():
            continue
        try:
            profile = WorkflowProfile.model_validate_json(
                profile_path.read_text(encoding="utf-8")
            )
        except Exception as exc:  # noqa: BLE001 - show invalid profile honestly
            raise StudioError(
                code=ErrorCode.WORKFLOW_INVALID,
                message_vi=f"profile.json không hợp lệ trong {directory.name}: {exc}",
            ) from exc
        graph_path = directory / "workflow_api.json"
        graph = (
            json.loads(graph_path.read_text(encoding="utf-8"))
            if graph_path.is_file()
            else None
        )
        instances.append(WorkflowInstance(profile, graph, directory))
    return instances
