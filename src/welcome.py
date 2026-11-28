# -*- coding: utf-8 -*-
"""The Migaku welcome message, shown when a profile opens until it's turned off."""

from __future__ import annotations

import re
from typing import Any

import requests
from aqt import gui_hooks, mw
from aqt.qt import QCheckBox, QMessageBox
from aqt.utils import openLink
from aqt.webview import AnkiWebView

from .utils import get_config, icon, save_config_value

CHANNEL_URL = "https://www.youtube.com/channel/UCQFe3x4WAgm7joN5daMm5Ew/videos"
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
MAX_VIDEOS = 7

MESSAGE = """
<style>
    body { margin: 0; padding: 0 15px; background: white !important; color: #404040;
           font-family: Helvetica, Arial, sans-serif; line-height: 1.5; }
    h3 { margin-top: 5px; font-weight: 600; }
    a.video { display: inline-block; margin: 0 8px 8px 0; }
    a.video img { display: block; border-radius: 4px; }
</style>
<h3>Thanks so much for using the Migaku Add-on series!</h3>
<div>
    If you would like to ensure you don't miss any Migaku updates, or new releases,
    please consider visiting our <a href="https://migaku.io">website</a>, and following us on
    <a href="https://www.youtube.com/channel/UCQFe3x4WAgm7joN5daMm5Ew">YouTube</a> and
    <a href="https://twitter.com/Migaku_Yoga">Twitter</a>!<br>
    Also, please consider supporting Migaku on <a href="https://www.patreon.com/Migaku">Patreon</a>
    if you have found value in our work!
</div>
<div>%s</div>
"""


def latest_video_ids() -> list[str]:
    response = requests.get(CHANNEL_URL, timeout=10)
    ids = re.findall(r'\{"videoId":"([A-Za-z0-9_-]{11})"', response.text)
    return list(dict.fromkeys(ids))[:MAX_VIDEOS]


def videos_html(video_ids: list[str]) -> str:
    parts = []
    for i, vid in enumerate(v for v in video_ids if VIDEO_ID.match(v)):
        if i == 0:
            parts.append("<h3>Check Out Our Latest Release:</h3>")
        elif i == 1:
            parts.append("<h3>Previous Videos:</h3>")
        width = 480 if i == 0 else 200
        parts.append(
            f'<a class="video" href="https://www.youtube.com/watch?v={vid}">'
            f'<img width="{width}" src="https://i.ytimg.com/vi/{vid}/mqdefault.jpg"></a>'
        )
    return "".join(parts)


def _on_bridge_command(cmd: str) -> None:
    # links open in the browser; only YouTube videos and the pages above are linked
    if cmd.startswith("openLink:https://"):
        openLink(cmd[len("openLink:") :])


def show_message(content: str) -> bool:
    """Show the message; returns True if it shouldn't be shown again."""
    mb = QMessageBox(mw)
    mb.setWindowIcon(icon())
    mb.setWindowTitle("Migaku")
    checkbox = QCheckBox("Don't show me the welcome screen again.")
    web = AnkiWebView(parent=mb)
    web.set_bridge_command(_on_bridge_command, mb)
    web.setFixedSize(680, 450)
    web.stdHtml(MESSAGE % content)
    layout = mb.layout()
    layout.addWidget(web, 0, 1)
    layout.addWidget(checkbox, 1, 1)
    mb.addButton(QMessageBox.StandardButton.Ok).setDefault(True)
    try:
        mb.exec()
        return checkbox.isChecked()
    finally:
        web.cleanup()


def _disable() -> None:
    save_config_value("displayAgain", False)
    mw.MigakuShouldNotShowMessage = True


def _should_show() -> bool:
    """Whether to show the message, turning it off here if another Migaku
    add-on says it was turned off there."""
    if not get_config()["displayAgain"]:
        mw.MigakuShouldNotShowMessage = True
        return False
    if hasattr(mw, "MigakuShouldNotShowMessage"):
        _disable()
        return False
    return True


def _show(video_ids: list[str]) -> None:
    if show_message(videos_html(video_ids)):
        _disable()


def maybe_show() -> None:
    if not _should_show():
        return

    def on_done(future: Any) -> None:
        # The other Migaku add-ons show the same message while the videos are
        # being fetched. If it was turned off in one of them meanwhile, this
        # one has to be turned off too, not shown again.
        if not _should_show():
            return
        try:
            ids = future.result()
        except Exception:
            ids = []
        _show(ids)

    # fetch the videos without blocking Anki's startup
    mw.taskman.run_in_background(latest_video_ids, on_done)


def setup() -> None:
    gui_hooks.profile_did_open.append(maybe_show)
