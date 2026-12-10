from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest

from free_video_studio.domain.errors import ErrorCode, StudioError
from free_video_studio.domain.models import AssetRole, VisualMode
from free_video_studio.infrastructure.providers.base import ResolvedVideoRequest
from free_video_studio.infrastructure.providers.comfyui import ComfyUIClient, validate_engine_url
from free_video_studio.infrastructure.providers.video import ComfyUIVideoProvider
from free_video_studio.infrastructure.providers.workflow_registry import (
    Binding,
    WorkflowInstance,
    canonical_graph_hash,
    load_profiles,
)
from tests.fixtures.media import make_clip


# --------------------------------------------------------------------------
# Mock ComfyUI server (test double for the documented HTTP protocol)
# --------------------------------------------------------------------------
class _Handler(BaseHTTPRequestHandler):
    server_version = "MockComfy/1.0"

    def log_message(self, *args) -> None:  # noqa: D401 - silence
        pass

    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        srv = self.server
        if parsed.path == "/system_stats":
            self._json({"system": {"os": "mock"}, "devices": [{"name": "MockGPU", "vram_total": 8 * 1024**3}]})
        elif parsed.path.startswith("/object_info"):
            self._json({"KSampler": {}, "LoadImage": {}, "SaveVideo": {}})
        elif parsed.path.startswith("/history/"):
            pid = parsed.path.rsplit("/", 1)[-1]
            with srv.lock:  # type: ignore[attr-defined]
                count = srv.history_calls.get(pid, 0)  # type: ignore[attr-defined]
                srv.history_calls[pid] = count + 1  # type: ignore[attr-defined]
                completed = count >= srv.complete_after  # type: ignore[attr-defined]
                outputs = srv.outputs  # type: ignore[attr-defined]
            if not completed:
                self._json({})
            else:
                self._json(
                    {
                        pid: {
                            "status": {"status_str": "success", "messages": []},
                            "outputs": outputs,
                        }
                    }
                )
        elif parsed.path == "/queue":
            self._json(srv.queue_data)  # type: ignore[attr-defined]
        elif parsed.path == "/view":
            data = self.server.view_bytes  # type: ignore[attr-defined]
            try:
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length)
        parsed = urlparse(self.path)
        srv = self.server
        if parsed.path == "/upload/image":
            srv.uploads.append(body)  # type: ignore[attr-defined]
            self._json({"name": "uploaded.png", "subfolder": "", "type": "input"})
        elif parsed.path == "/prompt":
            if srv.delay_prompt:  # type: ignore[attr-defined]
                time.sleep(srv.delay_prompt)  # type: ignore[attr-defined]
            data = json.loads(body)
            srv.prompts.append(data)  # type: ignore[attr-defined]
            if srv.reject_prompt:  # type: ignore[attr-defined]
                self._json(
                    {
                        "error": {"type": "prompt_outputs_failed_validation"},
                        "node_errors": {"2": {"errors": [{"message": "bad text"}]}},
                    },
                    400,
                )
            else:
                self._json({"prompt_id": "pid-1", "number": 1, "node_errors": {}})
        elif parsed.path == "/queue":
            srv.queue_posts.append(json.loads(body))  # type: ignore[attr-defined]
            self._json({})
        elif parsed.path == "/interrupt":
            srv.interrupts += 1  # type: ignore[attr-defined]
            self._json({})
        else:
            self._json({"error": "not found"}, 404)


class MockComfy:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.lock = threading.Lock()  # type: ignore[attr-defined]
        self.httpd.history_calls = {}  # type: ignore[attr-defined]
        self.httpd.complete_after = 0  # type: ignore[attr-defined]
        self.httpd.outputs = {}  # type: ignore[attr-defined]
        self.httpd.view_bytes = b""  # type: ignore[attr-defined]
        self.httpd.uploads = []  # type: ignore[attr-defined]
        self.httpd.prompts = []  # type: ignore[attr-defined]
        self.httpd.queue_posts = []  # type: ignore[attr-defined]
        self.httpd.interrupts = 0  # type: ignore[attr-defined]
        self.httpd.reject_prompt = False  # type: ignore[attr-defined]
        self.httpd.delay_prompt = 0.0  # type: ignore[attr-defined]
        self.httpd.queue_data = {"queue_running": [], "queue_pending": []}  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self.httpd.server_address
        return f"http://{host}:{port}"

    @property
    def state(self):
        return self.httpd

    def __enter__(self) -> "MockComfy":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


# --------------------------------------------------------------------------
# Graph/profile helpers
# --------------------------------------------------------------------------
def sample_graph() -> dict:
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": "placeholder.png"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "placeholder", "clip": ["4", 0]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "bad", "clip": ["4", 0]}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "model.safetensors"}},
        "5": {
            "class_type": "KSampler",
            "inputs": {"seed": 0, "positive": ["2", 0], "negative": ["3", 0],
                       "latent_image": ["6", 0], "model": ["4", 0]},
        },
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 512, "batch_size": 1}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["4", 2]}},
        "8": {"class_type": "SaveVideo", "inputs": {"video": ["7", 0], "filename_prefix": "out"}},
    }


def make_profile_dir(tmp_path: Path, graph: dict, **overrides) -> Path:
    directory = tmp_path / "workflows" / "comfy_test_t2v"
    directory.mkdir(parents=True)
    (directory / "workflow_api.json").write_text(json.dumps(graph), encoding="utf-8")
    profile = {
        "template_only": False,
        "enabled": True,
        "profile_id": "comfy.test.t2v",
        "provider_id": "comfy.test",
        "mode": "t2v",
        "graph_sha256": canonical_graph_hash(graph),
        "runtime_revision": "mock-runtime",
        "model_revision": "mock-model-rev",
        "license_reference": "test fixture only",
        "license_status": "verified_for_intended_use",
        "required_node_classes": sorted({n["class_type"] for n in graph.values()}),
        "model_files": [],
        "native_presets": [
            {"name": "draft", "width": 320, "height": 568, "duration_ms": 1000, "fps": 30, "frames": 30}
        ],
        "bindings": {
            "positive_prompt": {"node_id": "2", "input_name": "text", "value_type": "string"},
            "negative_prompt": {"node_id": "3", "input_name": "text", "value_type": "string"},
            "seed": {"node_id": "5", "input_name": "seed", "value_type": "integer"},
            "image": {"node_id": "1", "input_name": "image", "value_type": "image"},
            "width": {"node_id": "6", "input_name": "width", "value_type": "integer"},
            "height": {"node_id": "6", "input_name": "height", "value_type": "integer"},
        },
        "output_node_ids": ["8"],
        "output_kind": "video",
        "notes": "test only",
    }
    profile.update(overrides)
    (directory / "profile.json").write_text(json.dumps(profile), encoding="utf-8")
    return directory


def load_one(tmp_path: Path, graph: dict | None = None, **overrides) -> WorkflowInstance:
    graph = graph or sample_graph()
    make_profile_dir(tmp_path, graph, **overrides)
    instances = load_profiles(tmp_path / "workflows")
    assert len(instances) == 1
    return instances[0]


def _request(mode: VisualMode = VisualMode.T2V, **kwargs) -> ResolvedVideoRequest:
    params = {"width": 320, "height": 568, "duration_ms": 1000, "seed": 42}
    params.update(kwargs)
    return ResolvedVideoRequest(
        mode=mode,
        prompt="Một ngôi làng Việt Nam \"đẹp\" & bình yên",
        **params,
    )


# --------------------------------------------------------------------------
# Registry/validation tests
# --------------------------------------------------------------------------
def test_template_profile_rejected(tmp_path: Path) -> None:
    instance = load_one(tmp_path, template_only=True)
    with pytest.raises(StudioError) as exc:
        instance.validate_production()
    assert exc.value.code == ErrorCode.WORKFLOW_INVALID


def test_graph_hash_mismatch(tmp_path: Path) -> None:
    graph = sample_graph()
    directory = make_profile_dir(tmp_path, graph)
    graph["2"]["inputs"]["text"] = "changed"
    (directory / "workflow_api.json").write_text(json.dumps(graph), encoding="utf-8")
    instance = load_profiles(tmp_path / "workflows")[0]
    with pytest.raises(StudioError) as exc:
        instance.validate_production()
    assert exc.value.code == ErrorCode.WORKFLOW_INVALID


def test_partner_node_rejected(tmp_path: Path) -> None:
    graph = sample_graph()
    graph["9"] = {"class_type": "KlingAPINode", "inputs": {}}
    instance = load_one(tmp_path, graph)
    with pytest.raises(StudioError) as exc:
        instance.validate_production()
    assert exc.value.code == ErrorCode.PAID_BLOCKED


def test_undeclared_node_rejected(tmp_path: Path) -> None:
    base = sample_graph()
    declared = sorted({n["class_type"] for n in base.values()})
    graph = sample_graph()
    graph["9"] = {"class_type": "MysteryNode", "inputs": {}}
    instance = load_one(tmp_path, graph, required_node_classes=declared)
    with pytest.raises(StudioError) as exc:
        instance.validate_production()
    assert exc.value.code == ErrorCode.WORKFLOW_INVALID


def test_license_unknown_rejected(tmp_path: Path) -> None:
    instance = load_one(tmp_path, license_status="unknown")
    with pytest.raises(StudioError) as exc:
        instance.validate_production()
    assert exc.value.code == ErrorCode.MODEL_LICENSE_UNVERIFIED


def test_binding_only_touches_bound_inputs_and_preserves_unicode(tmp_path: Path) -> None:
    graph = sample_graph()
    instance = load_one(tmp_path, graph)
    original = json.loads(json.dumps(graph))
    prompt = "Cảnh làng quê: \"nắng\" & gió – tiếng Việt"
    bound = instance.bind({"positive_prompt": prompt})
    assert bound["2"]["inputs"]["text"] == prompt
    assert bound["3"]["inputs"]["text"] == original["3"]["inputs"]["text"]
    assert bound["5"]["inputs"]["positive"] == original["5"]["inputs"]["positive"]
    assert graph == original  # original never mutated


def test_binding_to_link_rejected(tmp_path: Path) -> None:
    instance = load_one(tmp_path)
    instance.profile.bindings["broken"] = Binding(
        node_id="5", input_name="positive", value_type="string"
    )
    with pytest.raises(StudioError) as exc:
        instance.bind({"broken": "x"})
    assert exc.value.code == ErrorCode.WORKFLOW_INVALID


def test_wrong_binding_type_rejected(tmp_path: Path) -> None:
    instance = load_one(tmp_path)
    with pytest.raises(StudioError):
        instance.bind({"seed": "not-an-int"})


# --------------------------------------------------------------------------
# HTTP lifecycle
# --------------------------------------------------------------------------
def test_engine_url_validation() -> None:
    assert validate_engine_url("http://127.0.0.1:8188/") == "http://127.0.0.1:8188"
    with pytest.raises(StudioError):
        validate_engine_url("ftp://127.0.0.1")
    with pytest.raises(StudioError):
        validate_engine_url("http://169.254.169.254")
    with pytest.raises(StudioError):
        validate_engine_url("http://0.0.0.0:8188")


def test_unreachable_engine_typed_error() -> None:
    client = ComfyUIClient(base_url="http://127.0.0.1:9", timeout=0.3)
    with pytest.raises(StudioError) as exc:
        client.system_stats()
    assert exc.value.code == ErrorCode.PROVIDER_UNREACHABLE


def test_mock_lifecycle_video(tmp_path: Path) -> None:
    with MockComfy() as mock:
        mock.state.complete_after = 0
        mock.state.outputs = {"8": {"gifs": [{"filename": "out.mp4", "subfolder": "", "type": "output"}]}}
        mock.state.view_bytes = make_clip(tmp_path / "raw.mp4").read_bytes()
        client = ComfyUIClient(base_url=mock.url, timeout=3)
        instance = load_one(tmp_path)
        provider = ComfyUIVideoProvider(client, instance)
        assert provider.health().value == "ready"
        caps = provider.capabilities()
        assert caps.pricing.value == "local_no_api_fee"
        request = _request()
        provider.validate(request)
        submission = provider.submit(request, work_dir=tmp_path / "work")
        assert submission.external_id == "pid-1"
        assert submission.effective["seed"] == 42
        assert len(mock.state.prompts) == 1
        graph = mock.state.prompts[0]["prompt"]
        assert graph["2"]["inputs"]["text"] == request.prompt
        assert graph["5"]["inputs"]["seed"] == 42
        snapshot = provider.status("pid-1")
        assert snapshot.state == "completed"
        result = provider.fetch_result("pid-1", tmp_path / "result")
        assert result.files and result.files[0].is_file()
        assert result.metadata["prompt_id"] == "pid-1"


def test_mock_lifecycle_image_upload_and_video_mode(tmp_path: Path) -> None:
    with MockComfy() as mock:
        mock.state.outputs = {"8": {"gifs": [{"filename": "out.mp4", "subfolder": "", "type": "output"}]}}
        mock.state.view_bytes = b"x" * 100
        client = ComfyUIClient(base_url=mock.url, timeout=3)
        instance = load_one(tmp_path, mode="i2v")
        provider = ComfyUIVideoProvider(client, instance)
        from PIL import Image

        image = tmp_path / "start.png"
        Image.new("RGB", (32, 32), (1, 2, 3)).save(image)
        request = _request(VisualMode.I2V, asset_paths={AssetRole.START_IMAGE.value: [image]})
        provider.submit(request, work_dir=tmp_path / "work")
        assert mock.state.uploads
        graph = mock.state.prompts[0]["prompt"]
        assert graph["1"]["inputs"]["image"] == "uploaded.png"


def test_http_400_node_errors_actionable_no_retry(tmp_path: Path) -> None:
    with MockComfy() as mock:
        mock.state.reject_prompt = True
        client = ComfyUIClient(base_url=mock.url, timeout=3)
        instance = load_one(tmp_path)
        provider = ComfyUIVideoProvider(client, instance)
        with pytest.raises(StudioError) as exc:
            provider.submit(_request(), work_dir=tmp_path / "work")
        assert exc.value.code == ErrorCode.WORKFLOW_INVALID
        assert len(mock.state.prompts) == 1


def test_post_timeout_is_ambiguous(tmp_path: Path) -> None:
    with MockComfy() as mock:
        mock.state.delay_prompt = 1.5
        client = ComfyUIClient(base_url=mock.url, submit_timeout=0.2)
        with pytest.raises(StudioError) as exc:
            client.submit_prompt({"1": {"class_type": "X", "inputs": {}}})
        assert exc.value.code == ErrorCode.SUBMISSION_UNKNOWN


def test_download_size_cap(tmp_path: Path) -> None:
    with MockComfy() as mock:
        mock.state.view_bytes = b"y" * 2048
        client = ComfyUIClient(base_url=mock.url, max_download_mib=0.001)
        target = tmp_path / "out.bin"
        with pytest.raises(StudioError) as exc:
            client.download_view("out.mp4", target=target)
        assert exc.value.code == ErrorCode.MEDIA_INVALID
        assert not target.exists()


def test_unsupported_duration_rejected(tmp_path: Path) -> None:
    with MockComfy() as mock:
        client = ComfyUIClient(base_url=mock.url, timeout=3)
        instance = load_one(tmp_path)
        provider = ComfyUIVideoProvider(client, instance)
        with pytest.raises(StudioError) as exc:
            provider.validate(_request(duration_ms=9999))
        assert exc.value.code == ErrorCode.UNSUPPORTED_SETTING


def test_optional_reference_image_rejected_without_profile_binding(tmp_path: Path) -> None:
    instance = load_one(tmp_path)
    provider = ComfyUIVideoProvider(
        ComfyUIClient(base_url="http://127.0.0.1:8188"), instance
    )
    request = _request(
        asset_paths={AssetRole.SUBJECT_IMAGE.value: [tmp_path / "character.png"]}
    )
    with pytest.raises(StudioError) as exc:
        provider.validate(request)
    assert exc.value.code == ErrorCode.INCOMPATIBLE_ROLE
    assert "nhân vật" in exc.value.message_vi


def test_separate_character_and_background_bindings_are_sent_to_workflow(
    tmp_path: Path,
) -> None:
    from PIL import Image

    graph = sample_graph()
    graph["9"] = {"class_type": "LoadImage", "inputs": {"image": "character.png"}}
    graph["10"] = {"class_type": "LoadImage", "inputs": {"image": "background.png"}}
    instance = load_one(tmp_path, graph)
    instance.profile.bindings["subject_image"] = Binding(
        node_id="9", input_name="image", value_type="image"
    )
    instance.profile.bindings["background_image"] = Binding(
        node_id="10", input_name="image", value_type="image"
    )
    character = tmp_path / "character.png"
    background = tmp_path / "background.png"
    Image.new("RGB", (32, 32), (20, 40, 60)).save(character)
    Image.new("RGB", (32, 32), (60, 40, 20)).save(background)

    with MockComfy() as mock:
        provider = ComfyUIVideoProvider(
            ComfyUIClient(base_url=mock.url, timeout=3), instance
        )
        request = _request(
            asset_paths={
                AssetRole.SUBJECT_IMAGE.value: [character],
                AssetRole.REFERENCE_IMAGE.value: [background],
            }
        )
        provider.submit(request, work_dir=tmp_path / "work")

    submitted_graph = mock.state.prompts[0]["prompt"]
    assert submitted_graph["9"]["inputs"]["image"] == "uploaded.png"
    assert submitted_graph["10"]["inputs"]["image"] == "uploaded.png"
    assert len(mock.state.uploads) == 2


def test_cancel_only_pending_never_interrupts_running(tmp_path: Path) -> None:
    with MockComfy() as mock:
        client = ComfyUIClient(base_url=mock.url, timeout=3)
        instance = load_one(tmp_path)
        provider = ComfyUIVideoProvider(client, instance)
        mock.state.queue_data = {"queue_running": [], "queue_pending": [[0, "pid-1", {}, {}, []]]}
        assert provider.cancel("pid-1") is True
        assert mock.state.queue_posts == [{"delete": ["pid-1"]}]
        mock.state.queue_data = {"queue_running": [[0, "pid-1", {}, {}, []]], "queue_pending": []}
        assert provider.cancel("pid-1") is False
        assert mock.state.interrupts == 0
