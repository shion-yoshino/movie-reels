# フォント

ここに `.ttf` / `.otf` / `.ttc` を置くと **最優先で使われます**（アルファベット順の先頭）。
何も置かない場合は、OS の日本語フォントを自動で探します。

- Windows: 游ゴシック → メイリオ → MS ゴシック
- Linux (GitHub Actions): Noto Sans CJK
- macOS: ヒラギノ角ゴシック

太字と通常字で別ファイルを使いたい場合は、`config.json` の `font.bold_path` /
`font.regular_path` にパスを書いてください（このフォルダからの相対パスでも可）。

おすすめ: [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP) の Bold / Regular
