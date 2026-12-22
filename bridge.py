#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Windows Media Bridge: read-only GSMTC -> MPRIS metadata for WSL2."""
import argparse
import base64
import hashlib
import json
from io import BytesIO
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from gi.repository import Gio, GLib
from PIL import Image

VERSION = "0.2.0-rc1"
MAX_ARTWORK_BYTES = 4 * 1024 * 1024
MAX_ARTWORK_PIXELS = 4096 * 4096
MAX_ARTWORK_DIMENSION = 1024
BUS_NAME = "org.mpris.MediaPlayer2.windows_media"
OBJECT_PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"

ROOT_PROPERTIES = {
    "Identity": ("s", "Windows Media Bridge"),
    "DesktopEntry": ("s", ""),
    "CanQuit": ("b", False),
    "CanRaise": ("b", False),
    "HasTrackList": ("b", False),
    "SupportedUriSchemes": ("as", []),
    "SupportedMimeTypes": ("as", []),
}
PLAYER_PROPERTIES = {
    "PlaybackStatus": ("s", "Stopped"),
    "LoopStatus": ("s", "None"),
    "Rate": ("d", 1.0),
    "Shuffle": ("b", False),
    "Metadata": ("a{sv}", {"mpris:trackid": GLib.Variant("o", NO_TRACK)}),
    "Volume": ("d", 1.0),
    "Position": ("x", 0),
    "MinimumRate": ("d", 1.0),
    "MaximumRate": ("d", 1.0),
    "CanGoNext": ("b", False),
    "CanGoPrevious": ("b", False),
    "CanPlay": ("b", False),
    "CanPause": ("b", False),
    "CanSeek": ("b", False),
    "CanControl": ("b", False),
}


def interface_xml(name, props, methods, readwrite=()):
    properties = "".join(
        f'<property name="{p}" type="{signature}" access="{"readwrite" if p in readwrite else "read"}"/>'
        for p, (signature, _) in props.items()
    )
    calls = "".join(
        f'<method name="{method}">{args}</method>'
        for method, args in methods
    )
    return f'<interface name="{name}">{properties}{calls}</interface>'


INTROSPECTION = (
    "<node>"
    + interface_xml(ROOT, ROOT_PROPERTIES, [("Raise", ""), ("Quit", "")])
    + interface_xml(
        PLAYER,
        PLAYER_PROPERTIES,
        [(m, "") for m in ("Next", "Previous", "Pause", "PlayPause", "Stop", "Play")]
        + [
            ("Seek", '<arg name="Offset" type="x" direction="in"/>'),
            ("SetPosition", '<arg name="TrackId" type="o" direction="in"/><arg name="Position" type="x" direction="in"/>'),
            ("OpenUri", '<arg name="Uri" type="s" direction="in"/>'),
        ],
        ("LoopStatus", "Rate", "Shuffle", "Volume"),
    )
    + "</node>"
)


def artwork_extension(data):
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    return None


def prepare_artwork(encoded):
    """Keep known formats; normalize other decodable images to bounded PNG."""
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_ARTWORK_BYTES + 2) // 3):
        raise ValueError("Artwork exceeds the encoded size limit or is not text")
    data = base64.b64decode(encoded, validate=True)
    if not 0 < len(data) <= MAX_ARTWORK_BYTES:
        raise ValueError("Artwork is empty or exceeds 4 MiB")
    extension = artwork_extension(data)
    if extension:
        return data, extension

    print(f"[Artwork] received {len(data)} bytes; header={data[:16].hex()}", flush=True)
    try:
        with Image.open(BytesIO(data)) as image:
            if image.width * image.height > MAX_ARTWORK_PIXELS:
                raise ValueError("Artwork dimensions exceed limit")
            original_format = image.format
            image.thumbnail((MAX_ARTWORK_DIMENSION, MAX_ARTWORK_DIMENSION))
            output = BytesIO()
            image.convert("RGB").save(output, format="PNG")
            data = output.getvalue()
    except Image.DecompressionBombError as exc:
        raise ValueError("Artwork dimensions exceed limit") from exc
    if not 0 < len(data) <= MAX_ARTWORK_BYTES:
        raise ValueError("Converted artwork exceeds 4 MiB")
    print(f"[Artwork] {original_format} converted to PNG", flush=True)
    return data, ".png"


def player_properties(strict_mpris=False):
    props = dict(PLAYER_PROPERTIES)
    # playerctl 2.4.1 requires both flags to read metadata in the tested environment.
    # No playback control is implemented; strict mode advertises the real abilities.
    if not strict_mpris:
        props["CanControl"] = ("b", True)
        props["CanPlay"] = ("b", True)
    return props


class Bridge:
    def __init__(self, loop, artwork_dir, strict_mpris=False):
        self.loop = loop
        self.artwork_dir = Path(artwork_dir)
        self.track = None
        self.art_url = ""
        self.last_printed = None
        self.last_error = None
        self.last_update = time.monotonic()
        self.root = dict(ROOT_PROPERTIES)
        self.player = player_properties(strict_mpris)
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.node = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION)
        self.registrations = [
            self.conn.register_object(
                OBJECT_PATH,
                interface,
                self.call_method,
                self.get_property,
                self.set_property,
            )
            for interface in self.node.interfaces
        ]
        reply = self.conn.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus",
            "org.freedesktop.DBus", "RequestName",
            GLib.Variant("(su)", (BUS_NAME, 4)),
            GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 5000, None,
        )
        if reply.unpack()[0] != 1:
            raise RuntimeError(f"{BUS_NAME} is already owned; stop the other bridge first.")

    def get_property(self, connection, sender, path, interface, name):
        props = self.root if interface == ROOT else self.player
        signature, value = props[name]
        return GLib.Variant(signature, value)

    def set_property(self, *args):
        return False  # Read-only bridge.

    def call_method(self, connection, sender, path, interface, name, parameters, invocation):
        invocation.return_dbus_error(
            "org.freedesktop.DBus.Error.NotSupported",
            "This bridge exposes metadata only; control playback in Windows.",
        )

    def update(self, record, received=True):
        if received:
            self.last_update = time.monotonic()
        app, title, artist, album = (
            str(record.get(key) or "") for key in ("app", "title", "artist", "album")
        )
        status = str(record.get("status") or "Stopped")
        if status not in {"Playing", "Paused", "Stopped"} or not title:
            status = "Stopped"

        track = (app, title, artist, album) if title else None
        if track != self.track:
            self.track, self.art_url = track, ""
        if track and record.get("artwork"):
            try:
                data, extension = prepare_artwork(record["artwork"])
                digest = hashlib.sha256(data).hexdigest()
                path = self.artwork_dir / (digest + extension)
                path.write_bytes(data)
                self.art_url = path.as_uri()
                previous = sorted(self.artwork_dir.iterdir(), key=lambda p: p.stat().st_mtime)
                for old in previous[:-16]:
                    if old != path:
                        old.unlink(missing_ok=True)
            except (ValueError, OSError) as exc:
                print(f"[Artwork] {exc}", flush=True)

        metadata = {"mpris:trackid": GLib.Variant("o", NO_TRACK)}
        if track:
            digest = hashlib.sha256(json.dumps(track, ensure_ascii=False).encode("utf-8")).hexdigest()
            metadata = {
                "mpris:trackid": GLib.Variant("o", "/org/mpris/MediaPlayer2/track/" + digest),
                "xesam:title": GLib.Variant("s", title),
                "xesam:artist": GLib.Variant("as", [artist] if artist else []),
                "xesam:album": GLib.Variant("s", album),
            }
            if self.art_url:
                metadata["mpris:artUrl"] = GLib.Variant("s", self.art_url)

        changed = {}
        for prop, signature, value in [
            ("PlaybackStatus", "s", status), ("Metadata", "a{sv}", metadata)
        ]:
            new = GLib.Variant(signature, value)
            old_sig, old_value = self.player[prop]
            if new != GLib.Variant(old_sig, old_value):
                self.player[prop] = (signature, value)
                changed[prop] = new

        if changed:
            self.conn.emit_signal(
                None, OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                GLib.Variant("(sa{sv}as)", (PLAYER, changed, [])),
            )

        log_state = (app, status, title, artist, album, bool(self.art_url))
        if log_state != self.last_printed:
            print(f"[{status}] {app} | {artist} - {title} | {album} | artwork={bool(self.art_url)}", flush=True)
            self.last_printed = log_state

        error = record.get("error") or record.get("art_error")
        if error and error != self.last_error:
            print(f"[Windows API] {error}", flush=True)
        self.last_error = error
        return GLib.SOURCE_REMOVE

    def watchdog(self):
        if time.monotonic() - self.last_update > 20 and self.track is not None:
            self.update({}, received=False)
            print("[Bridge] No fresh Windows data; cleared stale metadata.", flush=True)
        return GLib.SOURCE_CONTINUE


def windows_worker(bridge, stop, process_holder):
    exe = shutil.which("powershell.exe")
    if not exe:
        print("[Error] powershell.exe not found. Run in WSL with Windows interoperability enabled.", flush=True)
        GLib.idle_add(bridge.loop.quit)
        return
    script = Path(__file__).with_name("windows_media.ps1").read_text(encoding="utf-8")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        process = subprocess.Popen(
            [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=None,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        process_holder.append(process)
        if stop.is_set():
            process.terminate()
            return
        for line in process.stdout:
            if stop.is_set():
                break
            try:
                record = json.loads(line.strip().lstrip("\ufeff"))
                if isinstance(record, dict):
                    GLib.idle_add(bridge.update, record)
            except json.JSONDecodeError:
                if line.strip():
                    print("[Windows output] " + line.strip()[:500], flush=True)
        if not stop.is_set():
            code = process.wait()
            print(f"[Bridge] Windows reader exited (code={code}).", flush=True)
    except OSError as exc:
        print(f"[Error] {exc}", flush=True)
    finally:
        if not stop.is_set():
            GLib.idle_add(bridge.update, {})
            GLib.idle_add(bridge.loop.quit)


def demo(bridge):
    # Static original test metadata; no audio generation or playback.
    for i, title in enumerate(("Demo A", "Demo B", "Demo B")):
        record = {
            "app": "demo", "status": "Paused" if i == 2 else "Playing",
            "title": title, "artist": "Test Artist", "album": "Test Album",
        }
        if i == 0:
            record["artwork"] = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR0cAAAAASUVORK5CYII="
        GLib.timeout_add(i * 3000 + 1, bridge.update, record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--demo", action="store_true", help="Test MPRIS without Windows")
    parser.add_argument("--strict-mpris", action="store_true", help="Advertise only real read-only capabilities; may prevent playerctl metadata access")
    args = parser.parse_args()
    loop = GLib.MainLoop()
    stop = threading.Event()
    process_holder = []
    with tempfile.TemporaryDirectory(prefix="avb-winmedia-") as artwork_dir:
        bridge = Bridge(loop, artwork_dir, strict_mpris=args.strict_mpris)
        print(f"Windows Media Bridge {VERSION}", flush=True)
        print("MPRIS player: windows_media (read-only)", flush=True)
        if not args.strict_mpris:
            print("[Compatibility] CanControl/CanPlay advertised for playerctl; playback commands are not supported.", flush=True)
        print("Press Ctrl+C to stop.", flush=True)
        GLib.timeout_add_seconds(2, bridge.watchdog)
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), GLib.SOURCE_REMOVE)[1])
        if args.demo:
            demo(bridge)
        else:
            threading.Thread(
                target=windows_worker, daemon=True,
                args=(bridge, stop, process_holder),
            ).start()
        try:
            loop.run()
        finally:
            stop.set()
            for process in process_holder:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
    print("Bridge stopped.", flush=True)


if __name__ == "__main__":
    main()
