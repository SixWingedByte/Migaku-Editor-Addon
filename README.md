<h2 align="center">Migaku Editor Addon</h2>

<p align="center">
<a title="Rate on AnkiWeb" href="https://ankiweb.net/shared/info/1051095155"><img src="https://glutanimate.com/logos/ankiweb-rate.svg"></a>
<a title="License: GNU AGPLv3" href="./LICENSE"><img  src="https://img.shields.io/badge/license-GNU AGPLv3-green.svg"></a>
<br>
<a title="Support us on Patreon" href="https://www.patreon.com/Migaku"><img src="https://img.shields.io/badge/patreon-support-orange.svg"></a>
<br>
<a title="Subscribe to Immerse with Migaku" href="https://www.youtube.com/c/ImmerseWithYoga"><img src="https://img.shields.io/badge/YouTube-Immerse%20with%20Yoga-red"></a>
<br>
<a title="Follow us on Twitter" href="https://twitter.com/Migaku_Yoga"><img src="https://img.shields.io/badge/Twitter-Immerse%20with%20Yoga-blue"></a>
</p>


> An Anki add-on that makes it easier to edit cards while reviewing.

This version works with Anki 25.09 and later, including Anki 26.09.

### Table of Contents

- [Installation](#installation)
- [Usage](#usage)
- [Building](#building)
- [License and Credits](#license-and-credits)

### Installation

1. Use Anki 25.09 or later.
2. Download the `.ankiaddon` file from the
   [latest release](https://github.com/SixWingedByte/Migaku-Editor-Addon/releases/latest)
   and install it with _Tools_ → _Add-ons_ → _Install from file..._ (or by double-clicking it).
   The version on AnkiWeb is the original add-on, which only works with Anki 2.1.35 and earlier.
3. Restart Anki.

### Usage

**Editing in place.** While reviewing, double-click a field on the card to edit it right
there. Changes are saved as you type, and the card is redrawn when you click anywhere
outside the field or press `Esc`. Tags (`{{Tags}}` on the card) are saved with `Enter`.
Empty fields are shown as small boxes so they can be filled in too. Both options can be
turned off in the _Migaku_ menu.

In the edit box:

| Keys | Action |
| --- | --- |
| `Ctrl`+`V` | Paste with formatting (formatting is cleaned up, images are saved to the media folder) |
| `Ctrl`+`Shift`+`V` | Paste without formatting |
| Drag an image | Resize it keeping its aspect ratio (`Ctrl`+drag: resize freely, `Shift`+click: original size) |
| `F9` / `F10` | Generate / remove readings with a Migaku language add-on, if installed |
| `F2` / `F3` / `F4` | Generate readings for the field / the selection, remove readings (Migaku Japanese, if installed) |

**The Migaku Editor window.** _Edit_ (`E`) during review opens the Migaku Editor instead of
Anki's editor. It stays open while you review and always shows the current card. On the
question side its fields are blurred so the answer isn't spoiled; they're shown when the
answer is, or when you click into the window. The card in the reviewer updates as you type.
While the window is open, editing in place is paused.

### Building

`python make.py` builds `target/migaku-editor_<version>.ankiaddon` from `src/`, and
`python -m unittest discover -s tests -t .` runs the tests. The
[Build add-on](.github/workflows/build.yml) workflow does both for every pull request.
To release, run the workflow from the Actions tab with a version (for example `2.0.1`), or
push a `v2.0.1` tag; either creates a draft release with the package attached.

### License and Credits

_Migaku Editor_ is

\*Copyright © 2020 Migaku ltd.

Migaku Editor is free and open-source software. The add-on code that runs within Anki is released under the GNU AGPLv3 license, extended by a number of additional terms. For more information please see the [LICENSE](./LICENSE) file that accompanied this program.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY.

---
