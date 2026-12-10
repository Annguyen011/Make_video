from __future__ import annotations

import json
from pathlib import Path

from free_video_studio.application.services import Services
from free_video_studio.domain.models import TaskState, VisualMode
from free_video_studio.domain.project import ExportConfig, ProjectInput
from free_video_studio.domain.scene import SceneInput
from tests.fixtures.fake_provider import FakeVideoProvider


def test_project_pipeline_exports_bundle(services: Services, tmp_path: Path) -> None:
    services.providers.register_video(FakeVideoProvider(tmp_path))
    project = ProjectInput(
        title="Xuất thử",
        scenes=[SceneInput(mode=VisualMode.T2V, prompt="một cảnh đẹp")],
        export=ExportConfig(width=320, height=568, fps=30),
    )
    services.projects.create(project)
    services.projects.enqueue(project.id)
    for _ in range(12):
        if services.worker.tick() is None:
            break
    tasks = services.queue.list_tasks(project_id=project.id)
    by_kind = {t.kind: t for t in tasks}
    assert by_kind["EXPORT"].state == TaskState.SUCCEEDED.value, [
        (t.kind, t.state, t.error_code, t.error_message) for t in tasks
    ]
    export_task = by_kind["EXPORT"]
    export_dir = services.layout.root / export_task.effective_json["export_dir"]
    for name in ("final.mp4", "manifest.json", "qa_report.json", "credits.txt"):
        assert (export_dir / name).is_file(), name
    manifest = json.loads((export_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["final_sha256"]
    assert manifest["final_width"] == 320
    assert manifest["final_height"] == 568
    assert manifest["ai_disclosure"]
    qa = json.loads((export_dir / "qa_report.json").read_text(encoding="utf-8"))
    assert qa["decodable"] is True
    assert services.projects.get(project.id).state == "COMPLETED"
