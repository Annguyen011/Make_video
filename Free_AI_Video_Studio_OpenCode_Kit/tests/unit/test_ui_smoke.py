from __future__ import annotations

import subprocess
import sys

import pytest

from free_video_studio.application.voicebox_manager import VoiceboxManager
from free_video_studio.application.environment import EngineStatus
from free_video_studio.config import AppConfig
from free_video_studio.domain.models import AssetRole, VisualMode
from free_video_studio.infrastructure.db.session import Database
from free_video_studio.infrastructure.storage.paths import WorkspaceLayout
from free_video_studio.ui.context import AppContext
from free_video_studio.ui.design_system import stylesheet_for_theme
from free_video_studio.ui.main_window import MainWindow

pytest.importorskip("PySide6")

from PySide6.QtCore import QProcess, QSize, QThreadPool, QTimer  # noqa: E402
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


def test_main_window_builds_all_pages(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    # All 14 page factories registered (lazy creation on first access).
    assert len(win._page_factories) == 14
    expected_keys = {
        "overview", "create", "motion", "project", "image", "voice", "audio",
        "batch", "queue", "library", "compose", "providers", "guide", "settings",
    }
    assert set(win._page_factories.keys()) == expected_keys

    # Access each page to force lazy creation.
    for key in expected_keys:
        page = win.pages[key]
        assert page is not None

    # Activity bar has all expected items.
    assert len(win._activity_items) == 10
    assert "home" in win._activity_items
    assert "voice" in win._activity_items
    assert "settings" in win._activity_items

    # T01: no AI engine -> AI-only mode disabled with reason, app still usable.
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
            create_page.reload()  # debounce timer hasn't fired yet; run directly
            break
    assert create_page.generate.isEnabled() is True  # type: ignore[attr-defined]
    assert "local" in create_page.status.text().lower() or "ken burns" in create_page.status.text().lower()  # type: ignore[attr-defined]
    assert "không phải sinh video bằng ai" in create_page.guidance.body_label.text().lower()  # type: ignore[attr-defined]
    assert create_page.duration.value() == 5  # type: ignore[attr-defined]
    assert create_page.ratio.currentData() == "9:16"  # type: ignore[attr-defined]


def test_activity_bar_switches_tabs(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    # Activate voice activity -> opens Voice page tab.
    win._activate_activity("voice")
    assert win.tab_widget.count() >= 1
    assert win._current_page_key == "voice"

    # Activate queue activity -> opens Queue tab.
    win._activate_activity("queue")
    assert win._current_page_key == "queue"

    # Re-activating same activity doesn't duplicate tabs.
    win._activate_activity("voice")
    voice_tabs = sum(
        1 for i in range(win.tab_widget.count())
        if win.tab_widget.tabText(i) and "Voice" in win.tab_widget.tabText(i)
    )
    assert voice_tabs <= 1


def test_tabs_remain_readable_when_many_pages_are_open(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(900, 520)
    win.show()

    for key in ("home", "explorer", "videocam", "image", "voice", "audio", "editor", "assets"):
        win._activate_activity(key)
    qtbot.wait(30)

    tab_bar = win.tab_widget.tabBar()
    assert tab_bar.usesScrollButtons()
    assert not tab_bar.expanding()
    assert tab_bar.elideMode().name == "ElideRight"
    assert tab_bar.count() == 8
    assert win.tab_widget.tabText(1) == "Dự án & tài nguyên"


def test_ai_models_page_scrolls_in_a_small_window(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(820, 500)
    win.show()
    win._activate_activity("providers")
    qtbot.wait(50)

    page = win.pages["providers"]
    scroll_area = win._page_scroll_areas["providers"]
    assert isinstance(scroll_area, QScrollArea)
    assert scroll_area.widget() is page
    assert scroll_area.verticalScrollBar().maximum() > 0
    assert page.table.columnCount() == 5  # type: ignore[attr-defined]
    assert page.table.columnWidth(0) >= 160  # type: ignore[attr-defined]


def test_activity_icons_have_contrast_and_scale_with_window(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(1600, 1000)
    win.show()
    qtbot.wait(30)

    active = win._activity_items["home"]
    inactive = win._activity_items["videocam"]
    large_icon_size = inactive.iconSize()
    active_image = active.icon().pixmap(active.iconSize()).toImage()
    inactive_image = inactive.icon().pixmap(inactive.iconSize()).toImage()
    active_pixels = [
        active_image.pixelColor(x, y)
        for y in range(active_image.height())
        for x in range(active_image.width())
        if active_image.pixelColor(x, y).alpha() > 0
    ]
    inactive_pixels = [
        inactive_image.pixelColor(x, y)
        for y in range(inactive_image.height())
        for x in range(inactive_image.width())
        if inactive_image.pixelColor(x, y).alpha() > 0
    ]
    assert active_pixels and max(pixel.red() for pixel in active_pixels) > 240
    assert inactive_pixels and max(pixel.red() for pixel in inactive_pixels) >= 140

    win.resize(1000, 600)
    qtbot.wait(30)
    assert inactive.iconSize().width() < large_icon_size.width()
    assert inactive.iconSize().width() >= 18

    win._apply_theme("light")
    light_icon = inactive.icon().pixmap(inactive.iconSize()).toImage()
    assert any(
        light_icon.pixelColor(x, y).red() == 102
        and light_icon.pixelColor(x, y).alpha() > 0
        for y in range(light_icon.height())
        for x in range(light_icon.width())
    )


def test_shared_theme_tokens_include_dark_light_and_system(qtbot) -> None:
    dark = stylesheet_for_theme("dark")
    light = stylesheet_for_theme("light")
    system = stylesheet_for_theme("system")
    assert "#1E1E1E" in dark  # VS Code dark background
    assert "#FFFFFF" in light  # Light background
    assert "QMainWindow" in system


def test_providers_page_navigation_and_guidance(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.show()

    win._activate_activity("providers")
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


def test_comfy_ready_reloads_profiles_without_crashing(
    qtbot, ctx: AppContext, monkeypatch
) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["providers"]
    reloaded_urls: list[str] = []
    monkeypatch.setattr(
        ctx.services,
        "reload_engine",
        lambda url: reloaded_urls.append(url),
    )
    status = EngineStatus(
        url="http://127.0.0.1:8188",
        reachable=True,
        system_stats={"system": {}, "devices": []},
    )

    page._comfy_manager.ready_changed.emit(status)  # type: ignore[attr-defined]

    assert reloaded_urls == ["http://127.0.0.1:8188"]
    assert page._engine_reachable is True  # type: ignore[attr-defined]
    assert "đang chạy" in page.status_detail.text().lower()  # type: ignore[attr-defined]


def test_comfy_ready_surfaces_profile_reload_error(
    qtbot, ctx: AppContext, monkeypatch
) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["providers"]

    def fail_reload(_url: str) -> None:
        raise RuntimeError("workflow profile không hợp lệ")

    monkeypatch.setattr(ctx.services, "reload_engine", fail_reload)
    status = EngineStatus(
        url="http://127.0.0.1:8188",
        reachable=True,
        system_stats={"system": {}, "devices": []},
    )

    page._comfy_manager.ready_changed.emit(status)  # type: ignore[attr-defined]

    assert page._engine_reachable is True  # type: ignore[attr-defined]
    assert (
        "không nạp lại được workflow profile" in page.status_detail.text().lower()
    )
    assert "workflow profile không hợp lệ" in page.comfy_log.toPlainText()  # type: ignore[attr-defined]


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
    voicebox = VoiceboxManager(tmp_path / "voicebox-tools")
    voicebox_process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    voicebox.process = voicebox_process
    ctx.extras["voicebox_manager"] = voicebox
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
    assert voicebox_process.poll() is not None
    assert not worker.running


def test_create_fields_remain_accessible_in_small_window(qtbot, ctx: AppContext) -> None:
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.resize(800, 520)
    win._activate_activity("create")
    win.show()
    qtbot.wait(50)

    page = win.pages["create"]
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

    win._activate_activity("queue")
    queue = win.pages["queue"]
    assert queue.timer.isActive()  # type: ignore[attr-defined]

    win._activate_activity("create")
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


def test_voicebox_install_does_not_delete_an_existing_invalid_folder(tmp_path) -> None:
    manager = VoiceboxManager(tmp_path / "tools")
    manager.repo_dir.mkdir()
    existing_file = manager.repo_dir / "keep.txt"
    existing_file.write_text("user data", encoding="utf-8")

    with pytest.raises(RuntimeError, match="đã tồn tại nhưng không hợp lệ"):
        manager.ensure_cloned()

    assert existing_file.read_text(encoding="utf-8") == "user data"


def test_voicebox_start_does_not_install_without_explicit_opt_in(tmp_path) -> None:
    manager = VoiceboxManager(tmp_path / "tools")

    with pytest.raises(RuntimeError, match="Bấm Cài Voicebox trước"):
        manager.ensure_running()

    assert not manager.repo_dir.exists()


def test_voicebox_clone_preview_requires_local_approval(
    qtbot, ctx: AppContext, tmp_path
) -> None:
    from free_video_studio.domain.models import ProviderHealth
    from free_video_studio.infrastructure.db.models import VoiceProfile as VoiceProfileRow
    from free_video_studio.ui.pages.voice_page import VoicePage
    from tests.fixtures.media import make_tone

    services = ctx.services
    audio = services.assets.import_file(make_tone(tmp_path / "voice.wav", duration=2))
    consent = services.voice.create_consent(
        scope="voice_clone", allowed_use="my own test voice", attested_by_user=True
    )
    profile = services.voice.create_clone_profile(
        engine_profile_id="voicebox.local",
        reference_asset_id=audio.id,
        consent_id=consent.id,
    )
    with ctx.db.session() as session:
        row = session.get(VoiceProfileRow, profile.id)
        assert row is not None
        row.preset_id = "managed-clone"

    class VoiceboxStub:
        provider_id = "voicebox.local"

        def health(self):
            return ProviderHealth.READY

        def list_voices(self):
            return [
                {"id": "managed-clone", "name": "Managed clone", "kind": "cloned"},
                {"id": "external-preset", "name": "Preset voice", "kind": "preset"},
            ]

    services.providers.speech.clear()
    services.providers.register_speech(VoiceboxStub())  # type: ignore[arg-type]
    page = VoicePage(ctx)
    qtbot.addWidget(page)
    page.reload()
    selected_ids = [
        page.preview_profile.itemData(index)
        for index in range(page.preview_profile.count())
    ]

    assert "remote::managed-clone" not in selected_ids
    assert "remote::external-preset" in selected_ids
    assert f"local::{profile.id}" not in selected_ids

    services.voice.approve_profile(profile.id)
    page.reload()
    selected_ids = [
        page.preview_profile.itemData(index)
        for index in range(page.preview_profile.count())
    ]
    assert "remote::managed-clone" in selected_ids
    assert f"local::{profile.id}" in selected_ids
