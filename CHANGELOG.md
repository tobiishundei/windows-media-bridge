# Changelog

## 0.2.0 — first public release (2026-12-23)

- Separate project name: Windows Media Bridge.
- Consolidate the MPRIS compatibility settings tested with playerctl 2.4.1.
- Add explicitly opt-in `--strict-mpris` mode.
- Read Windows thumbnail streams by selecting the CLR AsStream method through reflection.
- Convert otherwise unsupported, decodable artwork to bounded PNG using Pillow.
- Add installation and launch helpers, version output, documentation, and offline unit tests.
- Retain read-only operation and local-only data handling.

The unified release candidate passed offline tests, a D-Bus/playerctl demo on native Ubuntu, and reported Windows 11 / WSL2 regression checks, including restart and AVB/OBS integration. Windows Media Player artwork remains unresolved.

## 0.1.0 — experimental AVB Windows Media Bridge

- Initial GSMTC-to-MPRIS metadata polling and artwork handling.
- Experimental integration with AivisVoiceBridge.
