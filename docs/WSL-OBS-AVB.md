# WSL2上のAivisVoiceBridgeとWindows版OBSの連携

これは独立したWindows Media Bridgeの応用例です。音声合成エンジン等の導入は、このブリッジの必須要件ではありません。

## 実験構成

- Windows 11
- WSL2 / Ubuntu 26.04 LTS
- Docker Engine + NVIDIA Container Toolkit（音声合成エンジン用）
- AivisSpeech Engine、VOICEVOX Engine
- WSL版[AivisVoiceBridge](https://github.com/tobiishundei/AivisVoiceBridge)
- Windows版OBS Studio
- Windows側ブラウザで音楽を再生
- Windows Media Bridgeで楽曲情報のみをWSL側に連携

WSL2の導入、GPU認識、音声合成エンジン、AVBのセットアップは各プロジェクトの手順を参照してください。ブリッジはAVBと独立しており、GPUやDockerを使用しません。

## 音声分離

Windows側の音楽を、OBSのアプリケーション音声キャプチャで取得します。WSL側AVBの読み上げ音声は別の音声ソースとしてキャプチャします。

実機ではWSLgのGUIアプリ xeyes を起動しておくと、Windows版OBSに `[msrdc.exe]:xeyes(Ubuntu-26.04)` が表示され、WSL側音声を取り込めました。xeyes終了時に取り込みが停止しました。すべてのWSLg音声が同じ経路に入るため、他のWSLアプリでも音を鳴らす場合はAVB音声に混ざります。環境によってOBSでの表示名・認識方法は異なる場合があります。

ブラウザの別タブや同一プロセスの別音声も収録される可能性があるため、音楽再生には専用のブラウザまたは他の音を出さないブラウザ環境を推奨します。デスクトップ音声との二重取り込みにも注意してください。

## 楽曲情報

1. Windowsのブラウザで対応音楽サービスを再生。
2. Ubuntu内でWindows Media Bridgeを起動。
3. `playerctl --player=windows_media metadata` で情報を確認。
4. AVBの楽曲情報設定から `windows_media` を選択。
5. OBSに既存のAVB楽曲情報ブラウザソースを追加。必要に応じてアルバムアート設定を有効化。
6. テスト録画で音声分離、表示更新、画像更新と同期を確認。

WSL内VLCの音声をFFmpeg経由でWindows版OBSへ転送する方式では、実験中に表示との時間差が問題になりました。Windows側で楽曲音声を直接再生し、メタデータだけ連携する構成では、ブラウザ版Apple Musicで実用上問題のない同期が確認できました。

## 起動順

音声合成エンジン・AVB・Windows Media Bridgeを必要に応じてWSL側で起動し、Windows側の音楽サービスとOBSを使用します。GUIアプリがWSLgの音声取得に必要な場合は、配信中も起動したままにしてください。ブリッジは再起動後に手動起動します。

本構成は実機での動作確認例であり、AVBのWindowsネイティブ版やすべてのWindows環境を保証するものではありません。
