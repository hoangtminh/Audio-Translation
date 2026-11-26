"""
Dialogs package for AI Audio Translator (M1 UI)
"""

from src.m1_ui.dialogs.help_dialogs import show_guide_dialog, GuideDialog
from src.m1_ui.dialogs.cloud_config_dialog import CloudConfigDialog, CloudMTConfigDialog
from src.m1_ui.dialogs.app_settings_dialog import AppSettingsDialog, ExitConfirmDialog
from src.m1_ui.dialogs.language_manager_dialog import LanguageManagerDialog

__all__ = [
    "GuideDialog",
    "show_guide_dialog",
    "CloudConfigDialog",
    "CloudMTConfigDialog",
    "AppSettingsDialog",
    "ExitConfirmDialog",
    "LanguageManagerDialog",
]
