// Migaku Editor: in-place editing of fields in the reviewer.
// Field references in the card templates are wrapped in .editableField elements
// (see editable_template.py); double-clicking one opens an edit box over it.
(function () {
    "use strict";
    if (window.migakuInlineEditor) {
        return;
    }

    const PREFIX = "migakuEditor:";
    const SAVE_DELAY = 250;
    const TAGS = "Tags";

    const settings = Object.assign(
        { allowEdits: true, showEmpty: true },
        window.migakuInlineEditorSettings || {},
    );
    // the open edit box: { box, field, index, token, saveTimer, lastSaved }
    let current = null;
    let reopenIndex = null;

    function send(cmd, data) {
        pycmd(PREFIX + JSON.stringify(Object.assign({ cmd: cmd }, data || {})));
    }

    function editableFields() {
        return Array.from(document.querySelectorAll("#qa .editableField"));
    }

    // Opening and closing

    function open(element, reopen) {
        if (!settings.allowEdits || !element || element.dataset.field === undefined) {
            return;
        }
        close(true);
        const field = element.dataset.field;
        const styles = window.getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        const box = document.createElement("div");
        box.className = "migakuEditorInput";
        box.dataset.field = field;
        box.contentEditable = field === TAGS ? "plaintext-only" : "true";
        box.spellcheck = false;
        Object.assign(box.style, {
            top: window.scrollY + rect.top + "px",
            left: window.scrollX + rect.left + "px",
            minWidth: Math.max(rect.width, field === TAGS ? 200 : 40) + "px",
            minHeight: rect.height + "px",
            color: styles.color,
            fontSize: styles.fontSize,
            fontFamily: styles.fontFamily,
            backgroundColor: window.getComputedStyle(document.body).backgroundColor,
        });
        element.classList.add("migakuEditing");
        document.body.appendChild(box);
        current = {
            box: box,
            element: element,
            field: field,
            index: editableFields().indexOf(element),
            token: null,
            saveTimer: null,
            lastSaved: null,
        };
        box.addEventListener("input", scheduleSave);
        box.addEventListener("paste", onPaste);
        box.addEventListener("keydown", onKeyDown);
        box.addEventListener("mousedown", onImageMouseDown);
        send("open", { field: field, reopen: !!reopen });
    }

    // Called by Python with the field's current content once the edit is allowed
    function setFieldValue(token, field, value) {
        if (!current || current.field !== field || current.token) {
            return;
        }
        current.token = token;
        if (field === TAGS) {
            current.box.textContent = value;
        } else {
            current.box.innerHTML = value;
        }
        current.lastSaved = content();
        current.box.focus();
        const selection = window.getSelection();
        selection.selectAllChildren(current.box);
        selection.collapseToEnd();
    }

    function content() {
        if (!current) {
            return "";
        }
        return current.field === TAGS ? current.box.innerText : current.box.innerHTML;
    }

    // Close the box; saves its content first if save is true. The card is redrawn
    // afterwards unless redraw is false.
    function close(save, redraw) {
        if (!current) {
            return;
        }
        const closing = current;
        current = null;
        clearTimeout(closing.saveTimer);
        if (closing.token) {
            const data = { token: closing.token, redraw: redraw !== false };
            if (save) {
                data.html = closing.field === TAGS ? closing.box.innerText : closing.box.innerHTML;
            }
            send("finish", data);
        }
        closing.box.remove();
        if (closing.element) {
            closing.element.classList.remove("migakuEditing");
        }
    }

    // Saving while typing

    function scheduleSave() {
        if (!current || !current.token || current.field === TAGS) {
            return;
        }
        clearTimeout(current.saveTimer);
        current.saveTimer = setTimeout(saveNow, SAVE_DELAY);
    }

    function saveNow() {
        if (!current || !current.token || current.field === TAGS) {
            return;
        }
        const html = content();
        if (html !== current.lastSaved) {
            current.lastSaved = html;
            send("save", { token: current.token, html: html });
        }
    }

    // Keys

    function languageOfCard() {
        const languages = [
            "chinese", "german", "french", "spanish", "english", "portuguese", "russian", "italian",
        ];
        for (const language of languages) {
            if (document.getElementsByClassName("wrapped-" + language).length) {
                return language.charAt(0).toUpperCase() + language.slice(1);
            }
        }
        return null;
    }

    function generate(kind, html) {
        if (!current || !current.token) {
            return;
        }
        clearTimeout(current.saveTimer);
        const data = { token: current.token, kind: kind, html: html, index: current.index };
        if (kind === "language") {
            data.language = languageOfCard();
        }
        send("generate", data);
    }

    function replaceContent(html) {
        current.box.innerHTML = html;
        current.box.focus();
        saveNow();
    }

    function onKeyDown(event) {
        // keep the reviewer's own key handlers out of the edit box
        event.stopPropagation();
        if (!current || !current.token) {
            return;
        }
        const isTags = current.field === TAGS;
        if (event.key === "Escape" || (isTags && event.key === "Enter")) {
            event.preventDefault();
            close(true);
        } else if (isTags) {
            return;
        } else if (event.key === "F9") {
            event.preventDefault();
            generate("language", current.box.innerHTML);
        } else if (event.key === "F10") {
            event.preventDefault();
            replaceContent(removeLanguageBrackets(current.box.innerHTML));
        } else if (event.key === "F2") {
            event.preventDefault();
            generate("parsed", current.box.innerHTML);
        } else if (event.key === "F3") {
            event.preventDefault();
            generate("individual", markSelection(current.box));
        } else if (event.key === "F4") {
            event.preventDefault();
            replaceContent(removeBrackets(current.box.innerHTML));
        }
    }

    // Pasting: the content comes from the paste event; Python cleans it up
    // (and downloads images) before it's inserted.

    function onPaste(event) {
        event.preventDefault();
        if (!current || !current.token || current.field === TAGS) {
            if (current && current.field === TAGS) {
                document.execCommand("insertText", false, event.clipboardData.getData("text/plain"));
            }
            return;
        }
        const token = current.token;
        const clipboard = event.clipboardData;
        const data = {
            token: token,
            html: clipboard.getData("text/html"),
            text: clipboard.getData("text/plain"),
        };
        const image = Array.from(clipboard.items).find(
            (item) => item.kind === "file" && item.type.startsWith("image/"),
        );
        if (image && !data.html) {
            const reader = new FileReader();
            reader.onload = () => {
                data.image = reader.result;
                send("paste", data);
            };
            reader.readAsDataURL(image.getAsFile());
        } else {
            send("paste", data);
        }
    }

    function insertHtml(token, html) {
        if (!current || current.token !== token) {
            return;
        }
        current.box.focus();
        document.execCommand("insertHTML", false, html);
        saveNow();
    }

    // Image resizing in the edit box: drag to resize keeping the aspect ratio,
    // Ctrl+drag to resize freely, Shift+click to restore the original size.

    function onImageMouseDown(event) {
        const image = event.target;
        if (!(image instanceof HTMLImageElement) || event.button !== 0) {
            return;
        }
        event.preventDefault();
        if (event.shiftKey) {
            image.style.width = "";
            image.style.height = "";
            saveNow();
            return;
        }
        const rect = image.getBoundingClientRect();
        const aspect = rect.height / rect.width || 1;
        const keepAspect = !event.ctrlKey;
        function onMove(move) {
            const width = Math.max(20, move.clientX - rect.left);
            const height = keepAspect ? width * aspect : Math.max(20, move.clientY - rect.top);
            image.style.width = Math.round(width) + "px";
            image.style.height = Math.round(height) + "px";
        }
        function onUp() {
            document.removeEventListener("mousemove", onMove, true);
            document.removeEventListener("mouseup", onUp, true);
            saveNow();
        }
        document.addEventListener("mousemove", onMove, true);
        document.addEventListener("mouseup", onUp, true);
    }

    // Text helpers for the Migaku language add-on syntax

    function protect(text, pattern, marker, saved) {
        return text.replace(pattern, (match) => {
            saved.push(match);
            return marker;
        });
    }

    function restore(text, marker, saved) {
        let i = 0;
        return text.split(marker).reduce((acc, part) => acc + saved[i++] + part);
    }

    function stripBrackets(text, removeSpaces, keepPattern) {
        if (!text || !/\[[^\[]*?\]/.test(text)) {
            return text;
        }
        const tags = [];
        const kept = [];
        text = protect(text, /<[^<]*?>/g, "\u0001", tags);
        text = protect(text, keepPattern, "\u0002", kept);
        if (removeSpaces) {
            text = text.replace(/ /g, "");
        }
        text = text.replace(/\[[^\[]*?\]/g, "");
        text = restore(text, "\u0002", kept);
        return restore(text, "\u0001", tags);
    }

    // F4: remove generated readings, keeping sound tags and numbered brackets
    function removeBrackets(text) {
        return stripBrackets(text, true, /(\[sound:[^\]]+?\])|(?:\[\d*\])|(?:\[[\w ]+?\])/g);
    }

    // F10: remove readings of the Migaku language add-ons
    function removeLanguageBrackets(text) {
        const chinese = document.getElementsByClassName("wrapped-chinese").length > 0;
        return stripBrackets(text, chinese, /(\[sound:[^\]]+?\])|(?:\[\d*\])/g);
    }

    // Marks the selection (or the caret) with --IND-- for the Japanese add-on
    function markSelection(box) {
        const selection = window.getSelection();
        if (!selection.rangeCount || !box.contains(selection.anchorNode)) {
            return box.innerHTML;
        }
        const clone = box.cloneNode(true);
        const range = selection.getRangeAt(0);
        const path = (node) => {
            const indexes = [];
            while (node !== box) {
                indexes.unshift(Array.prototype.indexOf.call(node.parentNode.childNodes, node));
                node = node.parentNode;
            }
            return indexes;
        };
        const find = (indexes) => indexes.reduce((node, i) => node.childNodes[i], clone);
        const insertMarker = (container, offset) => {
            if (container.nodeType === Node.TEXT_NODE) {
                container.textContent =
                    container.textContent.slice(0, offset) + "--IND--" + container.textContent.slice(offset);
            } else {
                container.insertBefore(document.createTextNode("--IND--"), container.childNodes[offset] || null);
            }
        };
        const start = find(path(range.startContainer));
        const end = find(path(range.endContainer));
        if (!range.collapsed && range.toString().length > 1) {
            // insert the end first so the start offset stays valid
            insertMarker(end, range.endOffset);
        }
        insertMarker(start, range.startOffset);
        return clone.innerHTML;
    }

    // Card updates

    function showEmptyFields() {
        if (!settings.showEmpty || !settings.allowEdits) {
            return;
        }
        for (const field of editableFields()) {
            const text = field.innerHTML.replace(/<(?!img)[^>]*>/gi, "").trim();
            if (text === "" && !field.querySelector("img")) {
                field.classList.add("emptyEditable");
            }
        }
    }

    function onCardUpdate() {
        // a new card (or the redrawn card) replaces the content the box belongs to
        close(true, false);
        onShownHook.push(() => {
            showEmptyFields();
            if (reopenIndex !== null) {
                const index = reopenIndex;
                reopenIndex = null;
                open(editableFields()[index], true);
            }
        });
    }

    function reopenAfterUpdate(index) {
        reopenIndex = index;
    }

    function configure(newSettings) {
        Object.assign(settings, newSettings);
        if (!settings.allowEdits) {
            close(true);
        }
        for (const field of editableFields()) {
            field.classList.remove("emptyEditable");
        }
        showEmptyFields();
        document.documentElement.classList.toggle("migakuEditsAllowed", settings.allowEdits);
    }

    // Listeners

    document.addEventListener("dblclick", (event) => {
        if (!settings.allowEdits || (current && current.box.contains(event.target))) {
            return;
        }
        const element = event.target instanceof Element && event.target.closest("#qa .editableField");
        if (element) {
            window.getSelection().removeAllRanges();
            open(element, false);
        }
    });

    // clicking outside the box saves and closes it
    document.addEventListener(
        "mousedown",
        (event) => {
            if (current && !current.box.contains(event.target)) {
                close(true);
            }
        },
        true,
    );

    document.addEventListener("click", () => send("bodyClick"));

    document.documentElement.classList.toggle("migakuEditsAllowed", settings.allowEdits);

    const api = {
        configure: configure,
        setFieldValue: setFieldValue,
        insertHtml: insertHtml,
        close: close,
        onCardUpdate: onCardUpdate,
        reopenAfterUpdate: reopenAfterUpdate,
    };
    Object.freeze(api);
    Object.defineProperty(window, "migakuInlineEditor", {
        value: api,
        writable: false,
        configurable: false,
    });
})();
