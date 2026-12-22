# 検証状況と公開前チェック

## 実機で確認済みの成果

対象: Windows 11 / WSL2 Ubuntu 26.04 LTS、playerctl 2.4.1、Windows PowerShell 5.1。
以下は0.1.0を基に個別の互換性・画像取得・画像変換修正を適用した実験結果で、現バージョンの実機再検証とは区別します。

- MPRISプレイヤーの認識、曲名・アーティスト・アルバム・再生状態の取得。
- Windows側の曲切り替え、一時停止、再開の反映。
- AVBでの楽曲情報取得、OBSの表示と強調動作。
- Apple Music（ブラウザ版）の画像更新、AVB音声との完全分離、録画同期。体感上の目立った遅延なし。
- YouTube Music、Spotify、Amazon Music（すべてブラウザ版）のアルバムアート表示。
- Windows標準メディアプレーヤーの楽曲情報取得（画像は未解決）。
- djayでは再生状態が取得できたものの楽曲情報は未取得。

## 0.2.0-rc1の準備検証

- Pythonコードの構文チェック。
- Bash起動・導入スクリプトの構文チェック。
- Pythonのオフライン模擬テスト15件（正常・不正画像、BMP変換、寸法・サイズ制限、楽曲情報、状態、通知、画像遅延、画像更新、キャッシュ、互換性モード）。
- 検証環境ではソケット生成が許可されず、D-Bus実通信を検証できていません。
- Windows PowerShell/WinRTはLinuxの準備環境で実行できないため、この組み合わせは実機で検証します。

## 実機チェック（統合版）

1. 旧版を停止し、独立したフォルダーへZIPを展開。
2. `./install.sh` と `./start.sh` を実行（旧版は変更しない）。
3. 別ターミナルで `playerctl --list-all`、`playerctl --player=windows_media status`、`playerctl --player=windows_media metadata` を確認。
4. Apple Musicで異なるアルバムの曲へ切り替え、画像とメタデータ更新・一時停止・再開を確認。
5. 既存のAVB・OBS構成で楽曲情報、画像、読み上げとの音声分離を確認。
6. Ctrl+Cで終了し、`playerctl --list-all` から `windows_media` が消えることを確認。
7. WSLを終了・再起動し、`./start.sh` で同じ構成が再現できることを確認。

公開前には、この統合版での実機結果と、MITライセンスの著作権者表記・公開リポジトリ名を確認します。既知の制約もREADMEに明記します。
