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
    """(Re)build ComfyUI providers. Returns the number of loaded profiles."""
    url = (engine_url or "").strip().rstrip("/")
    for suffix in ("/system_stats", "/prompt", "/queue"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
            break
    # Validate before mutating registry state.
    client = ComfyUIClient(
        base_url=url,
        max_download_mib=config.max_download_mib,
    )
    instances = list(load_profiles(workflows_dir))
    registry.video.clear()
    registry.image.clear()
    count = 0
    for instance in instances:
        profile = instance.profile
        if profile.mode == VisualMode.T2I or profile.output_kind == "image":
            registry.register_image(ComfyUIImageProvider(client, instance))
        else:
            registry.register_video(ComfyUIVideoProvider(client, instance))
        count += 1
    return count
