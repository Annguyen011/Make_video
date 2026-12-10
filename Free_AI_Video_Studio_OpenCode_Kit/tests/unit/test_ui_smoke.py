from __future__ import annotations


import pytest

from free_video_studio.application.environment import EngineStatus
from free_video_studio.config import AppConfig
from free_video_studio.domain.models import AssetRole, VisualMode
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from free_video_studio.ui.context import AppContext
from free_video_studio.ui.main_window import MainWindow

pytest.importorskip("PySide6")

from PySide6.QtCore import QThreadPool  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QScrollArea  # noqa: E402


@pytest.fixture(autouse=True)
def _drain_workers():
    yield
    QThreadPool.globalInstance().waitForDone(10_000)


@pytest.fixture()
def ctx(migrated_config: AppConfig, db: Database) -> AppContext:
    from free_video_studio.application.services import build_services

    layout = WorkspaceLayout(migrated_config.workspace_dir).ensure()
    services = build_services(migrated_config, layout, db)
    return AppContext(config=migrated_config, layout=layout, db=db, services=services)


def test_main_window_builds_all_navigation(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    assert win.sidebar.count() == 13
    assert win.stack.count() == 13
    labels = [win.sidebar.item(i).text() for i in range(win.sidebar.count())]
    assert "Tổng quan" in labels
    assert "Tạo nhanh" in labels
    assert "Cài đặt" in labels
    # T01: no AI engine -> AI-only mode disabled with reason, app still usable.
    # Local FFmpeg slideshow (I2V) IS available (real render, not generative AI).
    create_page = win.pages["create"]
    assert create_page.current_mode == VisualMode.AUTO_I2V  # type: ignore[attr-defined]
    assert AssetRole.SUBJECT_IMAGE in create_page.role_pickers  # type: ignore[attr-defined]
    assert AssetRole.REFERENCE_IMAGE in create_page.role_pickers  # type: ignore[attr-defined]
    assert create_page.generate.isEnabled() is False  # type: ignore[attr-defined]
    # Switch to local I2V mode: should be available (real FFmpeg render, no AI).
    for i in range(create_page.mode.count()):
        if create_page.mode.itemData(i) == VisualMode.I2V:
            create_page.mode.setCurrentIndex(i)
            break
    assert create_page.generate.isEnabled() is True  # type: ignore[attr-defined]
    assert "local" in create_page.status.text().lower() or "ken burns" in create_page.status.text().lower()  # type: ignore[attr-defined]
    assert create_page.duration.value() == 5  # type: ignore[attr-defined]
    assert create_page.ratio.currentData() == "9:16"  # type: ignore[attr-defined]


def test_providers_page_navigation_and_guidance(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    win.goto_page("providers")
    page = win.pages["providers"]
    page.on_shown()  # type: ignore[attr-defined]

    assert page.run_comfy_btn.isEnabled()  # type: ignore[attr-defined]
    assert not page.stop_comfy_btn.isEnabled()  # type: ignore[attr-defined]
    page._apply_connection_status(  # type: ignore[attr-defined]
        EngineStatus(
            url="http://127.0.0.1:8188",
            reachable=True,
            system_stats={"system": {}, "devices": []},
        )
    )
    assert "workflow profile" in page.next_step_label.text().lower()  # type: ignore[attr-defined]


def test_create_fields_remain_accessible_in_small_window(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(800, 520)
    win.goto_page("create")
    win.show()
    qtbot.wait(50)

    page = win.pages["create"]
    scroll_area = win.stack.widget(win.sidebar.currentRow())
    assert isinstance(scroll_area, QScrollArea)
    assert scroll_area.widget() is page
    assert scroll_area.verticalScrollBar().maximum() > 0
    assert page.prompt.width() >= 120  # type: ignore[attr-defined]


def test_reference_picker_shows_selected_image_preview(qtbot, ctx: AppContext, tmp_path) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["create"]
    source = tmp_path / "subject.png"
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(0xFF336699)
    assert image.save(str(source))
    asset = ctx.services.assets.import_file(source)  # type: ignore[union-attr]

    picker = page.role_pickers[AssetRole.SUBJECT_IMAGE]  # type: ignore[attr-defined]
    picker.set_asset_id(asset.id)

    assert picker.preview is not None
    assert not picker.preview.pixmap().isNull()
    assert "subject" in picker.name.text()


def test_queue_refresh_timer_only_runs_while_visible(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    win.goto_page("queue")
    queue = win.pages["queue"]
    assert queue.timer.isActive()  # type: ignore[attr-defined]

    win.goto_page("create")
    assert not queue.timer.isActive()  # type: ignore[attr-defined]


def test_settings_persist(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["settings"]
    page.theme.setCurrentText("light")
    page.save()  # type: ignore[attr-defined]
    from free_video_studio.infrastructure.db.repositories import get_setting

    with ctx.db.session() as session:
        assert get_setting(session, "theme") == "light"
