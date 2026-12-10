"""Service container wiring the application layer for UI and workers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..config import AppConfig
from ..infrastructure.db.session import Database
from ..infrastructure.providers.registry import ProviderRegistry
from ..infrastructure.providers.setup import register_comfyui_providers
from ..infrastructure.providers.workflow_registry import default_workflows_dir
from ..infrastructure.storage.paths import WorkspaceLayout
from .assembly import AssemblyService
from .assets import AssetService
from .batch import BatchService
from .export import ExportService
from .handoff import HandoffService
from .project_service import ProjectService
from .queue import QueueService
from .voice_service import VoiceService
from .worker import TaskWorker


@dataclass
class Services:
    config: AppConfig
    layout: WorkspaceLayout
    db: Database
    assets: AssetService
    queue: QueueService
    assembly: AssemblyService
    providers: ProviderRegistry
    voice: VoiceService
    handoff: HandoffService
    export: ExportService
    projects: ProjectService
    batch: BatchService
    worker: TaskWorker
    reload_engine: Callable[[str], None] | None = None


def build_services(config: AppConfig, layout: WorkspaceLayout, db: Database) -> Services:
    assets = AssetService(db, layout, config)
    queue = QueueService(db)
    assembly = AssemblyService(db, layout, config, assets)
    providers = ProviderRegistry()
    workflows_dir = default_workflows_dir(layout.root)

    if config.vieneu_command:
        from ..infrastructure.providers.vieneu import VieNeuSpeechProvider

        providers.register_speech(
            VieNeuSpeechProvider(command=config.vieneu_command, mode=config.vieneu_mode)
        )

    # Local no-AI fallback: always available when FFmpeg exists.
    from ..infrastructure.providers.slideshow import LocalSlideshowProvider

    providers.register_video(LocalSlideshowProvider())

    def reload_engine(url: str) -> None:
        # Preserve local non-Comfy providers.
        local = {k: v for k, v in providers.video.items() if k.startswith("local.")}
        register_comfyui_providers(providers, config, workflows_dir, url)
        for k, v in local.items():
            providers.video.setdefault(k, v)

    reload_engine(config.comfyui_url)
    voice = VoiceService(db, layout, config, providers, assets)
    handoff = HandoffService(db, layout, config, assets)
    export = ExportService(db, layout, config, assets)
    projects = ProjectService(db, layout, queue, providers, assets, config)
    batch = BatchService(db, layout, queue, providers, assets, config)
    worker = TaskWorker(
        db=db,
        queue=queue,
        assets=assets,
        assembly=assembly,
        providers=providers,
        config=config,
        layout=layout,
        voice=voice,
        handoff=handoff,
        export=export,
    )
    return Services(
        config=config,
        layout=layout,
        db=db,
        assets=assets,
        queue=queue,
        assembly=assembly,
        providers=providers,
        voice=voice,
        handoff=handoff,
        export=export,
        projects=projects,
        batch=batch,
        worker=worker,
        reload_engine=reload_engine,
    )
