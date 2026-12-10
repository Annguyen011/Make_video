from __future__ import annotations

import httpx

from free_video_studio.application.environment import check_engine, classify_engine_error


class _Resp:
    def __init__(self, status_code=200, payload=None, text="", content_type="application/json", json_exc=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text
        self.headers = {"content-type": content_type}
        self._json_exc = json_exc

    def json(self):
        if self._json_exc:
            raise self._json_exc
        return self._payload


class _Client:
    def __init__(self, *, response=None, exc=None, **kwargs):
        self._response = response
        self._exc = exc

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def get(self, url):
        if self._exc:
            raise self._exc
        return self._response


def test_check_engine_connection_refused(monkeypatch):
    def fake_client(*args, **kwargs):
        return _Client(exc=httpx.ConnectError("Connection refused"))

    monkeypatch.setattr(httpx, "Client", fake_client)
    st = check_engine("http://127.0.0.1:8188")
    assert st.reachable is False
    assert "connection refused" in st.detail.lower() or "chưa chạy" in st.detail.lower()


def test_check_engine_timeout(monkeypatch):
    monkeypatch.setattr(httpx, "Client", lambda *a, **k: _Client(exc=httpx.ReadTimeout("timed out")))
    st = check_engine("http://127.0.0.1:8188")
    assert st.reachable is False
    assert "timeout" in st.detail.lower() or "hết thời gian" in st.detail.lower()


def test_check_engine_invalid_json(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **k: _Client(response=_Resp(status_code=200, payload=None, text="not json", json_exc=ValueError("bad"))),
    )
    st = check_engine("http://127.0.0.1:8188")
    assert st.reachable is False
    assert "json" in st.detail.lower()


def test_check_engine_non_comfy_json(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **k: _Client(response=_Resp(status_code=200, payload={"hello": "world"})),
    )
    st = check_engine("http://127.0.0.1:8188")
    assert st.reachable is False
    assert "không giống comfyui" in st.detail.lower()


def test_check_engine_ready(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **k: _Client(response=_Resp(status_code=200, payload={"system": {"ram": 1}, "devices": []})),
    )
    st = check_engine("http://127.0.0.1:8188/")
    assert st.reachable is True
    assert st.system_stats["system"]["ram"] == 1


def test_check_engine_normalizes_url(monkeypatch):
    seen = {}

    class C(_Client):
        def get(self, url):
            seen["url"] = url
            return _Resp(status_code=200, payload={"system": {}})

    monkeypatch.setattr(httpx, "Client", lambda *a, **k: C())
    st = check_engine("http://127.0.0.1:8188/system_stats")
    assert seen["url"] == "http://127.0.0.1:8188/system_stats"
    assert st.url == "http://127.0.0.1:8188"
    assert st.reachable is True


def test_classify_dns_error():
    msg = classify_engine_error(httpx.ConnectError("[Errno -2] Name or service not known"))
    assert "dns" in msg.lower() or "phân giải" in msg.lower()
