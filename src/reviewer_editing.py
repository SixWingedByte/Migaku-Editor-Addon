# -*- coding: utf-8 -*-
"""In-place editing of fields on the card shown in the reviewer.

Double-clicking a field on the card opens an edit box over it. Changes are
saved while typing and the card is redrawn when the box is closed.

Card templates and fields can run JavaScript in the reviewer, so the commands
the reviewer page sends here are not trusted on their own:

- An edit session only starts after a real double-click on the reviewer (seen
  by a Qt event filter, which page scripts can't fake), and only for a field of
  the note being reviewed.
- Saves only go to the field of the open session.
- Pastes need a real paste key press, and the page sends what was pasted from
  the paste event; Python never hands clipboard contents to the page.
"""

from __future__ import annotations

import copy
import functools
import json
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

import anki.template
from anki.collection import Config
from anki.consts import MODEL_CLOZE
from anki.notes import Note, NoteId
from anki.template import PartiallyRenderedCard, TemplateRenderContext
from anki.utils import to_json_bytes
from aqt import gui_hooks, mw
from aqt.operations import on_op_finished
from aqt.qt import QEvent, QKeyEvent, QObject, Qt
from aqt.reviewer import Reviewer
from aqt.utils import tooltip
from aqt.webview import WebContent

from . import paste
from .editable_template import TAGS_FIELD, make_fields_editable
from .utils import get_config, web_path

COMMAND_PREFIX = "migakuEditor:"
GESTURE_WINDOW = 2.0  # seconds a real click or key press stays valid for

# Languages of the Migaku language add-ons that can generate field content
GENERATOR_LANGUAGES = {
    "Chinese", "English", "French", "German", "Italian", "Portuguese", "Russian", "Spanish",
}  # fmt: skip


# Real user input
##########################################################################


class _GestureTracker(QObject):
    """Records real double-clicks and key presses on the reviewer webview."""

    def __init__(self) -> None:
        super().__init__()
        self.last_double_click = 0.0
        self.last_paste_key = 0.0
        self.last_key = 0.0
        self.shift_on_paste = False
        self._watched: Any = None

    def ensure_installed(self) -> None:
        proxy = mw.web.focusProxy()
        if proxy is not None and proxy is not self._watched:
            proxy.installEventFilter(self)
            self._watched = proxy

    def eventFilter(self, obj: QObject | None, evt: QEvent | None) -> bool:
        if evt is None:
            return False
        if evt.type() == QEvent.Type.MouseButtonDblClick:
            self.last_double_click = time.monotonic()
        elif evt.type() == QEvent.Type.KeyPress and isinstance(evt, QKeyEvent):
            now = time.monotonic()
            self.last_key = now
            mods = evt.modifiers()
            ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
            shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
            if (evt.key() == Qt.Key.Key_V and ctrl) or (
                evt.key() == Qt.Key.Key_Insert and shift
            ):
                self.last_paste_key = now
                self.shift_on_paste = shift and evt.key() == Qt.Key.Key_V
        return False

    @staticmethod
    def recent(timestamp: float) -> bool:
        return time.monotonic() - timestamp <= GESTURE_WINDOW


gestures = _GestureTracker()


# Edit sessions
##########################################################################


@dataclass
class Session:
    nid: NoteId
    field: str
    token: str = field(default_factory=lambda: secrets.token_hex(16))


class State:
    session: Session | None = None
    # field index to reopen after content was generated and the card redrawn
    reopen_index: int | None = None
    # set while the reviewer renders a card, so only the reviewer gets the wrappers
    rendering_for_reviewer = False
    suppress_audio = False
    # set by the Migaku editor window while it's open
    editor_window_open = False


def edits_allowed() -> bool:
    return bool(get_config()["editFields"]) and not State.editor_window_open


def _web_eval(js: str) -> None:
    if mw.state == "review":
        mw.reviewer.web.eval(js)


def apply_settings_to_page() -> None:
    """Send the current settings to the reviewer page."""
    settings = {
        "allowEdits": edits_allowed(),
        "showEmpty": bool(get_config()["showEmptyFields"]),
    }
    _web_eval(f"window.migakuInlineEditor && migakuInlineEditor.configure({json.dumps(settings)});")


def close_edit_box() -> None:
    """Close an open edit box (its content is saved first)."""
    _web_eval("window.migakuInlineEditor && migakuInlineEditor.close(true);")


# Rendering
##########################################################################


_original_partially_render = TemplateRenderContext._partially_render


def _partially_render(self: TemplateRenderContext) -> PartiallyRenderedCard:
    if not State.rendering_for_reviewer or self._template or self._browser:
        return _original_partially_render(self)
    try:
        card = self.card()
        notetype = self.note_type()
        template = copy.deepcopy(card.template())
        if notetype["type"] == MODEL_CLOZE:
            # cloze note types have a single template; the ord picks the cloze card
            template["ord"] = card.ord
        names = [f["name"] for f in notetype["flds"]]
        template["qfmt"] = make_fields_editable(template["qfmt"], names)
        template["afmt"] = make_fields_editable(template["afmt"], names)
        out = self.col()._backend.render_uncommitted_card_legacy(
            note=self.note()._to_backend_note(),
            card_ord=card.ord,
            template=to_json_bytes(template),
            fill_empty=self._fill_empty,
            partial_render=True,
        )
        out.css = notetype["css"]
        return PartiallyRenderedCard.from_proto(out)
    except Exception as exc:
        print("Migaku Editor: falling back to the normal card rendering:", exc)
        return _original_partially_render(self)


def _render_editable(method: Any) -> Any:
    @functools.wraps(method)
    def wrapper(self: Reviewer, *args: Any, **kwargs: Any) -> Any:
        card = self.card
        enabled = bool(get_config()["editFields"])
        if card is not None and getattr(card, "_migaku_editable", None) != enabled:
            # rendered earlier without (or with) the wrappers: render again
            card._render_output = None
            card._migaku_editable = enabled
        State.rendering_for_reviewer = enabled
        try:
            return method(self, *args, **kwargs)
        finally:
            State.rendering_for_reviewer = False

    return wrapper


def _without_audio(method: Any) -> Any:
    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        State.suppress_audio = True
        try:
            return method(*args, **kwargs)
        finally:
            State.suppress_audio = False

    return wrapper


def _on_av_player_will_play_tags(tags: list, side: str, context: Any) -> None:
    if State.suppress_audio and context is mw.reviewer:
        tags.clear()


def redraw_reviewer() -> None:
    """Redraw the current card with its latest content, without replaying audio."""
    reviewer = mw.reviewer
    if mw.state != "review" or reviewer.card is None:
        return
    reviewer._refresh_needed = None
    reviewer._redraw_current_card()
    mw.fade_in_webview()


def _on_card_will_show(text: str, card: Any, kind: str) -> str:
    if kind in ("reviewQuestion", "reviewAnswer"):
        # watch for real double-clicks before the first one happens; the webview's
        # input widget only exists once the reviewer page was loaded
        gestures.ensure_installed()
        text += "<script>window.migakuInlineEditor && migakuInlineEditor.onCardUpdate();</script>"
    return text


def _on_webview_will_set_content(web_content: WebContent, context: object | None) -> None:
    if not isinstance(context, Reviewer):
        return
    web_content.css.append(web_path("inline_editor.css"))
    web_content.js.append(web_path("inline_editor.js"))
    settings = {
        "allowEdits": edits_allowed(),
        "showEmpty": bool(get_config()["showEmptyFields"]),
    }
    web_content.head += f"<script>window.migakuInlineEditorSettings = {json.dumps(settings)};</script>"


# Saving
##########################################################################


def _note_for(session: Session) -> Note | None:
    try:
        note = mw.col.get_note(session.nid)
    except Exception:
        return None
    if session.field != TAGS_FIELD and session.field not in note:
        return None
    return note


def _save(note: Note) -> None:
    changes = mw.col.update_note(note)
    # tell the browser and editor windows; the reviewer redraws itself when editing ends
    on_op_finished(mw, changes, mw.reviewer)


def _save_session_content(session: Session, content: str) -> Note | None:
    note = _note_for(session)
    if note is None:
        return None
    if session.field == TAGS_FIELD:
        if content.strip() == note.string_tags().strip():
            return note
        note.set_tags_from_str(content)
    else:
        if note[session.field] == content:
            return note
        note[session.field] = content
    _save(note)
    return note


def _session_for(data: dict[str, Any]) -> Session | None:
    session = State.session
    if session is None or data.get("token") != session.token:
        return None
    return session


def _end_session() -> None:
    State.session = None


# Commands from the reviewer page
##########################################################################


def _open(reviewer: Reviewer, data: dict[str, Any]) -> None:
    field_name = data.get("field")
    reopen = data.get("reopen") is True and State.reopen_index is not None
    State.reopen_index = None
    if not isinstance(field_name, str) or not edits_allowed() or reviewer.card is None:
        return
    if not reopen and not gestures.recent(gestures.last_double_click):
        return
    note = reviewer.card.note()
    if field_name == TAGS_FIELD:
        value = note.string_tags().strip()
    elif field_name in note:
        value = note[field_name]
    else:
        return
    session = Session(nid=note.id, field=field_name)
    State.session = session
    reviewer.web.eval(
        "migakuInlineEditor.setFieldValue(%s, %s, %s);"
        % (json.dumps(session.token), json.dumps(field_name), json.dumps(value))
    )


def _paste(reviewer: Reviewer, data: dict[str, Any]) -> None:
    session = _session_for(data)
    if session is None or session.field == TAGS_FIELD:
        return
    if not gestures.recent(gestures.last_paste_key):
        return
    gestures.last_paste_key = 0.0  # one key press, one paste
    strips = mw.col.get_config_bool(Config.Bool.PASTE_STRIPS_FORMATTING)
    plain = gestures.shift_on_paste != strips
    token = session.token

    def insert(html: str) -> None:
        if html and State.session is session and mw.state == "review":
            reviewer.web.eval(
                "migakuInlineEditor.insertHtml(%s, %s);" % (json.dumps(token), json.dumps(html))
            )

    paste.process_in_background(data, plain, insert)


def _generate(reviewer: Reviewer, data: dict[str, Any]) -> None:
    """Fill the field with content generated by one of the Migaku language add-ons."""
    session = _session_for(data)
    if session is None or session.field == TAGS_FIELD:
        return
    if not gestures.recent(gestures.last_key):
        return
    content = data.get("html")
    note = _note_for(session)
    if not isinstance(content, str) or note is None:
        return
    kind = data.get("kind")
    try:
        if kind == "language":
            language = data.get("language")
            handler = getattr(mw, f"Migaku{language}", None) if language in GENERATOR_LANGUAGES else None
            if not handler:
                return
            generated = handler.fetchParsed(content, session.field, note)
        elif kind in ("individual", "parsed"):
            exporter = getattr(mw, "Exporter", None)
            if not exporter:
                return
            if kind == "individual":
                generated = exporter.fetchIndividualExport(content, note)
            else:
                generated = exporter.fetchParsedField(content, note)
        else:
            return
    except Exception as exc:
        tooltip(f"Migaku Editor: couldn't generate the field: {exc}")
        return
    if not isinstance(generated, str):
        return
    note[session.field] = generated
    _save(note)
    index = data.get("index")
    State.reopen_index = index if isinstance(index, int) else None
    _end_session()
    if State.reopen_index is not None:
        # runs before the redraw below; the page reopens the box once the card is shown
        reviewer.web.eval(f"migakuInlineEditor.reopenAfterUpdate({State.reopen_index});")
    redraw_reviewer()


def handle_command(reviewer: Reviewer, data: dict[str, Any]) -> None:
    cmd = data.get("cmd")
    if cmd == "bodyClick":
        from .editor_window import hide_fields_on_question

        hide_fields_on_question()
    elif cmd == "open":
        _open(reviewer, data)
    elif cmd == "save":
        session = _session_for(data)
        if session and isinstance(data.get("html"), str) and session.field != TAGS_FIELD:
            _save_session_content(session, data["html"])
    elif cmd == "finish":
        session = _session_for(data)
        if session is None:
            return
        if isinstance(data.get("html"), str):
            _save_session_content(session, data["html"])
        _end_session()
        if data.get("redraw", True):
            redraw_reviewer()
    elif cmd == "paste":
        _paste(reviewer, data)
    elif cmd == "generate":
        _generate(reviewer, data)


def _on_js_message(handled: tuple[bool, Any], message: str, context: Any) -> tuple[bool, Any]:
    if not message.startswith(COMMAND_PREFIX) or not isinstance(context, Reviewer):
        return handled
    gestures.ensure_installed()
    try:
        data = json.loads(message[len(COMMAND_PREFIX) :])
    except ValueError:
        return (True, None)
    if isinstance(data, dict):
        handle_command(context, data)
    return (True, None)


def _on_state_did_change(new_state: str, old_state: str) -> None:
    if old_state == "review" and new_state != "review":
        _end_session()
        State.reopen_index = None


# Setup
##########################################################################


def setup() -> None:
    mw.addonManager.setWebExports(__name__, r"web/.*\.(js|css)")
    anki.template.TemplateRenderContext._partially_render = _partially_render
    Reviewer._showQuestion = _render_editable(Reviewer._showQuestion)
    Reviewer._showAnswer = _render_editable(Reviewer._showAnswer)
    Reviewer._redraw_current_card = _without_audio(Reviewer._redraw_current_card)
    gui_hooks.webview_will_set_content.append(_on_webview_will_set_content)
    gui_hooks.webview_did_receive_js_message.append(_on_js_message)
    gui_hooks.card_will_show.append(_on_card_will_show)
    gui_hooks.av_player_will_play_tags.append(_on_av_player_will_play_tags)
    gui_hooks.state_did_change.append(_on_state_did_change)
