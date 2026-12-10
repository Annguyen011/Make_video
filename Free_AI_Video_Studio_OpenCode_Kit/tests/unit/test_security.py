from __future__ import annotations

from free_video_studio.infrastructure.logging import redact, redact_mapping


def test_redact_bearer_and_keys() -> None:
    text = "Authorization: Bearer abc.def.ghi api_key=super-secret token: xyz"
    cleaned = redact(text)
    assert "abc.def.ghi" not in cleaned
    assert "super-secret" not in cleaned
    assert "xyz" not in cleaned
    assert "[REDACTED]" in cleaned


def test_redact_mapping_nested() -> None:
    data = {
        "api_key": "secret",
        "nested": {"cookie": "session=abc", "note": "Bearer tok123"},
        "safe": "hello",
    }
    out = redact_mapping(data)
    assert out["api_key"] == "[REDACTED]"
    assert out["nested"]["cookie"] == "[REDACTED]"
    assert "tok123" not in out["nested"]["note"]
    assert out["safe"] == "hello"
