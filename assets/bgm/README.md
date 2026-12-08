# BGM

ここにある音源が動画に焼き込まれます。複数あると日替わりで切り替わります。

## 今使っている曲（Pixabay Content License・帰属表示不要・商用可）

すべて Pixabay で「コンテンツID登録済み」の表示が**無い**曲だけを選んでいます
（登録済みの曲は YouTube で著作権の申し立てを受けることがあるため）。

| ファイル | 曲名 | 作者 | 元ページ |
|---|---|---|---|
| emotional-piano.mp3.enc | 190923 - sad scene piano music / cinematic | WELC0MEИ0 | https://pixabay.com/music/-143431/ |
| warm-strings.mp3.enc | 0521_1 - Morning Evening Piano & Strings Music Cinematic | WELC0MEИ0 | https://pixabay.com/music/-144638/ |
| suspense.mp3.enc | Sole Observer V3 | UNCUT_GRAIN_STUDIO | Pixabay |
| inspiring.mp3.enc | Inspiring Piano Cinematic Trailer | Kulakovka | Pixabay |

冒頭の無音を詰め、60秒に切り、ラウドネスを -16 LUFS にそろえてあります。

## なぜ暗号化しているか

Pixabay の規約では、音源を**動画に使うのは自由**ですが、**音源ファイル単体での再配布は禁止**です。
このリポジトリは公開なので、`TOKEN_KEY` で暗号化した `.mp3.enc` だけをコミットし、
GitHub Actions の中で復号してから使っています（復号した `.mp3` は `.gitignore` 済み）。

## 曲を足す・差し替える

1. 好きな曲（**コンテンツID登録済みでないもの**）の mp3 をこのフォルダに置く
2. Claude に「BGM を追加して」と頼む（音量の調整と暗号化をします）

`placeholder-ambient.mp3` は ffmpeg で合成した自作の仮音源です。
本物の曲が1曲でもあれば使われません。
