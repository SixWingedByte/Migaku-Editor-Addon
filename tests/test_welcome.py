"""Turning off the welcome message (src/welcome.py), with Anki replaced by stand-ins.

The other Migaku add-ons show the same message. They tell each other it was
turned off by setting mw.MigakuShouldNotShowMessage.
"""
import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

from tests import helpers


class FakeAddonManager:
    """Keeps the add-on's config the way Anki does across restarts."""

    def __init__(self):
        self.saved = None

    def addonFromModule(self, module):
        return module.split(".")[0]

    def getConfig(self, module):
        return dict(self.saved or {"editFields": True, "showEmptyFields": True, "displayAgain": True})

    def writeConfig(self, module, conf):
        self.saved = dict(conf)


class FakeTaskManager:
    """Like Anki's, on_done runs later: after the other profile_did_open hooks."""

    def __init__(self):
        self.pending = []

    def run_in_background(self, task, on_done):
        future = mock.Mock()
        future.result.return_value = task()
        self.pending.append(lambda: on_done(future))

    def finish(self):
        while self.pending:
            self.pending.pop(0)()


def start_anki(addon_manager):
    """Imports welcome.py against a fresh main window, as when Anki starts."""
    mw = types.SimpleNamespace(addonManager=addon_manager, taskman=FakeTaskManager())
    qt = types.ModuleType("aqt.qt")
    qt.QCheckBox = qt.QMessageBox = qt.QIcon = mock.Mock
    stubs = {
        "aqt": types.ModuleType("aqt"),
        "aqt.qt": qt,
        "aqt.utils": types.ModuleType("aqt.utils"),
        "aqt.webview": types.ModuleType("aqt.webview"),
        "requests": types.ModuleType("requests"),
    }
    stubs["aqt"].mw = mw
    stubs["aqt"].gui_hooks = mock.Mock()
    stubs["aqt.utils"].openLink = mock.Mock()
    stubs["aqt.webview"].AnkiWebView = mock.Mock
    package = types.ModuleType("migaku_editor")
    package.__path__ = [helpers.SRC_DIR]
    stubs["migaku_editor"] = package
    with mock.patch.dict(sys.modules, stubs):
        for name in ("utils", "welcome"):
            spec = importlib.util.spec_from_file_location(
                f"migaku_editor.{name}", os.path.join(helpers.SRC_DIR, f"{name}.py")
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
    module.latest_video_ids = lambda: []
    return mw, module


class OtherMigakuAddon:
    """The message code of the other Migaku add-ons: synchronous, with its own config."""

    def __init__(self):
        self.display_again = True

    def on_profile_open(self, mw, popup):
        if self.display_again and not hasattr(mw, "MigakuShouldNotShowMessage"):
            if popup("other"):
                self.display_again = False
                mw.MigakuShouldNotShowMessage = True
        elif self.display_again:
            self.display_again = False
            mw.MigakuShouldNotShowMessage = True
        else:
            mw.MigakuShouldNotShowMessage = True


class WelcomeMessageTest(unittest.TestCase):
    def setUp(self):
        self.addon_manager = FakeAddonManager()
        self.other = None

    def restart(self, check_box=True):
        """Starts Anki and returns the popups shown; the user ticks the box on each."""
        mw, welcome = start_anki(self.addon_manager)
        shown = []

        def popup(who):
            shown.append(who)
            return check_box

        welcome.show_message = lambda content: popup("editor")
        welcome.maybe_show()
        if self.other:
            self.other.on_profile_open(mw, popup)
        mw.taskman.finish()
        return shown

    def test_stays_off_after_ticking_the_box(self):
        self.assertEqual(self.restart(), ["editor"])
        self.assertFalse(self.addon_manager.saved["displayAgain"])
        self.assertEqual(self.restart(), [])
        self.assertEqual(self.restart(), [])

    def test_shown_again_if_the_box_is_not_ticked(self):
        self.assertEqual(self.restart(check_box=False), ["editor"])
        self.assertEqual(self.restart(check_box=False), ["editor"])

    def test_turned_off_in_another_migaku_addon_while_fetching_videos(self):
        self.other = OtherMigakuAddon()
        self.assertEqual(self.restart(), ["other"])
        self.assertFalse(self.addon_manager.saved["displayAgain"])
        self.assertEqual(self.restart(), [])

    def test_turned_off_here_turns_off_another_migaku_addon(self):
        self.restart()
        self.other = OtherMigakuAddon()
        self.assertEqual(self.restart(), [])
        self.assertFalse(self.other.display_again)


if __name__ == "__main__":
    unittest.main()
