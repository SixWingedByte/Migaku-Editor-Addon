# -*- coding: utf-8 -*-
"""Whitelist sanitizer for HTML pasted into the in-place editor.

Pasted HTML comes from the clipboard, which any web page can fill, so only a
fixed set of formatting tags and attributes is kept. Everything else is dropped:
scripts, event handlers, ``javascript:`` links, forms, frames and so on. This
module doesn't depend on Anki, so it can be tested on its own.
"""

from __future__ import annotations

import html
import ipaddress
import re
import socket
import urllib.parse
from collections.abc import Callable
from html.parser import HTMLParser

ALLOWED_TAGS = {
    "a", "b", "big", "blockquote", "br", "code", "div", "em", "font", "h1", "h2",
    "h3", "h4", "h5", "h6", "hr", "i", "img", "li", "mark", "ol", "pre", "rb", "rp",
    "rt", "ruby", "s", "small", "span", "strike", "strong", "sub", "sup", "table",
    "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
}  # fmt: skip
# Tags converted to an allowed one
RENAMED_TAGS = {"p": "div"}
# Tags removed together with everything inside them
DROPPED_WITH_CONTENT = {
    "applet", "audio", "button", "canvas", "embed", "frame", "frameset", "head",
    "iframe", "math", "noembed", "noframes", "noscript", "object", "script",
    "select", "style", "svg", "template", "textarea", "title", "video",
}  # fmt: skip
VOID_TAGS = {"br", "hr", "img"}

GLOBAL_ATTRS = {"style", "dir", "lang"}
TAG_ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "font": {"color", "face", "size"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
    "ol": {"start", "type"},
}

STYLE_PROPERTIES = {
    "background-color", "color", "font-family", "font-size", "font-style",
    "font-weight", "height", "text-align", "text-decoration",
    "text-decoration-line", "vertical-align", "width",
}  # fmt: skip
_UNSAFE_STYLE_VALUE = re.compile(r"url\s*\(|expression\s*\(|javascript:|@import|[\\<>]", re.I)

LINK_SCHEMES = ("http://", "https://", "mailto:")
IMAGE_DATA_PREFIX = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,", re.I)
# Media files that a pasted URL or file may point to, as in Anki's own editor
PICTURE_EXTENSIONS = ("jpg", "jpeg", "png", "tif", "tiff", "gif", "svg", "webp", "avif")
AUDIO_EXTENSIONS = (
    "3gp", "aac", "avi", "flac", "m4a", "mkv", "mov", "mp3", "mp4", "mpeg",
    "mpg", "oga", "ogg", "ogv", "ogx", "opus", "spx", "wav", "webm",
)  # fmt: skip


def sanitize_style(style: str) -> str:
    kept = []
    for declaration in style.split(";"):
        if ":" not in declaration:
            continue
        prop, value = declaration.split(":", 1)
        prop, value = prop.strip().lower(), value.strip()
        if prop in STYLE_PROPERTIES and value and not _UNSAFE_STYLE_VALUE.search(value):
            kept.append(f"{prop}: {value}")
    return "; ".join(kept)


def is_safe_image_src(src: str) -> bool:
    """Media file names, http(s) URLs and inline images are fine; other schemes
    (``javascript:``, ``file:``, ...) are not."""
    src = src.strip()
    lower = src.lower()
    if lower.startswith(("http://", "https://")) or IMAGE_DATA_PREFIX.match(src):
        return True
    return not re.match(r"^[a-z][a-z0-9+.-]*:", lower) and not lower.startswith("//")


class _Sanitizer(HTMLParser):
    def __init__(self, plain: bool, rewrite_image: Callable[[str], str | None] | None):
        super().__init__(convert_charrefs=True)
        self.plain = plain
        self.rewrite_image = rewrite_image
        self.out: list[str] = []
        self.open: list[str] = []
        self.skip_depth = 0
        self.skip_tag: str | None = None

    # output helpers

    def _start(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool) -> None:
        if self.plain:
            if tag == "img":
                self._image(attrs)
            elif tag == "br":
                self.out.append("<br>")
            return
        if tag == "img":
            self._image(attrs)
            return
        allowed = GLOBAL_ATTRS | TAG_ATTRS.get(tag, set())
        rendered = []
        for name, value in attrs:
            name = name.lower()
            if name not in allowed or value is None:
                continue
            if name == "style":
                value = sanitize_style(value)
                if not value:
                    continue
            if name == "href" and not value.strip().lower().startswith(LINK_SCHEMES):
                continue
            rendered.append(f' {name}="{html.escape(value, quote=True)}"')
        self.out.append(f"<{tag}{''.join(rendered)}>")
        if tag not in VOID_TAGS and not self_closing:
            self.open.append(tag)

    def _image(self, attrs: list[tuple[str, str | None]]) -> None:
        values = {name.lower(): value for name, value in attrs if value is not None}
        src = values.get("src", "").strip()
        if not src or not is_safe_image_src(src):
            return
        if self.rewrite_image:
            new_src = self.rewrite_image(src)
            if not new_src:
                return
            src = new_src
        rendered = [f' src="{html.escape(src, quote=True)}"']
        if not self.plain:
            for name in ("alt", "title", "width", "height"):
                if name in values:
                    rendered.append(f' {name}="{html.escape(values[name], quote=True)}"')
            if "style" in values and (style := sanitize_style(values["style"])):
                rendered.append(f' style="{html.escape(style, quote=True)}"')
        self.out.append(f"<img{''.join(rendered)}>")

    # parser callbacks

    def _normalize(self, tag: str) -> str:
        tag = tag.lower()
        return RENAMED_TAGS.get(tag, tag)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._handle_start(tag, attrs, False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._handle_start(tag, attrs, True)

    def _handle_start(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool) -> None:
        tag = self._normalize(tag)
        if self.skip_depth:
            if tag == self.skip_tag and not self_closing:
                self.skip_depth += 1
            return
        if tag in DROPPED_WITH_CONTENT:
            if not self_closing:
                self.skip_tag = tag
                self.skip_depth = 1
            return
        if tag in ALLOWED_TAGS:
            self._start(tag, attrs, self_closing)

    def handle_endtag(self, tag: str) -> None:
        tag = self._normalize(tag)
        if self.skip_depth:
            if tag == self.skip_tag:
                self.skip_depth -= 1
            return
        if self.plain:
            if tag in ("div", "li", "tr") or tag.startswith("h"):
                self.out.append("<br>")
            return
        if tag not in self.open:
            return
        while self.open:
            open_tag = self.open.pop()
            self.out.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.out.append(html.escape(data, quote=False))

    def close(self) -> None:
        super().close()
        while self.open:
            self.out.append(f"</{self.open.pop()}>")


def sanitize_html(
    text: str,
    plain: bool = False,
    rewrite_image: Callable[[str], str | None] | None = None,
) -> str:
    """Return ``text`` with only whitelisted tags and attributes.

    ``plain`` keeps only the text, images and line breaks. ``rewrite_image``
    is called with each image source that passed the checks and returns the
    source to use instead, or ``None`` to drop the image.
    """
    # Anki marks HTML copied from its own editor; it's still untrusted here,
    # since any page can put the same marker on the clipboard
    if text.startswith("<!--anki-->"):
        text = text[len("<!--anki-->") :]
    parser = _Sanitizer(plain, rewrite_image)
    parser.feed(text)
    parser.close()
    result = "".join(parser.out)
    if plain:
        result = re.sub(r"(<br>)+$", "", result)
    return result


def text_to_html(text: str) -> str:
    """Plain text as HTML, keeping line breaks and runs of spaces."""
    text = html.escape(text, quote=False)
    text = text.replace("\r\n", "\n").replace("\n", "<br>").replace("\t", " " * 4)
    return re.sub(" ( +)", lambda m: " " + m.group(1).replace(" ", "&nbsp;"), text)


def link_html(url: str, label: str) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label, quote=False)}</a>'


def media_extension(url: str) -> str | None:
    """The media file extension of a URL's path, if it has a supported one."""
    path = urllib.parse.urlparse(url).path.lower()
    ext = path.rsplit(".", 1)[-1] if "." in path else ""
    return ext if ext in PICTURE_EXTENSIONS + AUDIO_EXTENSIONS else None


def is_public_http_url(
    url: str,
    resolve: Callable[[str], list[str]] | None = None,
) -> bool:
    """True if ``url`` is http(s) and its host only resolves to public addresses.

    Pasted HTML can name any URL, so downloads are limited to the public
    internet: no loopback, private network, link-local or reserved addresses.
    """
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if resolve is None:
        resolve = _resolve
    try:
        addresses = resolve(parsed.hostname)
    except OSError:
        return False
    if not addresses:
        return False
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address.split("%", 1)[0])
        except ValueError:
            return False
        if not ip.is_global or ip.is_multicast:
            return False
    return True


def _resolve(host: str) -> list[str]:
    return [str(info[4][0]) for info in socket.getaddrinfo(host, None)]
