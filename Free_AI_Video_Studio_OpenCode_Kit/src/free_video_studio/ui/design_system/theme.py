"""Theme stylesheet and system color-scheme resolution."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from .tokens import ThemeTokens, tokens_for


def _system_theme() -> str:
    hints = QGuiApplication.styleHints()
    if hints.colorScheme() == Qt.ColorScheme.Light:
        return "light"
    return "dark"


def stylesheet_for_theme(theme: str = "dark") -> str:
    resolved = _system_theme() if theme == "system" else theme
    t: ThemeTokens = tokens_for(resolved)
    return f"""
* {{ font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif; }}
QMainWindow, QWidget {{ background: {t.background}; color: {t.text}; font-size: 13px; }}
QToolTip {{ background: {t.elevated}; color: {t.text}; border: 1px solid {t.border}; padding: 6px; }}
#sidebar {{ background: {t.sidebar}; border: none; border-right: 1px solid {t.border}; padding: 8px; outline: 0; }}
#sidebar::item {{ min-height: 34px; padding: 6px 10px; border-radius: 7px; margin: 1px 3px; color: {t.secondary_text}; }}
#sidebar::item:hover {{ background: {t.elevated}; color: {t.text}; }}
#sidebar::item:selected {{ background: {t.selection}; color: {t.text}; font-weight: 650; }}
#navSection {{ color: {t.muted_text}; font-size: 10px; font-weight: 700; padding: 10px 12px 3px 12px; }}
#topbar {{ background: {t.surface}; border-bottom: 1px solid {t.border}; }}
#topbarTitle {{ color: {t.text}; font-size: 15px; font-weight: 700; }}
#topbarContext {{ color: {t.muted_text}; font-size: 12px; }}
#pageTitle {{ font-size: 26px; font-weight: 720; color: {t.text}; margin: 2px 0 4px 0; }}
#sectionTitle {{ font-size: 16px; font-weight: 650; margin-top: 6px; color: {t.text}; }}
QLabel#muted {{ color: {t.muted_text}; }}
QLabel#hint {{ color: {t.information}; background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px; padding: 12px; }}
QFrame#guideCard {{ background: {t.surface}; border: 1px solid {t.border}; border-left: 3px solid {t.information}; border-radius: 10px; }}
QLabel#guideTitle {{ color: {t.information}; font-size: 14px; font-weight: 700; }}
QLabel#guideText {{ color: {t.secondary_text}; }}
QFrame#heroCard {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 12px; }}
QPushButton, QToolButton {{
  background: {t.accent}; color: #FFFFFF; border: 1px solid {t.accent};
  padding: 9px 15px; min-height: 20px; border-radius: 8px; font-weight: 650;
}}
QPushButton:hover, QToolButton:hover {{ background: {t.accent_hover}; border-color: {t.accent_hover}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {t.accent}; }}
QPushButton:disabled, QToolButton:disabled {{ background: {t.elevated}; color: {t.muted_text}; border-color: {t.border}; }}
QPushButton#secondary, QToolButton#secondary {{ background: {t.surface}; color: {t.secondary_text}; border-color: {t.border}; }}
QPushButton#secondary:hover, QToolButton#secondary:hover {{ background: {t.elevated}; color: {t.text}; }}
QPushButton#danger {{ background: {t.error}; border-color: {t.error}; }}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
  background: {t.surface}; color: {t.text}; border: 1px solid {t.border};
  border-radius: 8px; padding: 8px 10px; selection-background-color: {t.accent};
  min-height: 20px;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
  border: 2px solid {t.accent};
}}
QComboBox::drop-down {{ border: none; width: 26px; }}
QGroupBox {{
  border: 1px solid {t.border}; border-radius: 10px; margin-top: 14px;
  padding: 16px 12px 12px 12px; background: {t.surface};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {t.secondary_text}; font-weight: 650; }}
QFrame#statusCard, QFrame#metricCard {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px; }}
QLabel#statusBadge[state="ok"] {{ color: {t.success}; font-size: 14px; font-weight: 700; }}
QLabel#statusBadge[state="bad"] {{ color: {t.error}; font-size: 14px; font-weight: 700; }}
QLabel#statusBadge[state="warn"] {{ color: {t.warning}; font-size: 14px; font-weight: 700; }}
QLabel#statusBadge[state="neutral"] {{ color: {t.muted_text}; font-size: 14px; font-weight: 700; }}
QLabel#assetThumb, QLabel#mediaPreview {{ background: {t.elevated}; border: 1px solid {t.border}; border-radius: 8px; }}
QLabel#metricValue {{ font-size: 25px; font-weight: 720; color: {t.text}; }}
QLabel#stepHint {{ color: {t.muted_text}; padding: 3px 0; }}
QLabel#comfyStatus[connected="true"] {{ color: {t.success}; font-weight: 700; padding: 0 10px; }}
QLabel#comfyStatus[connected="false"] {{ color: {t.warning}; font-weight: 700; padding: 0 10px; }}
QTableWidget {{
  background: {t.surface}; alternate-background-color: {t.elevated}; gridline-color: {t.border};
  color: {t.text}; border: 1px solid {t.border}; border-radius: 8px; selection-background-color: {t.selection};
}}
QTableWidget::item {{ padding: 5px; }}
QHeaderView::section {{ background: {t.elevated}; color: {t.secondary_text}; padding: 8px; border: none; border-right: 1px solid {t.border}; font-weight: 650; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: transparent; width: 10px; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {t.border}; min-height: 24px; min-width: 24px; border-radius: 5px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {t.muted_text}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; height: 0; }}
QProgressBar {{ background: {t.elevated}; color: {t.text}; border: 1px solid {t.border}; border-radius: 6px; text-align: center; min-height: 18px; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 5px; }}
QStatusBar {{ background: {t.sidebar}; color: {t.secondary_text}; border-top: 1px solid {t.border}; }}
QStatusBar::item {{ border: none; }}

#guideSection {{
  color: {t.accent}; font-size: 13px; font-weight: 700; letter-spacing: 0.5px;
  margin-top: 4px; margin-bottom: 8px; padding-left: 2px;
}}
#guideStepCard {{
  background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px;
  margin: 2px 0;
}}
#guideStepNumber {{
  background: {t.accent}; color: #FFFFFF; border-radius: 16px;
  font-size: 14px; font-weight: 700;
}}
#guideStepTitle {{
  color: {t.text}; font-size: 13px; font-weight: 700;
}}
#guideStepBody {{
  color: {t.secondary_text}; font-size: 12px;
}}
#guideCallout {{
  background: {t.elevated}; border: 1px solid {t.border}; border-radius: 10px;
  margin: 4px 0;
}}
#guideCallout[calloutKind="info"] {{ border-left: 4px solid {t.information}; }}
#guideCallout[calloutKind="warn"] {{ border-left: 4px solid {t.warning}; }}
#guideCallout[calloutKind="tip"] {{ border-left: 4px solid {t.success}; }}
#guideCalloutIcon {{
  color: {t.text}; font-size: 13px; font-weight: 700; border: none; background: transparent;
}}
#guideCalloutTitle {{
  color: {t.text}; font-size: 12px; font-weight: 700;
}}
#guideCalloutBody {{
  color: {t.secondary_text}; font-size: 12px;
}}
#guideQuickCard {{
  background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px;
  margin: 4px 0;
}}
#guideQuickBtn {{
  background: {t.elevated}; color: {t.text}; border: 1px solid {t.border};
  padding: 7px 14px; border-radius: 8px; font-weight: 650; min-height: 20px;
}}
#guideQuickBtn:hover {{
  background: {t.accent}; color: #FFFFFF; border-color: {t.accent};
}}
#guideSearch {{
  background: {t.elevated}; border: 1px solid {t.border}; border-radius: 8px;
  padding: 8px 12px; min-height: 20px;
}}
"""


def apply_theme(app: QApplication, theme: str) -> None:
    app.setStyleSheet(stylesheet_for_theme(theme))
