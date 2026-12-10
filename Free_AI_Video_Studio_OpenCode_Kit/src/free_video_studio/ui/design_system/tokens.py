"""Centralized design tokens for the VS Code-inspired UI.

Default theme: VS Code Dark Modern.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeTokens:
    # Core surfaces
    background: str       # Main window background
    activity_bar: str     # Left activity bar
    sidebar: str          # Explorer / settings sidebar
    editor: str           # Central editor background
    input: str            # Text input / combobox background
    border: str           # Subtle borders
    # Text
    text: str             # Primary text
    secondary_text: str   # Secondary / muted text
    disabled_text: str    # Disabled text
    # Accents
    accent: str           # Primary accent (VS Code blue)
    accent_hover: str     # Accent hover
    accent_active: str    # Active selection
    # Status
    success: str
    warning: str
    error: str
    information: str
    # Selection
    selection: str
    # Badges / status indicators
    status_ok: str
    status_busy: str
    status_error: str
    status_idle: str


# VS Code Dark Modern
DARK = ThemeTokens(
    background="#1E1E1E",
    activity_bar="#181818",
    sidebar="#252526",
    editor="#1F1F1F",
    input="#313131",
    border="#3C3C3C",
    text="#CCCCCC",
    secondary_text="#969696",
    disabled_text="#6A6A6A",
    accent="#007ACC",
    accent_hover="#006CA3",
    accent_active="#005A9E",
    success="#4EC9B0",
    warning="#CCA700",
    error="#F44747",
    information="#3794FF",
    selection="#3E3E42",
    status_ok="#4EC9B0",
    status_busy="#CCA700",
    status_error="#F44747",
    status_idle="#969696",
)

# Light theme (VS Code Light Modern)
LIGHT = ThemeTokens(
    background="#FFFFFF",
    activity_bar="#F3F3F3",
    sidebar="#F9F9FA",
    editor="#FFFFFF",
    input="#F3F3F3",
    border="#D4D4D4",
    text="#333333",
    secondary_text="#666666",
    disabled_text="#999999",
    accent="#006CCF",
    accent_hover="#005A9E",
    accent_active="#004578",
    success="#0E8A5C",
    warning="#B8860B",
    error="#C42B1C",
    information="#007ACC",
    selection="#E5E5E5",
    status_ok="#0E8A5C",
    status_busy="#B8860B",
    status_error="#C42B1C",
    status_idle="#999999",
)


def tokens_for(theme: str) -> ThemeTokens:
    return LIGHT if theme == "light" else DARK
