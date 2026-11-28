# -*- coding: utf-8 -*-
"""Marks the field references in a card template so they can be edited in place.

Every ``{{Field}}`` reference that is rendered as page content is wrapped in an
element with the class ``editableField`` that names the field, so the reviewer
script can open an editor for it on double-click. This module doesn't depend on
Anki, so it can be tested on its own.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable

EDITABLE_CLASS = "editableField"
TAGS_FIELD = "Tags"

# Filters whose output isn't the field's text, so editing it in place makes no sense
_SKIPPED_FILTERS = ("type", "tts")

_FIELD_REF = r"\{\{(?P<ref>[^{}#^/!=][^{}]*?)\}\}"

_TOKEN = re.compile(
    "|".join(
        (
            # content of these elements isn't page markup
            r"(?P<raw><(?P<rawtag>script|style|textarea|title)\b[^>]*>.*?</(?P=rawtag)\s*>)",
            # Migaku language add-on wrappers: the whole wrapper becomes editable
            r"(?P<migaku><div[^>]*?display-type=\"[^\"]+?\"[^>]*?class=\"wrapped-[a-z]+\"[^>]*>"
            r"\s*" + _FIELD_REF.replace("ref>", "mref>") + r"\s*</div>)",
            # HTML comments and tags: references in attributes must stay untouched
            r"(?P<comment><!--.*?-->)",
            r"(?P<tag></?[a-zA-Z][^>]*>)",
            # conditional sections and comments are kept as they are
            r"(?P<section>\{\{[#^/!][^{}]*\}\})",
            _FIELD_REF,
        )
    ),
    re.DOTALL | re.IGNORECASE,
)


def field_name_of(reference: str) -> tuple[str, list[str]]:
    """Field name and filters of a reference such as ``furigana:Reading``."""
    parts = [p.strip() for p in reference.split(":")]
    return parts[-1], parts[:-1]


def _is_editable(reference: str, field_names: set[str]) -> str | None:
    name, filters = field_name_of(reference)
    if any(f.split(" ")[0] in _SKIPPED_FILTERS for f in filters):
        return None
    if name == TAGS_FIELD or name in field_names:
        return name
    return None


def _wrap(content: str, field: str, suffix: str = "") -> str:
    attr = html.escape(field, quote=True)
    return (
        f'<span class="{EDITABLE_CLASS}" data-field="{attr}" '
        f'style="display:inline-block;">{content}</span>{suffix}'
    )


def make_fields_editable(template: str, field_names: Iterable[str]) -> str:
    """Wrap the editable field references of ``template``.

    Only references to the note's own fields (and ``Tags``) are wrapped, and only
    where they produce page content: references inside tags or attributes,
    ``<script>``/``<style>`` blocks and comments are left alone, as are special
    fields such as ``{{FrontSide}}`` or ``{{Deck}}`` and type-in/TTS references.
    """
    if f'class="{EDITABLE_CLASS}"' in template:
        return template
    names = set(field_names)

    def replace(m: re.Match[str]) -> str:
        if m.group("ref") is not None:
            field = _is_editable(m.group("ref"), names)
            return _wrap(m.group(0), field) if field else m.group(0)
        if m.group("migaku") is not None:
            field = _is_editable(m.group("mref"), names)
            # the empty div keeps the line break the block wrapper used to cause
            return _wrap(m.group(0), field, "<div></div>") if field else m.group(0)
        return m.group(0)

    return _TOKEN.sub(replace, template)
