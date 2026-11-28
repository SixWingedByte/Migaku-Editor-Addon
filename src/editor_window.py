# -*- coding: utf-8 -*-
"""The Migaku Editor window: Anki's "Edit" window, made to follow the reviewer.

It replaces the window Anki opens with "Edit" (E) during review and differs
from it in that it:

- stays open and switches to each new card as you review,
- hides the fields on the question side until the answer is shown or you
  click into the window, so it can stay open without spoiling the answer,
- updates the card in the reviewer as you type.
"""

from __future__ import annotations

import json
from os.path import join
from typing import Any

import aqt
import aqt.editcurrent
from anki.cards import Card
from anki.collection import OpChanges
from aqt import gui_hooks
from aqt.qt import QKeySequence, QShortcut
from . import reviewer_editing
from .utils import ADDON_PATH, icon

DIALOG_NAMES = ("EditCurrent", "NewEditCurrent")


class _FollowReviewer:
    """Behaviour shared by the windows for Anki's regular and its new editor."""

    editor: Any
    mw: aqt.main.AnkiQt

    def _migaku_setup(self) -> None:
        self.setWindowTitle("Migaku Editor")  # type: ignore[attr-defined]
        self.setWindowIcon(icon())  # type: ignore[attr-defined]
        card = self.mw.reviewer.card
        self._migaku_card_id = card.id if card else None
        self._migaku_hooks = (
            (gui_hooks.reviewer_did_show_question, self._migaku_on_question),
            (gui_hooks.reviewer_did_show_answer, self._migaku_on_answer),
            (gui_hooks.operation_did_execute, self._migaku_on_operation),
            (gui_hooks.editor_did_focus_field, self._migaku_on_focus_field),
        )
        for hook, callback in self._migaku_hooks:
            hook.append(callback)
        # works for both editors (the new one doesn't use webview_will_set_content)
        self.editor.web.eval(_window_script())
        reviewer_editing.State.editor_window_open = True
        reviewer_editing.close_edit_box()
        reviewer_editing.apply_settings_to_page()
        self._migaku_add_dictionary_shortcuts()
        if self.mw.reviewer.state == "question":
            self.hide_fields()

    def _migaku_cleanup(self) -> None:
        for hook, callback in getattr(self, "_migaku_hooks", ()):
            hook.remove(callback)
        self._migaku_hooks = ()
        reviewer_editing.State.editor_window_open = False
        reviewer_editing.apply_settings_to_page()
        dictionary = getattr(self.mw, "migakuDictionary", None)
        if dictionary and dictionary.isVisible():
            try:
                dictionary.dict.checkEditorClose(self.editor)
            except Exception as exc:
                print("Migaku Editor:", exc)

    # Hiding the fields on the question side

    def hide_fields(self) -> None:
        if self.mw.reviewer.state == "question":
            self.editor.web.eval("window.migakuEditorWindow && migakuEditorWindow.hide();")

    def show_fields(self) -> None:
        self.editor.web.eval("window.migakuEditorWindow && migakuEditorWindow.show();")

    # Following the reviewer

    def _migaku_on_question(self, card: Card) -> None:
        if card.id == self._migaku_card_id:
            # the same card was redrawn, e.g. because it was edited here
            return
        self._migaku_card_id = card.id

        def switch() -> None:
            self.editor.card = card
            self.editor.set_note(card.note())
            self.hide_fields()

        self.editor.call_after_note_saved(switch)

    def _migaku_on_answer(self, card: Card) -> None:
        self.show_fields()

    def _migaku_on_operation(self, changes: OpChanges, handler: object | None) -> None:
        # Anki only redraws the reviewer once the main window is focused again;
        # redraw it straight away so edits show up on the card while typing.
        if handler is not self.editor or not changes.note_text:
            return
        card = self.mw.reviewer.card
        note = self.editor.note
        if self.mw.state == "review" and card and note and card.nid == note.id:
            reviewer_editing.redraw_reviewer()

    # Migaku Dictionary integration

    def _migaku_on_focus_field(self, note: Any, field_index: int) -> None:
        dictionary = getattr(self.mw, "migakuDictionary", None)
        if note is self.editor.note and dictionary and dictionary.isVisible():
            try:
                dictionary.dict.setCurrentEditor(self.editor, "Edit")
            except Exception as exc:
                print("Migaku Editor:", exc)

    def _migaku_add_dictionary_shortcuts(self) -> None:
        if not hasattr(self.mw, "dictionaryInit"):
            return
        self._migaku_search = QShortcut(QKeySequence("Ctrl+S"), self)  # type: ignore[arg-type]
        self._migaku_search.activated.connect(self._migaku_search_selection)
        self._migaku_open_dictionary = QShortcut(QKeySequence("Ctrl+W"), self)  # type: ignore[arg-type]
        self._migaku_open_dictionary.activated.connect(self.mw.dictionaryInit)

    def _migaku_search_selection(self) -> None:
        text = self.editor.web.selectedText().strip()
        if not text:
            return
        dictionary = getattr(self.mw, "migakuDictionary", None)
        if not dictionary or not dictionary.isVisible():
            self.mw.dictionaryInit(text)
            dictionary = self.mw.migakuDictionary
        dictionary.ensureVisible()
        dictionary.initSearch(text)
        dictionary.dict.setCurrentEditor(self.editor, "Edit")


class MigakuEditCurrent(_FollowReviewer, aqt.editcurrent.EditCurrent):
    def __init__(self, mw: aqt.main.AnkiQt) -> None:
        super().__init__(mw)
        self._migaku_setup()

    def reopen(self, mw: aqt.main.AnkiQt) -> None:
        # the window already follows the reviewer
        pass

    def cleanup(self) -> None:
        self._migaku_cleanup()
        super().cleanup()


NewEditCurrent = getattr(aqt.editcurrent, "NewEditCurrent", None)
MigakuNewEditCurrent: type | None = None
if NewEditCurrent is not None:

    class MigakuNewEditCurrent(_FollowReviewer, NewEditCurrent):  # type: ignore[no-redef]
        def __init__(self, mw: aqt.main.AnkiQt) -> None:
            super().__init__(mw)
            self._migaku_setup()

        def reopen(self, mw: aqt.main.AnkiQt) -> None:
            pass

        def cleanup(self) -> None:
            self._migaku_cleanup()
            super().cleanup()


def open_window() -> _FollowReviewer | None:
    for name in DIALOG_NAMES:
        window = aqt.dialogs._dialogs.get(name, [None, None])[1]
        if window is not None:
            return window
    return None


def hide_fields_on_question() -> None:
    """Hide the fields again (on the question side) after a click on the card."""
    if window := open_window():
        window.hide_fields()


def show_fields() -> None:
    if window := open_window():
        window.show_fields()


def _on_state_did_change(new_state: str, old_state: str) -> None:
    if old_state == "review" and new_state != "review":
        if window := open_window():
            window.close()  # type: ignore[attr-defined]


def _window_script() -> str:
    with open(join(ADDON_PATH, "web", "editor_window.js"), encoding="utf-8") as f:
        script = f.read()
    with open(join(ADDON_PATH, "web", "editor_window.css"), encoding="utf-8") as f:
        css = f.read()
    return (
        "(() => { const style = document.createElement('style');"
        f" style.textContent = {json.dumps(css)}; document.head.appendChild(style); }})();\n"
        + script
    )


def setup() -> None:
    aqt.dialogs.register_dialog("EditCurrent", MigakuEditCurrent)
    if MigakuNewEditCurrent is not None:
        aqt.dialogs.register_dialog("NewEditCurrent", MigakuNewEditCurrent)
    # other Migaku add-ons look for this class name
    aqt.editcurrent.MigakuEditCurrent = MigakuEditCurrent  # type: ignore[attr-defined]
    gui_hooks.state_did_change.append(_on_state_did_change)
