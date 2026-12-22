# Windows Media Bridge

A read-only bridge from Windows media sessions (GSMTC) to an MPRIS player named `windows_media` inside WSL2. It exposes the current track, artist, album, playback status, and artwork to Linux applications such as playerctl.

This is an independent tool developed from an AivisVoiceBridge integration experiment. It does not depend on or modify AivisVoiceBridge, and it does not forward audio.

## Requirements and usage

The experiment used Windows 11, WSL2 Ubuntu 26.04 LTS, and Windows PowerShell 5.1 with Windows interoperability enabled. Use the same WSL user and D-Bus session as the consuming application.

Clone the repository in WSL2, or extract the GitHub release source archive:

```bash
git clone https://github.com/tobiishundei/windows-media-bridge.git
cd windows-media-bridge
```

Run the following in the project directory:

```bash
chmod +x install.sh start.sh
./install.sh
./start.sh
```

The installer checks or installs Ubuntu packages `python3-gi`, `python3-pil`, and `playerctl`. No Windows background service, network listener, or API key is required.

Play music in Windows and query from another WSL terminal:

```bash
playerctl --list-all
playerctl --player=windows_media status
playerctl --player=windows_media metadata
```

Stop with Ctrl+C. The process exposes the MPRIS name only while it is running.

## Experimental compatibility

Track information and artwork worked in browser-based Apple Music, YouTube Music, Spotify, and Amazon Music in the reported experiment. The Windows Media Player provided track metadata, but its artwork remains unresolved; djay only provided playback status in the reported test. Results may depend on application versions and settings.

The unified 0.2.0 release candidate passed the reported Windows/WSL regression checks, including metadata, artwork, playback status, AVB/OBS integration and restart. Version 0.2.0 retains the tested functional code.

## Limitations

- This is a **read-only metadata bridge**, not a fully compliant MPRIS media controller. All playback commands return NotSupported.
- Default compatibility mode advertises CanControl and CanPlay as true because the tested playerctl 2.4.1 otherwise refused metadata requests. This does not mean playback control is supported. Use `./start.sh --strict-mpris` to advertise the actual read-only capabilities; metadata access in playerctl may fail then.
- Only the current GSMTC session is used. Missing metadata or artwork is not supplemented by web searches.
- The polling interval is about 750 ms plus API processing time.
- Known JPEG, PNG, GIF, and WebP payloads are retained. Other recognizable formats are converted to PNG (up to 1024 x 1024 pixels). Image payloads are limited to 4 MiB. Artwork is saved in a temporary WSL directory and normally removed on exit.
- No audio is transmitted. For OBS Studio, capture Windows music audio directly and WSL audio separately.
- Version 0.2.0 is the first public release. Compatibility limitations still apply. The program may emit local logs containing media info; review logs before sharing.

## Diagnostics and tests

```bash
./start.sh --version
./start.sh --demo
/usr/bin/python3 -m unittest discover -s tests -v
```

The demo publishes simulated media metadata and plays no audio. Stop the live bridge before running the demo.

See the [Japanese README](README.md) and [validation notes](docs/VALIDATION.md) for detailed status.

## License

[MIT License](LICENSE).
