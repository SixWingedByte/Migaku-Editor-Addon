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


def _wrap(content: str, field: str, suffix: str = "", display: str = "inline-block") -> str:
    attr = html.escape(field, quote=True)
    return (
        f'<span class="{EDITABLE_CLASS}" data-field="{attr}" '
        f'style="display:{display};">{content}</span>{suffix}'
    )


# Elements whose content a card script parses itself, such as the readings and
# pitch accent add-on's data-jrp-generate elements. Markup added inside them breaks
# the parsing, so they're wrapped from the outside as a whole instead.
_GENERATED_START = re.compile(
    r"<(?P<tag>[a-zA-Z][a-zA-Z0-9]*)\b[^>]*?\sdata-jrp-generate\b[^>]*>", re.IGNORECASE
)
_BLOCK_TAGS = {"div", "p", "section", "article", "blockquote", "ul", "ol", "table", "pre"}
_PLACEHOLDER = "\x00{}\x00"


def _element_end(template: str, tag: str, start: int) -> int | None:
    """Index after the end tag matching the element whose start tag ends at ``start``."""
    tags = re.compile(rf"<(/?){tag}\b[^>]*>", re.IGNORECASE)
    depth = 1
    for m in tags.finditer(template, start):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return m.end()
    return None


def _wrap_generated_elements(template: str, names: set[str], kept: list[str]) -> str:
    """Replace data-jrp-generate elements with placeholders (see _GENERATED_START).

    An element whose content is a single editable field reference is wrapped as a
    whole; any other one is kept as it is, so its fields aren't editable in place.
    """
    out = []
    pos = 0
    while m := _GENERATED_START.search(template, pos):
        end = _element_end(template, m.group("tag"), m.end())
        if end is None:
            break
        element = template[m.start() : end]
        content = template[m.end() : end].rsplit("<", 1)[0]
        ref = re.fullmatch(r"\s*" + _FIELD_REF + r"\s*", content)
        field = _is_editable(ref.group("ref"), names) if ref else None
        if field:
            display = "block" if m.group("tag").lower() in _BLOCK_TAGS else "inline-block"
            element = _wrap(element, field, display=display)
        out.append(template[pos : m.start()] + _PLACEHOLDER.format(len(kept)))
        kept.append(element)
        pos = end
    out.append(template[pos:])
    return "".join(out)


def make_fields_editable(template: str, field_names: Iterable[str]) -> str:
    """Wrap the editable field references of ``template``.

    Only references to the note's own fields (and ``Tags``) are wrapped, and only
    where they produce page content: references inside tags or attributes,
    ``<script>``/``<style>`` blocks and comments are left alone, as are special
    fields such as ``{{FrontSide}}`` or ``{{Deck}}`` and type-in/TTS references.
    Elements a card script generates content from are wrapped from the outside.
    """
    if f'class="{EDITABLE_CLASS}"' in template:
        return template
    names = set(field_names)
    kept: list[str] = []
    template = _wrap_generated_elements(template, names, kept)

    def replace(m: re.Match[str]) -> str:
        if m.group("ref") is not None:
            field = _is_editable(m.group("ref"), names)
            return _wrap(m.group(0), field) if field else m.group(0)
        if m.group("migaku") is not None:
            field = _is_editable(m.group("mref"), names)
            # the empty div keeps the line break the block wrapper used to cause
            return _wrap(m.group(0), field, "<div></div>") if field else m.group(0)
        return m.group(0)

    template = _TOKEN.sub(replace, template)
    for i, element in enumerate(kept):
        template = template.replace(_PLACEHOLDER.format(i), element, 1)
    return template
