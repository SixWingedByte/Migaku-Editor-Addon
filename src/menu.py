# -*- coding: utf-8 -*-
"""The Migaku menu in the main window, shared with the other Migaku add-ons."""

from __future__ import annotations

from aqt import mw
from aqt.qt import QAction, QMenu

from . import reviewer_editing
from .utils import get_config, save_config_value


def _toggle_field_editing(checked: bool) -> None:
    save_config_value("editFields", checked)
    reviewer_editing.apply_settings_to_page()
    # the card needs to be rendered again to add or remove the editable fields
    reviewer_editing.redraw_reviewer()


def _toggle_show_empty(checked: bool) -> None:
    save_config_value("showEmptyFields", checked)
    reviewer_editing.apply_settings_to_page()


def setup() -> None:
    add_menu = not hasattr(mw, "MigakuMainMenu")
    if add_menu:
        mw.MigakuMainMenu = QMenu("Migaku", mw)
    if not hasattr(mw, "MigakuMenuSettings"):
        mw.MigakuMenuSettings = []
    config = get_config()

    show_empty = QAction("Show Empty Fields", mw)
    show_empty.setCheckable(True)
    show_empty.setChecked(bool(config["showEmptyFields"]))
    show_empty.toggled.connect(_toggle_show_empty)
    mw.migakuShowEmpty = show_empty
    mw.MigakuMenuSettings.insert(0, show_empty)

    edit_fields = QAction("In-place Editing", mw)
    edit_fields.setCheckable(True)
    edit_fields.setChecked(bool(config["editFields"]))
    edit_fields.toggled.connect(_toggle_field_editing)
    mw.migakuEditFields = edit_fields
    mw.MigakuMenuSettings.insert(0, edit_fields)

    menu = mw.MigakuMainMenu
    menu.clear()
    for action in mw.MigakuMenuSettings:
        menu.addAction(action)
    if getattr(mw, "MigakuMenuActions", None):
        menu.addSeparator()
        for action in mw.MigakuMenuActions:
            menu.addAction(action)
    if add_menu:
        mw.form.menubar.insertMenu(mw.form.menuHelp.menuAction(), menu)
