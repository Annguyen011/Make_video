"""Qt helpers shared by pages."""

from __future__ import annotations

from typing import Any, Callable

from shiboken6 import isValid


def safe_callback(widget: Any, fn: Callable[..., None]) -> Callable[..., None]:
    """Wrap an async callback so it is dropped once the owning widget is gone."""

    def wrapped(*args: Any, **kwargs: Any) -> None:
        try:
            if widget is None or not isValid(widget):
                return
        except RuntimeError:
            return
        fn(*args, **kwargs)

    return wrapped
