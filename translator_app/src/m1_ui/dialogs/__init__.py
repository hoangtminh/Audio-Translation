"""
Dialogs package for AI Audio Translator (M1 UI)
"""

from src.m1_ui.dialogs.help_dialogs import (
    show_guide_dialog,
    show_about_dialog,
    show_architecture_dialog
)
from src.m1_ui.dialogs.azure_config_dialog import AzureConfigDialog, CloudMTConfigDialog

__all__ = [
    "show_guide_dialog",
    "show_about_dialog",
    "show_architecture_dialog",
    "AzureConfigDialog",
    "CloudMTConfigDialog"
]
