# -*- coding: utf-8 -*-

from __future__ import annotations

from os.path import dirname, join
from typing import Any

from aqt import mw
from aqt.qt import QIcon

ADDON_PATH = dirname(__file__)
ADDON_PACKAGE = mw.addonManager.addonFromModule(__name__)


def icon() -> QIcon:
    return QIcon(join(ADDON_PATH, "icons", "migaku.png"))


def get_config() -> dict[str, Any]:
    defaults = {"editFields": True, "showEmptyFields": True, "displayAgain": True}
    return {**defaults, **(mw.addonManager.getConfig(__name__) or {})}


def save_config_value(name: str, value: Any) -> None:
    config = get_config()
    config[name] = value
    mw.addonManager.writeConfig(__name__, config)


def web_path(filename: str) -> str:
    """URL of a file in the add-on's web/ folder, as served by Anki's media server."""
    return f"/_addons/{ADDON_PACKAGE}/web/{filename}"

