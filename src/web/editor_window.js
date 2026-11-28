// Migaku Editor window: hides the fields on the question side until the answer
// is shown or the window is clicked.
(function () {
    "use strict";
    if (window.migakuEditorWindow) {
        return;
    }
    const api = {
        hide() {
            document.documentElement.classList.add("migaku-fields-hidden");
            const selection = window.getSelection();
            if (selection) {
                selection.removeAllRanges();
            }
        },
        show() {
            document.documentElement.classList.remove("migaku-fields-hidden");
        },
    };
    for (const type of ["mousedown", "keydown"]) {
        document.addEventListener(type, api.show, true);
    }
    Object.defineProperty(window, "migakuEditorWindow", { value: Object.freeze(api) });
})();
