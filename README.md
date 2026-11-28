# Android TV Remote

Control a Google TV or Android TV from a Linux laptop. The desktop window has a directional pad, OK, Back, Home, playback, and volume controls. A terminal remote is also available.

Both interfaces use the [androidtvremote2](https://github.com/tronikos/androidtvremote2) library and the TV's Android TV Remote Service. Connect the laptop and TV to the same local network.

## Setup

The desktop app uses GTK 4, Libadwaita, and the system Python bindings for GTK. This setup was tested on Ubuntu 25.10 with Python 3.13. Use a system with PyGObject 3.50 or later and Libadwaita 1.4 or later.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). On Ubuntu, install the desktop packages:

```sh
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
git clone https://github.com/musel25/android-tv-remote.git
cd android-tv-remote
uv venv --system-site-packages --python /usr/bin/python3
uv sync --locked
```

Get the TV's IP address from its network settings. Start the desktop app with that address:

```sh
uv run --locked python remote_ui.py TV_IP_ADDRESS
```

Enter the pairing code shown on the TV. Later sessions use the saved pairing. The certificate and private key live in `${XDG_DATA_HOME:-$HOME/.local/share}/android-tv-remote/`.

The optional `--name` flag sets the TV name shown in the window. The arrow keys move the selection on the TV. Escape sends Back.

To use the terminal remote:

```sh
uv run --locked python remote.py TV_IP_ADDRESS
```

## If the TV does not connect

Check that the TV has Android TV Remote Service and that both devices use the same local network. If the TV address changed, start the app with its new address. If the TV requests a pairing code again, enter the new code shown on its screen.
