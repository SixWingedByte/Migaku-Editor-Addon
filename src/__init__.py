# -*- coding: utf-8 -*-
# Migaku Editor: edit cards while reviewing.

import aqt
from aqt import mw

from . import editor_window, menu, reviewer_editing, welcome


def _reload_editor_and_browser(note) -> None:
    """Used by the other Migaku add-ons after they changed a note."""
    window = editor_window.open_window()
    if window is not None and window.editor.note is not None and window.editor.note.id == note.id:
        window.editor.set_note(note)
    browser = aqt.dialogs.getInstance("Browser")
    if browser:
        browser.table.redraw_cells()


reviewer_editing.setup()
editor_window.setup()
menu.setup()
welcome.setup()

# Used by the other Migaku add-ons
mw.migakuEditorLoaded = True
mw.migakuEditorLoadedAfterDictionary = True
mw.blurMigakuEditor = editor_window.hide_fields_on_question
mw.unblurMigakuEditor = editor_window.show_fields
mw.migakuReloadEditorAndBrowser = _reload_editor_and_browser
