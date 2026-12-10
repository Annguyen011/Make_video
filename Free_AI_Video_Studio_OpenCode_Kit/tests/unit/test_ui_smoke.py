from __future__ import annotations

import sys

import pytest

from free_video_studio.application.environment import EngineStatus
from free_video_studio.config import AppConfig
from free_video_studio.domain.models import AssetRole, VisualMode
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from free_video_studio.ui.context import AppContext
from free_video_studio.ui.design_system import stylesheet_for_theme
from free_video_studio.ui.main_window import MainWindow

pytest.importorskip("PySide6")

from PySide6.QtCore import QProcess, QThreadPool, QTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QScrollArea,
    QTextEdit,
)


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
    assert len(win._nav_rows) == 13
    assert win.stack.count() == 13
    labels = [win.sidebar.item(row).text() for row in win._nav_rows.values()]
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
    assert (
        "ảnh đầu vào không bắt buộc" in create_page.status.text().lower()
    )  # type: ignore[attr-defined]
    assert "profile tạo ảnh t2i" in create_page.status.text().lower()  # type: ignore[attr-defined]
    assert (
        "workflow video auto i2v" in create_page.status.text().lower()
    )  # type: ignore[attr-defined]
    # Switch to local I2V mode: should be available (real FFmpeg render, no AI).
    for i in range(create_page.mode.count()):
        if create_page.mode.itemData(i) == VisualMode.I2V:
            create_page.mode.setCurrentIndex(i)
            break
    assert create_page.generate.isEnabled() is True  # type: ignore[attr-defined]
    assert "local" in create_page.status.text().lower() or "ken burns" in create_page.status.text().lower()  # type: ignore[attr-defined]
    assert "không phải sinh video bằng ai" in create_page.guidance.body_label.text().lower()  # type: ignore[attr-defined]
    assert create_page.duration.value() == 5  # type: ignore[attr-defined]
    assert create_page.ratio.currentData() == "9:16"  # type: ignore[attr-defined]


def test_shell_collapse_and_navigation(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    win.toggle_sidebar()
    assert win.sidebar.width() == 68
    assert win.sidebar.item(win._nav_rows["create"]).text() == ""

    win.goto_page("queue")
    assert win.stack.currentIndex() == win._page_indexes["queue"]
    assert win.page_context.text() == "Hàng đợi"

    win.toggle_sidebar()
    assert win.sidebar.width() == 224
    assert win.sidebar.item(win._nav_rows["create"]).text() == "Tạo nhanh"


def test_shared_theme_tokens_include_dark_light_and_system(qtbot) -> None:
    dark = stylesheet_for_theme("dark")
    light = stylesheet_for_theme("light")
    system = stylesheet_for_theme("system")
    assert "#0C0E13" in dark
    assert "#F4F5F9" in light
    assert "QMainWindow" in system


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


def test_cpu_only_comfy_startup_retries_once_with_cpu_flag(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["providers"]
    restarted: list[bool] = []
    page.start_comfy = lambda: restarted.append(True)  # type: ignore[attr-defined,method-assign]

    page._append_comfy_log(  # type: ignore[attr-defined]
        "AssertionError: Torch not compiled with CUDA enabled"
    )

    assert "--cpu" in page.comfy_cmd_edit.text()  # type: ignore[attr-defined]
    assert page._cpu_retry_pending  # type: ignore[attr-defined]
    page._retry_cpu_mode(1, None)  # type: ignore[attr-defined]
    qtbot.waitUntil(lambda: bool(restarted))
    assert not page._cpu_retry_pending  # type: ignore[attr-defined]
    page._retry_cpu_mode(1, None)  # type: ignore[attr-defined]
    assert len(restarted) == 1


def test_closing_main_window_stops_app_owned_comfy_process(
    qtbot, ctx: AppContext, tmp_path
) -> None:
    main_script = tmp_path / "main.py"
    main_script.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["providers"]
    manager = page._comfy_manager  # type: ignore[attr-defined]
    worker = ctx.services.worker  # type: ignore[union-attr]
    worker.start()
    manager.start(
        comfy_dir=tmp_path,
        python_exe=sys.executable,
        target_url="http://127.0.0.1:1",
    )
    qtbot.waitUntil(
        lambda: manager.process.state() == QProcess.ProcessState.Running,
        timeout=5000,
    )

    win.close()

    assert manager.shutting_down
    assert manager.process.state() == QProcess.ProcessState.NotRunning
    assert not worker.running


def test_create_fields_remain_accessible_in_small_window(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(800, 520)
    win.goto_page("create")
    win.show()
    qtbot.wait(50)

    page = win.pages["create"]
    scroll_area = win.stack.widget(win._page_indexes["create"])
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
    page.theme.setCurrentIndex(page.theme.findData("light"))  # type: ignore[attr-defined]
    page.save()  # type: ignore[attr-defined]
    from free_video_studio.infrastructure.db.repositories import get_setting

    with ctx.db.session() as session:
        assert get_setting(session, "theme") == "light"


def test_project_page_creates_prompt_first_auto_image_draft(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["project"]

    assert not page.run_btn.isEnabled()  # type: ignore[attr-defined]
    assert not page.save_prompt_btn.isEnabled()  # type: ignore[attr-defined]

    def complete_project_dialog() -> None:
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, QDialog)
        title = dialog.findChild(QLineEdit, "projectTitleInput")
        prompt = dialog.findChild(QTextEdit, "scenePromptInput")
        buttons = dialog.findChild(QDialogButtonBox, "createProjectButtons")
        assert title is not None and prompt is not None and buttons is not None
        title.setText("Test video")
        prompt.setPlainText("A quiet forest at sunrise")
        create = buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert create is not None
        create.click()

    QTimer.singleShot(0, complete_project_dialog)
    page._create_project()  # type: ignore[attr-defined]

    project = page._current()  # type: ignore[attr-defined]
    assert project is not None
    assert project.title == "Test video"
    assert project.input.scenes[0].mode == VisualMode.AUTO_I2V
    assert project.input.scenes[0].prompt == "A quiet forest at sunrise"
    assert page.prompt_edit.toPlainText() == "A quiet forest at sunrise"  # type: ignore[attr-defined]
    assert page.run_btn.isEnabled()  # type: ignore[attr-defined]
    assert page.save_prompt_btn.isEnabled()  # type: ignore[attr-defined]
