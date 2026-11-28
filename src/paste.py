# -*- coding: utf-8 -*-
"""Turns what the user pasted into the in-place editor into safe field HTML.

The reviewer script reads the clipboard only from a real paste event and sends
its contents here. This module never reads the clipboard itself, except to
confirm that a pasted ``file://`` URL really is on it.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests
from aqt import mw

from .sanitize import (
    IMAGE_DATA_PREFIX,
    PICTURE_EXTENSIONS,
    is_public_http_url,
    link_html,
    media_extension,
    sanitize_html,
    text_to_html,
)

MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT_SECONDS = 20


def _media_tag(fname: str) -> str:
    ext = fname.rsplit(".", 1)[-1].lower()
    if ext in PICTURE_EXTENSIONS:
        return f'<img src="{html.escape(urllib.parse.quote(fname), quote=True)}">'
    return f"[sound:{fname}]"


def _write_media(name: str, data: bytes) -> str:
    return mw.col.media.write_data(name, data)


def _image_from_data_url(data_url: str) -> str | None:
    m = IMAGE_DATA_PREFIX.match(data_url)
    if not m:
        return None
    try:
        data = base64.b64decode(data_url[m.end() :].strip(), validate=True)
    except ValueError:
        return None
    if not data or len(data) > MAX_DOWNLOAD_BYTES:
        return None
    ext = m.group(1).lower().replace("jpeg", "jpg")
    return _write_media(f"paste-{hashlib.sha1(data).hexdigest()}.{ext}", data)


def download(url: str, content_types: tuple[str, ...]) -> str | None:
    """Download a public http(s) URL into the media folder.

    Redirects are followed by hand so that every hop is checked, the response
    must have one of the given content types and its size is capped."""
    for _ in range(MAX_REDIRECTS + 1):
        if not is_public_http_url(url):
            return None
        try:
            with requests.get(
                url,
                stream=True,
                timeout=TIMEOUT_SECONDS,
                allow_redirects=False,
                headers={"User-Agent": "Mozilla/5.0 (compatible; Anki)"},
            ) as response:
                if response.is_redirect and "location" in response.headers:
                    url = urllib.parse.urljoin(url, response.headers["location"])
                    continue
                if response.status_code != 200:
                    return None
                content_type = response.headers.get("content-type", "").lower()
                if not content_type.startswith(content_types):
                    return None
                data = b""
                for chunk in response.iter_content(64 * 1024):
                    data += chunk
                    if len(data) > MAX_DOWNLOAD_BYTES:
                        return None
        except requests.RequestException:
            return None
        name = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).name
        if not name or "." not in name:
            subtype = content_type.split(";")[0].split("/")[-1]
            name = f"paste-{hashlib.sha1(data).hexdigest()}.{re.sub(r'[^a-z0-9]', '', subtype) or 'bin'}"
        return _write_media(name, data)
    return None


def _rewrite_image(src: str) -> str | None:
    if src.lower().startswith(("http://", "https://")):
        # keep the remote reference if it can't be downloaded, like Anki does
        return download(src, ("image/",)) or src
    if src.lower().startswith("data:"):
        return _image_from_data_url(src)
    return src


def _file_url_on_clipboard(url: str) -> bool:
    mime = mw.app.clipboard().mimeData()
    return bool(mime) and any(u.toString() == url for u in mime.urls())


def _local_file(url: str) -> str | None:
    """Copy a file that was copied in the file manager into the media folder."""
    if not media_extension(url) or not _file_url_on_clipboard(url):
        return None
    path = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path))
    if not path.is_file() or path.stat().st_size > MAX_DOWNLOAD_BYTES:
        return None
    return _write_media(path.name, path.read_bytes())


def process(payload: dict[str, Any], plain: bool) -> str:
    """Field HTML for a paste. Runs in a background thread (it may download)."""
    image = payload.get("image")
    if isinstance(image, str) and image:
        fname = _image_from_data_url(image)
        return _media_tag(fname) if fname else ""

    text = payload.get("text") if isinstance(payload.get("text"), str) else ""
    stripped = text.strip()
    if stripped and "\n" not in stripped:
        lower = stripped.lower()
        if lower.startswith("file://"):
            fname = _local_file(stripped)
            if fname:
                return _media_tag(fname)
        elif lower.startswith(("http://", "https://")):
            if media_extension(stripped):
                fname = download(stripped, ("image/", "audio/", "video/", "application/ogg"))
                if fname:
                    return _media_tag(fname)
            if not plain and not payload.get("html"):
                return link_html(stripped, stripped)

    html_text = payload.get("html")
    if isinstance(html_text, str) and html_text.strip():
        return sanitize_html(html_text, plain=plain, rewrite_image=_rewrite_image)
    return text_to_html(text)


def process_in_background(
    payload: dict[str, Any], plain: bool, on_done: Callable[[str], None]
) -> None:
    def done(future: Any) -> None:
        try:
            result = future.result()
        except Exception as exc:  # report, but don't lose the edit session
            print("Migaku Editor: paste failed:", exc)
            result = ""
        on_done(result)

    mw.taskman.run_in_background(lambda: process(payload, plain), done)
