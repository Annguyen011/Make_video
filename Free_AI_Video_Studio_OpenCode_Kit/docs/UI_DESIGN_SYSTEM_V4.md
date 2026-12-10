# UI Design System V4

This document describes the visual system currently used by the PySide6 desktop app. It is an
implementation reference, not a claim that every page has already been redesigned.

## Principles

- Keep the next useful action visible and explain prerequisites before a task is queued.
- Use the same visual language across navigation, forms, tables, dialogs, previews, and status.
- Preserve access to controls in small windows by allowing page content to scroll.
- Make system state and capability explicit. A reachable ComfyUI server is not proof that a
  compatible model or workflow is ready.
- Do not label imported media or FFmpeg-rendered Ken Burns output as AI-generated.
- Keep media references optional in prompt-first modes; show required roles only for modes that
  actually require them.

## Theme tokens

Color values are centralized in `src/free_video_studio/ui/design_system/tokens.py`.

| Token | Dark | Light | Purpose |
|---|---|---|---|
| Background | `#0C0E13` | `#F4F5F9` | Main page canvas |
| Sidebar | `#10121A` | `#ECEEF4` | Navigation surface |
| Surface | `#151822` | `#FFFFFF` | Cards, fields, and tables |
| Elevated | `#1C202B` | `#F8F9FC` | Hover and secondary surfaces |
| Accent | `#7862EC` | `#6553D8` | Primary actions and focus |
| Success | `#43C59E` | `#087A55` | Confirmed healthy/success state |
| Warning | `#F2BE74` | `#805000` | Attention and prerequisites |
| Error | `#F87171` | `#B4232D` | Failure and destructive state |

Text, border, selection, and information colors are defined alongside these values. Components
should use the shared stylesheet and object names instead of introducing page-specific inline
colors.

## Typography and layout

- Prefer Inter, Noto Sans, or Segoe UI, with the system font as fallback.
- Body text is 13 px; page titles are 26 px; section headings are 16 px.
- Use short labels and wrapped helper text. Avoid relying on color alone to convey status.
- Primary and secondary buttons have a clear hierarchy; destructive actions use the danger style.
- Inputs have a visible focus border and consistent padding.
- Tables keep a readable header and alternating row surface.
- On narrow windows, place long forms inside a scroll area instead of clipping controls.

## Shared components

- `GuidancePanel`: concise status/prerequisite text and an optional action.
- `heroCard`, `statusCard`, and `metricCard`: shared surfaces for overview and status content.
- `statusBadge`: state-specific styling for confirmed success, warning, error, and neutral status.
- `AssetPicker` and media preview widgets: show the selected asset and its role without requiring
  users to infer which reference was attached.

Use the shared components where their semantics fit; do not add a decorative panel where a normal
field label or validation message is clearer.

## Themes and persistence

The Settings page supports dark, light, and system color-scheme modes. The selected mode is stored
in app settings and applied immediately. `system` resolves through Qt's system color-scheme hint;
if the desktop does not expose a light scheme, the current resolver uses dark.

## Accessibility and truthful status

- Keep controls keyboard-operable and provide accessible names for icon-only or compact actions.
- Retain readable text labels when the sidebar is collapsed.
- Disabled controls should explain why they are unavailable.
- Distinguish “service connected” from “generation ready”; report missing image and video workflow
  profiles separately for AUTO I2V.
- When a local FFmpeg path is available, identify it as local/non-AI and state its input
  requirements.

## Coverage

The shared shell, themes, Overview, Create, AI Models, and Project workflows use the V4 foundations.
The remaining pages still need individual UX review; this document does not imply that a complete
onboarding wizard, global toast system, or diagnostics center has shipped.
