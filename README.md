# Windows Media Bridge

Windows上の音楽アプリ・ブラウザが提供する楽曲情報を、WSL2内のLinuxアプリへ橋渡しするツールです。

Windowsのメディアセッション情報（GSMTC）を読み取り、LinuxのMPRISプレイヤー `windows_media` として公開します。曲名・アーティスト・アルバム・再生状態・アルバムアートを、playerctlなどから取得できます。

[English README](README.en.md) | [変更履歴](CHANGELOG.md) | [検証状況](docs/VALIDATION.md)

## 特徴

- Windows側で楽曲を再生したまま、WSL2内のMPRIS対応アプリで情報を利用できます。
- 音声は転送しません。配信時にはWindows版OBSで音楽アプリの音声を直接取り込めます。
- Windows PowerShell 5.1とWSLの相互運用を利用します。Windows側に追加の常駐アプリをインストールする必要はありません。
- 外部サーバー、HTTP待受ポート、APIキーは不要です。
- AivisVoiceBridgeでの実験から生まれた独立ツールです。AVBの実装・設定には依存しません。

## 動作環境

- Windows 11 / WSL2（実機検証: Ubuntu 26.04 LTS）
- Windows PowerShell 5.1と、WSLからWindows実行ファイルを起動できる環境
- Linux側のPython 3、PyGObject（Gio/GLib）、Pillow、playerctl
- 利用先アプリと同じLinuxユーザー・D-Busセッション
- WindowsのGSMTCにメディア情報を公開する音楽アプリ

GPU、Docker、音声合成エンジン、OBS、AVBはいずれも本ツール自体の依存関係ではありません。

## インストール

WSL2のUbuntuターミナルから、このリポジトリを取得します。

```bash
git clone https://github.com/tobiishundei/windows-media-bridge.git
cd windows-media-bridge
```

GitHub Releasesのソースアーカイブを展開して利用することもできます。

```bash
chmod +x install.sh start.sh
./install.sh
```

必要なUbuntuパッケージがない場合、インストーラーはapt-getで導入します。Windowsアプリ・サービス、AVB、システムの設定ファイルは変更しません。

手動で依存関係を導入する場合:

```bash
sudo apt update
sudo apt install python3-gi python3-pil playerctl
```

通常ユーザーで起動します（sudoは不要です）。

```bash
./start.sh
```

Windows側で楽曲を再生し、別のUbuntuターミナルで確認します。

```bash
playerctl --list-all
playerctl --player=windows_media status
playerctl --player=windows_media metadata
playerctl --player=windows_media metadata --format '{{artist}} - {{title}}'
```

アルバムアートが提供されている場合、メタデータに `mpris:artUrl` が表示されます。

終了はブリッジを起動したターミナルで Ctrl+C。特別なアンインストール処理は必要ありません。不要になった場合は停止後に展開フォルダーを削除してください。共有のUbuntuパッケージを自動削除することはありません。

## 検証済み音楽サービス

次の結果は、実験版に互換性・画像取得・画像変換の修正を適用した実機での報告です。統合候補v0.2.0-rc1でも楽曲・画像取得、曲切り替え、AVB／OBS連携、終了・再起動、WSL2再起動後の動作を確認済みです。

| サービス／アプリ | 楽曲情報 | アルバムアート |
| --- | --- | --- |
| Apple Music（Windows版ブラウザ） | 成功 | 成功 |
| YouTube Music（Windows版ブラウザ） | 成功 | 成功 |
| Spotify（Windows版ブラウザ） | 成功 | 成功 |
| Amazon Music（Windows版ブラウザ） | 成功 | 成功 |
| Windows標準メディアプレーヤー | 成功 | 未解決 |
| djay | 再生状態のみ取得 | 未確認 |

ブラウザ版Apple Musicでは、AVB／Windows版OBSとの楽曲表示・画像切り替え・音声分離・テスト録画同期も確認しました。音楽アプリの設定・バージョンなどによって結果は異なる可能性があります。

## 既知の制約

- **読み取り専用**です。再生・停止・曲送りなどのMPRIS操作はサポートしません。操作はWindows側で行ってください。
- 既定では、実機で使われたplayerctl 2.4.1との互換性のために `CanControl` と `CanPlay` を true として公開します。しかし再生制御メソッドは実装していません。実際の操作能力とは異なるため、完全なMPRISプレイヤーとしての準拠を保証しません。
- 実際の読み取り専用能力だけを公開したい場合は `./start.sh --strict-mpris` を利用できます。実機ではこの設定に相当する状態でplayerctlのメタデータ読み取りが失敗しました。
- Windowsの現在のGSMTCセッションを1つだけ利用します。複数の音楽アプリやブラウザタブを使用すると、取得対象が切り替わることがあります。
- Windows APIから音楽情報や画像が提供されない場合は取得できません。ローカル音楽ファイルの独自解析や外部検索で補完する機能はありません。
- 更新間隔は約750ミリ秒にWindows APIの処理時間が加わります。利用先アプリの更新間隔も影響します。
- JPEG・PNG・GIF・WebPはそのまま公開します。その他のPillowで読み取れる画像形式はPNGに変換します（最大1024×1024ピクセル、画像データは4 MiB以下）。Windows標準メディアプレーヤーの画像形式は未特定です。
- 画像はWSL内の一時ディレクトリに保存し、最大16ファイルを保持します。正常終了時に削除されます。
- 楽曲名などはターミナルに記録されます。ログを共有する際は内容をご確認ください。
- v0.2.0は初回正式公開版です。ただし動作環境やアプリの互換性には制約があります。自動起動やWindowsの音声制御機能はありません。

## トラブルシューティング

```bash
command -v powershell.exe
powershell.exe -NoProfile -Command '$PSVersionTable.PSVersion.ToString()'
playerctl --list-all
playerctl --player=windows_media metadata
```

ブリッジと利用先アプリを同じLinuxユーザー・D-Busセッションで起動してください。既に旧版のブリッジが起動中ならCtrl+Cで停止してから新版を起動します。

Windows APIを使わない診断モード:

```bash
./start.sh --demo
```

通常モードと同時起動することはできません。デモは実際の音楽を再生しません。

自動テスト（Windows API・D-Bus実通信なし）:

```bash
/usr/bin/python3 -m unittest discover -s tests -v
```

## 関連ガイド

- [AivisVoiceBridge・Windows版OBSとの連携](docs/WSL-OBS-AVB.md)
- [実機検証結果](docs/VALIDATION.md)

## 参考資料

- [Microsoft GSMTC API](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager)
- [WSLとWindowsの相互運用](https://learn.microsoft.com/en-us/windows/wsl/interop)
- [MPRIS仕様](https://specifications.freedesktop.org/mpris-spec/latest/)
- [playerctl](https://github.com/altdesktop/playerctl)

## ライセンス

[MIT License](LICENSE)。
