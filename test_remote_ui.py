"""Check text input and shortcut behavior with GTK widgets."""

import unittest
from unittest.mock import Mock

from remote_ui import RemoteApp, RemoteWindow
from androidtvremote2 import AndroidTVRemote, ConnectionClosed
from gi.repository import Gdk, Gio


class TextInputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = RemoteApp("localhost")
        cls.app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        cls.app.register(None)

    def setUp(self):
        self.window = RemoteWindow(self.app, "localhost")
        self.addCleanup(self.window.destroy)
        self.window.remote = Mock(spec=AndroidTVRemote)
        self.window.set_status("Connected", connected=True)

    def test_enter_sends_text_with_spaces_and_clears_the_entry(self):
        self.window.text_entry.set_text("  café  ")
        self.window.text_entry.emit("activate")
        self.window.remote.send_text.assert_called_once_with("  café  ")
        self.assertEqual(self.window.text_entry.get_text(), "")

    def test_disconnected_remote_keeps_the_draft(self):
        self.window.text_entry.set_text("draft")
        self.window.remote.send_text.side_effect = ConnectionClosed
        self.window.text_entry.emit("activate")
        self.assertEqual(self.window.text_entry.get_text(), "draft")
        self.assertFalse(self.window.controls.get_sensitive())

    def test_arrow_keys_go_to_the_tv_only_outside_the_text_entry(self):
        self.window.text_entry.grab_focus()
        self.assertFalse(self.window.on_key_pressed(None, Gdk.KEY_Left, 0, 0))
        self.window.remote.send_key_command.assert_not_called()

        self.window.set_focus(None)
        self.assertTrue(self.window.on_key_pressed(None, Gdk.KEY_Left, 0, 0))
        self.window.remote.send_key_command.assert_called_once_with("DPAD_LEFT")
