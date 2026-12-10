"""Theme stylesheet and system color-scheme resolution (VS Code-inspired)."""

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


def _stylesheet(t: ThemeTokens) -> str:
    return f"""
/* ============ Base ============ */
* {{
  font-family: "Inter", "Segoe UI", "Noto Sans", "Ubuntu", "Roboto", sans-serif;
  font-size: 13px;
}}
QMainWindow, QWidget {{
  background: {t.background};
  color: {t.text};
}}
QToolTip {{
  background: {t.input};
  color: {t.text};
  border: 1px solid {t.border};
  padding: 6px;
  border-radius: 4px;
}}

/* ============ Activity Bar (VS Code left icon bar) ============ */
#activityBar {{
  background: {t.activity_bar};
  border-right: 1px solid {t.border};
  padding: 8px 4px;
  spacing: 6px;
}}
#activityBarItem {{
  background: transparent;
  border: none;
  border-radius: 6px;
  padding: 10px;
  min-width: 40px;
  min-height: 40px;
  color: {t.secondary_text};
}}
#activityBarItem:hover {{
  background: {t.input};
  color: {t.text};
}}
#activityBarItem:checked, #activityBarItem:selected {{
  background: {t.accent};
  color: #FFFFFF;
}}
#activityBarItem:disabled {{
  color: {t.disabled_text};
}}
#activityBarLabel {{
  color: {t.secondary_text};
  font-size: 11px;
  font-weight: 600;
  margin-top: 4px;
  margin-bottom: 8px;
  padding: 0 8px;
}}

/* ============ Sidebar / Explorer ============ */
#sidebar {{
  background: {t.sidebar};
  border-right: 1px solid {t.border};
  padding: 8px;
  outline: 0;
}}
#sidebar::item {{
  min-height: 30px;
  padding: 6px 10px;
  border-radius: 4px;
  margin: 1px 2px;
  color: {t.secondary_text};
}}
#sidebar::item:hover {{
  background: {t.input};
  color: {t.text};
}}
#sidebar::item:selected {{
  background: {t.accent_active};
  color: {t.text};
  font-weight: 600;
}}
#sidebar::item:disabled {{
  color: {t.disabled_text};
}}
#navSection {{
  color: {t.disabled_text};
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.4px;
  padding: 10px 12px 4px 12px;
  margin-top: 6px;
}}
QTreeView {{
  background: {t.sidebar};
  color: {t.text};
  border: none;
  border-radius: 4px;
  outline: 0;
  padding: 4px;
}}
QTreeView::item {{
  padding: 6px 8px;
  border-radius: 4px;
  min-height: 24px;
}}
QTreeView::item:hover {{
  background: {t.input};
}}
QTreeView::item:selected {{
  background: {t.accent_active};
  color: {t.text};
}}
QTreeView::branch {{
  background: transparent;
}}

/* ============ Topbar / Menu ============ */
#topbar {{
  background: {t.sidebar};
  border-bottom: 1px solid {t.border};
  padding: 6px 12px;
}}
#topbarTitle {{
  color: {t.text};
  font-size: 15px;
  font-weight: 700;
}}
#topbarContext {{
  color: {t.secondary_text};
  font-size: 12px;
}}

/* ============ Central editor / tab workspace ============ */
#editorArea {{
  background: {t.editor};
}}
QTabWidget::pane {{
  background: {t.editor};
  border: none;
}}
QTabBar::tab {{
  background: {t.sidebar};
  color: {t.secondary_text};
  padding: 8px 16px;
  margin: 2px 2px 0 2px;
  border-top-left-radius: 4px;
  border-top-right-radius: 4px;
  border: 1px solid transparent;
  min-width: 80px;
}}
QTabBar::tab:selected {{
  background: {t.editor};
  color: {t.text};
  border-top: 1px solid {t.accent};
  border-left: 1px solid {t.border};
  border-right: 1px solid {t.border};
  border-bottom: 1px solid {t.editor};
  font-weight: 600;
}}
QTabBar::tab:hover:!selected {{
  background: {t.input};
  color: {t.text};
}}
QTabBar::tab:closable::selected::close {{
  image: url(:/close);
  width: 12px;
  height: 12px;
}}

/* ============ Inputs ============ */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
  background: {t.input};
  color: {t.text};
  border: 1px solid {t.border};
  border-radius: 4px;
  padding: 6px 10px;
  min-height: 20px;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
  border: 1px solid {t.accent};
}}
QComboBox::drop-down {{
  border: none;
  width: 24px;
}}
QComboBox::down-arrow {{
  color: {t.secondary_text};
  width: 12px;
  height: 12px;
}}
QCheckBox {{
  color: {t.text};
  spacing: 8px;
}}
QCheckBox::indicator {{
  width: 16px;
  height: 16px;
  border: 1px solid {t.border};
  border-radius: 3px;
  background: {t.input};
}}
QCheckBox::indicator:checked {{
  background: {t.accent};
  border-color: {t.accent};
}}

/* ============ Buttons ============ */
QPushButton {{
  background: {t.input};
  color: {t.text};
  border: 1px solid {t.border};
  border-radius: 4px;
  padding: 7px 14px;
  min-height: 20px;
  font-weight: 600;
}}
QPushButton:hover {{
  background: {t.accent_hover};
  border-color: {t.accent_hover};
  color: #FFFFFF;
}}
QPushButton:checked, QPushButton:selected {{
  background: {t.accent};
  border-color: {t.accent};
  color: #FFFFFF;
}}
QPushButton:pressed {{
  background: {t.accent_active};
}}
QPushButton:disabled {{
  background: {t.sidebar};
  color: {t.disabled_text};
  border-color: {t.border};
}}
QPushButton#primary {{
  background: {t.accent};
  border-color: {t.accent};
  color: #FFFFFF;
}}
QPushButton#primary:hover {{
  background: {t.accent_hover};
  border-color: {t.accent_hover};
}}
QPushButton#secondary {{
  background: {t.input};
  color: {t.secondary_text};
  border-color: {t.border};
}}
QPushButton#secondary:hover {{
  background: {t.input};
  color: {t.text};
  border-color: {t.accent};
}}
QPushButton#danger {{
  background: {t.error};
  border-color: {t.error};
  color: #FFFFFF;
}}
QPushButton#danger:hover {{
  background: #C42B1C;
  border-color: #C42B1C;
}}

/* ============ Labels ============ */
QLabel#muted {{ color: {t.secondary_text}; }}
QLabel#pageTitle {{ font-size: 20px; font-weight: 700; color: {t.text}; }}
QLabel#sectionTitle {{ font-size: 14px; font-weight: 700; color: {t.text}; margin-top: 8px; }}
QLabel#hint {{
  color: {t.information};
  background: {t.input};
  border: 1px solid {t.border};
  border-radius: 6px;
  padding: 10px;
}}
QLabel#stepHint {{ color: {t.secondary_text}; padding: 3px 0; }}

/* ============ Group boxes ============ */
QGroupBox {{
  border: 1px solid {t.border};
  border-radius: 6px;
  margin-top: 16px;
  padding: 16px 12px 12px 12px;
  background: {t.editor};
}}
QGroupBox::title {{
  subcontrol-origin: margin;
  left: 12px;
  padding: 0 6px;
  color: {t.secondary_text};
  font-weight: 600;
  font-size: 13px;
}}

/* ============ Tables ============ */
QTableView, QTableWidget {{
  background: {t.editor};
  alternate-background-color: {t.sidebar};
  gridline-color: {t.border};
  color: {t.text};
  border: 1px solid {t.border};
  border-radius: 6px;
  selection-background-color: {t.accent_active};
}}
QTableView::item, QTableWidget::item {{
  padding: 6px;
  border: none;
}}
QTableView::item:selected, QTableWidget::item:selected {{
  background: {t.accent_active};
  color: {t.text};
}}
QHeaderView::section {{
  background: {t.sidebar};
  color: {t.secondary_text};
  padding: 8px;
  border: none;
  border-right: 1px solid {t.border};
  border-bottom: 1px solid {t.border};
  font-weight: 600;
  font-size: 12px;
}}

/* ============ Status indicators ============ */
#voiceboxStatusIcon {{
  color: {t.status_idle};
  font-size: 14px;
  font-weight: 700;
  border: none;
  background: transparent;
}}
#voiceboxStatusOk {{ color: {t.status_ok}; }}
#voiceboxStatusBad {{ color: {t.status_error}; }}
#voiceboxStatusBusy {{ color: {t.status_busy}; }}

QLabel#statusBadge[state="ok"] {{ color: {t.status_ok}; font-size: 13px; font-weight: 700; }}
QLabel#statusBadge[state="bad"] {{ color: {t.status_error}; font-size: 13px; font-weight: 700; }}
QLabel#statusBadge[state="busy"] {{ color: {t.status_busy}; font-size: 13px; font-weight: 700; }}
QLabel#statusBadge[state="idle"] {{ color: {t.status_idle}; font-size: 13px; font-weight: 700; }}

/* ============ Guidance / cards ============ */
QFrame#guideCard {{
  background: {t.editor};
  border: 1px solid {t.border};
  border-left: 3px solid {t.information};
  border-radius: 6px;
}}
QLabel#guideTitle {{ color: {t.information}; font-size: 13px; font-weight: 700; }}
QLabel#guideText {{ color: {t.secondary_text}; }}
QFrame#heroCard {{
  background: {t.editor};
  border: 1px solid {t.border};
  border-radius: 8px;
}}
QFrame#metricCard {{
  background: {t.editor};
  border: 1px solid {t.border};
  border-radius: 6px;
}}
QLabel#metricValue {{ font-size: 24px; font-weight: 700; color: {t.text}; }}
QLabel#metricLabel {{ color: {t.secondary_text}; font-size: 12px; }}

/* ============ Progress bars ============ */
QProgressBar {{
  background: {t.input};
  color: {t.text};
  border: 1px solid {t.border};
  border-radius: 4px;
  text-align: center;
  min-height: 16px;
}}
QProgressBar::chunk {{
  background: {t.accent};
  border-radius: 3px;
}}

/* ============ Scroll bars ============ */
QScrollBar:vertical, QScrollBar:horizontal {{
  background: transparent;
  width: 10px;
  height: 10px;
  margin: 2px;
}}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
  background: {t.border};
  min-height: 24px;
  min-width: 24px;
  border-radius: 5px;
}}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
  background: {t.secondary_text};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
  width: 0; height: 0;
}}

/* ============ Status bar ============ */
QStatusBar {{
  background: {t.sidebar};
  color: {t.secondary_text};
  border-top: 1px solid {t.border};
}}
QStatusBar::item {{ border: none; }}

/* ============ Toast notifications ============ */
#toastContainer {{
  background: transparent;
}}
#toastWidget {{
  background: {t.input};
  border: 1px solid {t.border};
  border-radius: 6px;
}}
#toastWidget QLabel {{
  color: {t.text};
  font-size: 13px;
  background: transparent;
  border: none;
}}

/* ============ Bottom panel ============ */
#bottomPanel {{
  background: {t.sidebar};
  border-top: 1px solid {t.border};
}}
#bottomTabBar::tab {{
  background: {t.activity_bar};
  color: {t.secondary_text};
  padding: 6px 12px;
  border-top: 1px solid {t.border};
  min-width: 70px;
}}
#bottomTabBar::tab:selected {{
  background: {t.editor};
  color: {t.text};
  border-top: 1px solid {t.accent};
  font-weight: 600;
}}

/* ============ Search box ============ */
#commandPalette QLineEdit {{
  background: {t.input};
  border: 1px solid {t.border};
  border-radius: 4px;
  padding: 8px 12px;
  min-height: 24px;
}}
#commandPalette QListWidget {{
  background: {t.editor};
  border: 1px solid {t.border};
  color: {t.text};
}}
#commandPalette QListWidget::item {{
  padding: 8px 12px;
  border: none;
}}
#commandPalette QListWidget::item:selected {{
  background: {t.accent_active};
  color: {t.text};
}}
#commandPalette QListWidget::item:hover {{
  background: {t.input};
}}
"""


def stylesheet_for_theme(theme: str = "dark") -> str:
    resolved = _system_theme() if theme == "system" else theme
    t: ThemeTokens = tokens_for(resolved)
    return _stylesheet(t)


def apply_theme(app: QApplication, theme: str) -> None:
    app.setStyleSheet(stylesheet_for_theme(theme))
