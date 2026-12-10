"""Register real engine adapters from workflow profiles."""

from __future__ import annotations

from pathlib import Path

from ...config import AppConfig
from ...domain.models import VisualMode
from .comfyui import ComfyUIClient
from .image import ComfyUIImageProvider
from .registry import ProviderRegistry
from .video import ComfyUIVideoProvider
from .workflow_registry import load_profiles


def register_comfyui_providers(
    registry: ProviderRegistry,
    config: AppConfig,
    workflows_dir: Path,
    engine_url: str,
) -> int:
    """(Re)build ComfyUI providers. Returns the number of loaded profiles.

    Safety: load/validate inputs before mutating registry; only replace
    ComfyUI-managed providers (do not drop local/manual providers).
    """
    url = (engine_url or "").strip().rstrip("/")
    for suffix in ("/system_stats", "/prompt", "/queue", "/object_info", "/history"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
            break

    client = ComfyUIClient(
        base_url=url,
        max_download_mib=config.max_download_mib,
    )
    instances = list(load_profiles(workflows_dir))

    new_video = {}
    new_image = {}
    count = 0
    for instance in instances:
        profile = instance.profile
        if profile.mode == VisualMode.T2I or profile.output_kind == "image":
            new_image[instance.profile.profile_id] = ComfyUIImageProvider(client, instance)
        else:
            new_video[instance.profile.profile_id] = ComfyUIVideoProvider(client, instance)
        count += 1

    # Remove only ComfyUI-backed providers previously registered.
    for pid, prov in list(registry.video.items()):
        if prov.__class__.__name__ == "ComfyUIVideoProvider":
            registry.video.pop(pid, None)
    for pid, prov in list(registry.image.items()):
        if prov.__class__.__name__ == "ComfyUIImageProvider":
            registry.image.pop(pid, None)

    for provider in new_video.values():
        registry.register_video(provider)
    for provider in new_image.values():
        registry.register_image(provider)
    return count
