# SPDX-License-Identifier: MIT
"""Offline tests: no Windows or D-Bus connection required."""
import base64
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock

from PIL import Image
from gi.repository import GLib

import bridge


def encoded_image(format="PNG", size=(32, 24), color=(12, 34, 56)):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format=format)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def create_bridge(directory, strict_mpris=False):
    instance = bridge.Bridge.__new__(bridge.Bridge)
    instance.loop = Mock()
    instance.artwork_dir = Path(directory)
    instance.track = None
    instance.art_url = ""
    instance.last_printed = None
    instance.last_error = None
    instance.last_update = time.monotonic()
    instance.root = dict(bridge.ROOT_PROPERTIES)
    instance.player = bridge.player_properties(strict_mpris)
    instance.conn = Mock()
    return instance


def record(title="Title A", status="Playing", **extra):
    return {"app": "TestPlayer", "status": status, "title": title,
            "artist": "テスト演奏者", "album": "Album A", **extra}


class ArtworkTests(unittest.TestCase):
    def test_preserve_png(self):
        source = encoded_image("PNG")
        self.assertEqual(bridge.prepare_artwork(source), (base64.b64decode(source), ".png"))

    def test_preserve_jpeg(self):
        source = encoded_image("JPEG")
        self.assertEqual(bridge.prepare_artwork(source), (base64.b64decode(source), ".jpg"))

    def test_bmp_conversion(self):
        data, suffix = bridge.prepare_artwork(encoded_image("BMP"))
        self.assertEqual(suffix, ".png")
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (32, 24))
            self.assertEqual(image.getpixel((0, 0)), (12, 34, 56))

    def test_conversion_dimension_limit(self):
        data, suffix = bridge.prepare_artwork(encoded_image("BMP", (1500, 200)))
        self.assertEqual(suffix, ".png")
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.width, 1024)
            self.assertLessEqual(image.height, 200)

    def test_invalid_data(self):
        for value in ("", "not base64!", base64.b64encode(b"not an image").decode(), None):
            with self.subTest(value=value), self.assertRaises((ValueError, OSError)):
                bridge.prepare_artwork(value)

    def test_oversized_data(self):
        value = base64.b64encode(b"x" * (bridge.MAX_ARTWORK_BYTES + 1)).decode()
        with self.assertRaises(ValueError):
            bridge.prepare_artwork(value)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.instance = create_bridge(self.temp.name)
        self.log = StringIO()
        self.capture = redirect_stdout(self.log)
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)

    def metadata(self):
        return self.instance.get_property(None, None, None, bridge.PLAYER, "Metadata").unpack()

    def status(self):
        return self.instance.get_property(None, None, None, bridge.PLAYER, "PlaybackStatus").unpack()

    def test_metadata_and_variant_types(self):
        self.instance.update(record())
        self.assertEqual(self.status(), "Playing")
        self.assertEqual(self.metadata()["xesam:title"], "Title A")
        self.assertEqual(self.metadata()["xesam:artist"], ["テスト演奏者"])
        self.assertEqual(self.metadata()["xesam:album"], "Album A")
        self.assertTrue(self.metadata()["mpris:trackid"].startswith("/org/mpris/MediaPlayer2/track/"))

    def test_compatibility_and_strict_read_only(self):
        self.assertTrue(self.instance.player["CanControl"][1])
        self.assertTrue(self.instance.player["CanPlay"][1])
        strict = create_bridge(self.temp.name, strict_mpris=True)
        self.assertFalse(strict.player["CanControl"][1])
        self.assertFalse(strict.player["CanPlay"][1])
        self.assertFalse(strict.player["CanPause"][1])
        inv = Mock()
        self.instance.call_method(None, None, None, bridge.PLAYER, "Play", None, inv)
        inv.return_dbus_error.assert_called_once()
        self.assertFalse(self.instance.set_property())

    def test_properties_changed(self):
        self.instance.update(record())
        args = self.instance.conn.emit_signal.call_args.args
        self.assertEqual(args[1:4], (bridge.OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged"))
        payload = args[4]
        self.assertIsInstance(payload, GLib.Variant)
        self.assertEqual(payload.get_type_string(), "(sa{sv}as)")
        self.assertEqual(payload.unpack()[1]["PlaybackStatus"], "Playing")
        self.instance.conn.emit_signal.reset_mock()
        self.instance.update(record())
        self.instance.conn.emit_signal.assert_not_called()

    def test_artwork_retained_until_track_change(self):
        self.instance.update(record(artwork=encoded_image("BMP")))
        first = self.metadata()
        self.assertTrue(first["mpris:artUrl"].endswith(".png"))
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 1)
        self.instance.update(record(status="Paused"))
        self.assertEqual(self.status(), "Paused")
        self.assertEqual(self.metadata()["mpris:artUrl"], first["mpris:artUrl"])
        self.assertEqual(self.metadata()["mpris:trackid"], first["mpris:trackid"])
        self.instance.update(record(title="Title B"))
        self.assertNotIn("mpris:artUrl", self.metadata())
        self.assertNotEqual(self.metadata()["mpris:trackid"], first["mpris:trackid"])

    def test_late_artwork(self):
        self.instance.update(record())
        self.assertNotIn("mpris:artUrl", self.metadata())
        self.instance.update(record(artwork=encoded_image()))
        self.assertIn("mpris:artUrl", self.metadata())
        self.instance.update(record())
        self.assertIn("mpris:artUrl", self.metadata())

    def test_invalid_artwork_does_not_break_metadata(self):
        self.instance.update(record(artwork="invalid!"))
        self.assertEqual(self.metadata()["xesam:title"], "Title A")
        self.assertNotIn("mpris:artUrl", self.metadata())

    def test_stop_and_missing_title(self):
        self.instance.update(record(artwork=encoded_image()))
        self.instance.update({})
        self.assertEqual(self.status(), "Stopped")
        self.assertEqual(self.metadata(), {"mpris:trackid": bridge.NO_TRACK})
        self.instance.update(record(title="", status="Playing"))
        self.assertEqual(self.status(), "Stopped")

    def test_watchdog_clears_stale_metadata(self):
        self.instance.update(record())
        self.instance.last_update -= 21
        self.instance.watchdog()
        self.assertEqual(self.status(), "Stopped")
        self.assertNotIn("xesam:title", self.metadata())

    def test_private_cache_bounded(self):
        for i in range(20):
            self.instance.update(record(title=f"Track {i}", artwork=encoded_image(color=(i, 20, 30))))
        self.assertLessEqual(len(list(Path(self.temp.name).iterdir())), 16)


if __name__ == "__main__":
    unittest.main()
