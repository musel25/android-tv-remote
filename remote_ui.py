"""Use the Android TV remote in a desktop window."""

import argparse
import asyncio
import os
import re

import gi
from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth
from gi.events import GLibEventLoopPolicy

from remote import KEYS, make_remote

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402


SHORTCUTS = {
    Gdk.KEY_Up: "up",
    Gdk.KEY_Down: "down",
    Gdk.KEY_Left: "left",
    Gdk.KEY_Right: "right",
    Gdk.KEY_Escape: "back",
}


class RemoteWindow(Adw.ApplicationWindow):
    def __init__(self, app, host, name=None):
        super().__init__(
            application=app, title="TV Remote", default_width=340, resizable=False
        )
        self.host = host
        self.remote = None
        self.task = None

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        self.set_content(toolbar)
        body = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=16,
            margin_top=16, margin_bottom=24, margin_start=24, margin_end=24,
        )
        toolbar.set_content(body)
        identity = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        identity.set_size_request(284, -1)
        body.append(identity)
        title = Gtk.Label(label=name or host)
        title.add_css_class("title-2")
        identity.append(title)
        self.status = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.status.add_css_class("dim-label")
        identity.append(self.status)
        self.retry = Gtk.Button(label="Try again", halign=Gtk.Align.CENTER, visible=False)
        self.retry.connect("clicked", self.connect_to_tv)
        identity.append(self.retry)

        self.pairing = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, visible=False)
        self.code = Gtk.Entry(placeholder_text="Pairing code", width_chars=12, max_length=6)
        self.code.update_property([Gtk.AccessibleProperty.LABEL], ["Pairing code"])
        self.code.connect("activate", self.submit_code)
        self.pairing.append(self.code)
        pair = Gtk.Button(label="Pair", css_classes=["suggested-action"])
        pair.connect("clicked", self.submit_code)
        self.pairing.append(pair)
        body.append(self.pairing)

        self.controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, sensitive=False)
        body.append(self.controls)

        text_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        text_row = Gtk.Box(spacing=8)
        self.text_entry = Gtk.Entry(placeholder_text="Type or paste text", hexpand=True)
        self.text_entry.update_property([Gtk.AccessibleProperty.LABEL], ["TV text"])
        self.text_entry.connect("activate", self.send_text)
        text_row.append(self.text_entry)
        send_button = Gtk.Button(label="Send", sensitive=False)
        send_button.connect("clicked", self.send_text)
        self.text_entry.connect(
            "changed", lambda entry: send_button.set_sensitive(bool(entry.get_text()))
        )
        text_row.append(send_button)
        text_group.append(text_row)
        text_hint = Gtk.Label(label="Open a text field on the TV first.", xalign=0)
        text_hint.add_css_class("dim-label")
        text_hint.add_css_class("caption")
        text_group.append(text_hint)
        self.controls.append(text_group)

        pad = Gtk.Grid(
            row_spacing=8, column_spacing=8, halign=Gtk.Align.CENTER,
            row_homogeneous=True, column_homogeneous=True,
        )
        for command, label, icon, x, y in (
            ("up", "Up", "go-up-symbolic", 1, 0),
            ("left", "Left", "go-previous-symbolic", 0, 1),
            ("ok", "OK", None, 1, 1),
            ("right", "Right", "go-next-symbolic", 2, 1),
            ("down", "Down", "go-down-symbolic", 1, 2),
        ):
            button = self.remote_button(command, label, icon)
            button.set_size_request(60, 60)
            button.add_css_class("circular")
            if command == "ok":
                button.add_css_class("suggested-action")
            pad.attach(button, x, y, 1, 1)
        self.controls.append(pad)

        actions = Gtk.Box(spacing=8, homogeneous=True)
        for command, label in (("back", "Back"), ("home", "Home"), ("play", "Play / pause")):
            actions.append(self.remote_button(command, label))
        self.controls.append(actions)
        self.controls.append(Gtk.Separator())

        volume = Gtk.Box(spacing=6)
        volume.append(Gtk.Label(label="Volume", hexpand=True, xalign=0))
        for command, label, icon in (
            ("-", "Volume down", "list-remove-symbolic"),
            ("mute", "Mute", "audio-volume-muted-symbolic"),
            ("+", "Volume up", "list-add-symbolic"),
        ):
            volume.append(self.remote_button(command, label, icon))
        self.controls.append(volume)

        shortcuts = Gtk.EventControllerKey()
        shortcuts.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        shortcuts.connect("key-pressed", self.on_key_pressed)
        self.add_controller(shortcuts)

    def on_key_pressed(self, _controller, keyval, _keycode, state):
        command = SHORTCUTS.get(keyval)
        modifiers = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK
        if command is None or state & modifiers or not self.controls.get_sensitive():
            return False
        focus = self.get_focus()
        if focus is self.text_entry or (focus and focus.is_ancestor(self.text_entry)):
            return False
        self.send(command)
        return True

    def remote_button(self, command, label, icon=None):
        button = Gtk.Button(tooltip_text=label)
        if icon:
            button.set_icon_name(icon)
            button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        else:
            button.set_label(label)
        button.connect("clicked", lambda _button: self.send(command))
        return button

    def set_status(self, message, connected=False, retry=False):
        self.status.set_text(message)
        self.controls.set_sensitive(connected)
        self.retry.set_visible(retry)

    def connect_to_tv(self, _button=None):
        self.set_status("Connecting…")
        self.pairing.set_visible(False)
        self.task = asyncio.create_task(self.connect_remote())

    async def connect_remote(self):
        if self.remote:
            self.remote.disconnect()
        try:
            self.remote = make_remote(self.host, enable_ime=True)
            async with asyncio.timeout(8):
                if await self.remote.async_generate_cert_if_missing():
                    await self.start_pairing()
                    return
                try:
                    await self.remote.async_connect()
                except InvalidAuth:
                    await self.start_pairing()
                    return
            self.mark_connected()
        except (CannotConnect, ConnectionClosed, InvalidAuth, OSError, TimeoutError):
            self.connection_failed()

    async def start_pairing(self):
        await self.remote.async_start_pairing()
        self.set_status("Enter the code shown on the TV.")
        self.pairing.set_visible(True)
        self.code.set_text("")
        self.code.grab_focus()

    def submit_code(self, _widget):
        code = self.code.get_text().strip().upper()
        if not re.fullmatch(r"[0-9A-F]{6}", code):
            self.set_status("Enter the six characters shown on the TV.")
            return
        self.pairing.set_sensitive(False)
        self.task = asyncio.create_task(self.finish_pairing(code))

    async def finish_pairing(self, code):
        try:
            async with asyncio.timeout(8):
                await self.remote.async_finish_pairing(code)
                await self.remote.async_connect()
        except InvalidAuth:
            self.set_status("Check the code and try again.")
            self.code.select_region(0, -1)
        except (CannotConnect, ConnectionClosed, OSError, TimeoutError):
            self.connection_failed()
        else:
            self.pairing.set_visible(False)
            self.mark_connected()
        finally:
            self.pairing.set_sensitive(True)

    def mark_connected(self):
        self.set_status("Connected", connected=True)
        self.remote.add_is_available_updated_callback(self.connection_changed)
        self.remote.keep_reconnecting(
            lambda: self.set_status("Pair with the TV again.", retry=True)
        )

    def connection_changed(self, available):
        if available:
            self.set_status("Connected", connected=True)
        else:
            self.set_status("Connection lost. Reconnecting…", retry=True)

    def connection_failed(self):
        if self.remote:
            self.remote.disconnect()
        self.pairing.set_visible(False)
        self.set_status("Turn on the TV and check the network.", retry=True)

    def send(self, command):
        if self.controls.get_sensitive():
            try:
                self.remote.send_key_command(KEYS[command])
            except ConnectionClosed:
                self.connection_changed(False)

    def send_text(self, _widget):
        text = self.text_entry.get_text()
        if not text or not self.controls.get_sensitive():
            return
        try:
            self.remote.send_text(text)
        except ConnectionClosed:
            self.connection_changed(False)
        else:
            self.text_entry.set_text("")

    def disconnect(self):
        if self.task and not self.task.done():
            self.task.cancel()
        if self.remote:
            self.remote.disconnect()


class RemoteApp(Adw.Application):
    def __init__(self, host, name=None):
        super().__init__(application_id="local.androidtv.Remote")
        self.host = host
        self.name = name
        self.window = None

    def do_activate(self):
        if self.window is None:
            self.window = RemoteWindow(self, self.host, self.name)
            self.window.present()
            self.window.connect_to_tv()
        else:
            self.window.present()

    def do_shutdown(self):
        if self.window:
            self.window.disconnect()
        Adw.Application.do_shutdown(self)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="TV IP address or network name")
    parser.add_argument("--name", help="TV name to display in the window")
    args = parser.parse_args()
    os.umask(0o077)
    asyncio.set_event_loop_policy(GLibEventLoopPolicy())
    return RemoteApp(args.host, args.name).run([])


if __name__ == "__main__":
    raise SystemExit(main())
