"""Centralized colors for the desktop UI."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeTokens:
    background: str
    sidebar: str
    surface: str
    elevated: str
    border: str
    accent: str
    accent_hover: str
    text: str
    secondary_text: str
    muted_text: str
    success: str
    warning: str
    error: str
    information: str
    selection: str


DARK = ThemeTokens(
    background="#0C0E13",
    sidebar="#10121A",
    surface="#151822",
    elevated="#1C202B",
    border="#2B3040",
    accent="#7862EC",
    accent_hover="#8975F5",
    text="#F3F4F8",
    secondary_text="#B4BAC8",
    muted_text="#9299AA",
    success="#43C59E",
    warning="#F2BE74",
    error="#F87171",
    information="#77A8F8",
    selection="#302B55",
)

LIGHT = ThemeTokens(
    background="#F4F5F9",
    sidebar="#ECEEF4",
    surface="#FFFFFF",
    elevated="#F8F9FC",
    border="#D8DBE5",
    accent="#6553D8",
    accent_hover="#5441C6",
    text="#191B24",
    secondary_text="#444958",
    muted_text="#697080",
    success="#087A55",
    warning="#805000",
    error="#B4232D",
    information="#245CB0",
    selection="#E5E0FF",
)


def tokens_for(theme: str) -> ThemeTokens:
    return LIGHT if theme == "light" else DARK
