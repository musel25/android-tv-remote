"""Use a paired Android TV from this terminal."""

import argparse
import asyncio
import os
from pathlib import Path

from androidtvremote2 import AndroidTVRemote, InvalidAuth


KEYS = {
    "up": "DPAD_UP",
    "down": "DPAD_DOWN",
    "left": "DPAD_LEFT",
    "right": "DPAD_RIGHT",
    "ok": "DPAD_CENTER",
    "back": "BACK",
    "home": "HOME",
    "play": "MEDIA_PLAY_PAUSE",
    "+": "VOLUME_UP",
    "-": "VOLUME_DOWN",
    "mute": "VOLUME_MUTE",
}


def make_remote(host, *, enable_ime=False):
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    state = data_home / "android-tv-remote"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    return AndroidTVRemote(
        "Laptop Remote",
        str(state / "client-cert.pem"),
        str(state / "client-key.pem"),
        host,
        enable_ime=enable_ime,
    )


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="TV IP address or network name")
    args = parser.parse_args()
    remote = make_remote(args.host)

    async def pair():
        await remote.async_start_pairing()
        code = await asyncio.to_thread(input, "Enter the code on the TV: ")
        await remote.async_finish_pairing(code.strip().upper())

    if await remote.async_generate_cert_if_missing():
        await pair()
        await remote.async_connect()
    else:
        try:
            await remote.async_connect()
        except InvalidAuth:
            await pair()
            await remote.async_connect()

    print(f"Connected to {args.host}.")
    print("Commands: " + ", ".join(KEYS) + ", quit")
    remote.keep_reconnecting()
    try:
        while True:
            command = (await asyncio.to_thread(input, "tv> ")).strip().lower()
            if command == "quit":
                break
            key = KEYS.get(command)
            if key is None:
                print("Commands: " + ", ".join(KEYS) + ", quit")
                continue
            remote.send_key_command(key)
            print(f"Sent {command}.")
    finally:
        remote.disconnect()


if __name__ == "__main__":
    os.umask(0o077)
    asyncio.run(main())
