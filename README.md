# 映画リール 自動投稿

CSV に映画を書いておくだけで、縦型リール（1080×1920 / H.264+AAC）を自動生成して
Instagram に自動投稿します。

| 曜日 | 内容 | 実行時刻 |
|---|---|---|
| 月・水・金 | 1本紹介（フック → ポスター → あらすじ → ひとこと → CTA） 約20秒 | 19:00 JST |
| 土 | 5選まとめ（イントロ → 5作品 → CTA） 約35秒 | 20:00 JST |

画像とメタデータは **TMDB API** から取得します。映画本編や予告編の映像は使いません。

---

## 1. 日々の運用（セットアップ後）

やることは CSV に行を足すだけです。

**平日用 → [`data/queue.csv`](data/queue.csv)**

```csv
title,tmdb_id,comment,posted_at,post_id
ショーシャンクの空に,,"ラスト10分のために全部ある。",,
```

- `title` … 映画名（日本語でOK）。TMDB を自動検索します
- `tmdb_id` … 同名作品が複数ある場合だけ、TMDB のURLの数字を入れて確定させる
- `comment` … あなたのひとこと。映像とキャプションの両方に入ります
- `posted_at` / `post_id` … 投稿後に自動で埋まります。**手で触らないでください**

上から順に、未投稿（`posted_at` が空）の行が1件ずつ消化されます。

**土曜用 → [`data/saturday.csv`](data/saturday.csv)**

5行で1セット。`batch` が同じ行がひとつの投稿になり、`theme` は先頭行にだけ書けばOKです。

```csv
batch,theme,rank,title,tmdb_id,comment,posted_at,post_id
2026-w1,泣きたい夜に観る映画,1,グリーンブック,,"車内の会話だけで人生が変わる",,
2026-w1,,2,リトル・ミス・サンシャイン,,"家族全員ポンコツなのが最高",,
```

キューが減ると投稿ログに警告が出ます（平日3件以下 / 土曜1バッチ以下）。

---

## 2. セットアップ

### 2-1. Instagram をプロアカウントにして Facebook ページと連携

API 投稿は **プロアカウント（ビジネス or クリエイター）** でないと使えません。

> **なぜ Facebook ページが要るのか / 要らない選択肢について**
>
> Instagram の投稿 API には2つのルートがあります。
>
> | | Facebook Login（**この手順**） | Instagram Login |
> |---|---|---|
> | Facebook アカウント・ページ | 必要 | 不要 |
> | トークンの寿命 | **無期限**（システムユーザートークン） | 60日（要リフレッシュ） |
> | 追加で必要な仕組み | なし | 60日ごとの自動更新＋Secret 書き換え用の PAT |
>
> 無人で回し続ける前提なら、**トークンが無期限になる Facebook Login** を採用しています。
> Facebook ページは API 権限の受け皿として一度作るだけで、以後は運用に登場しません。
> Facebook アカウントを持ちたくない場合は Instagram Login でも構築できますが、
> `src/publish.py` の接続先変更とトークン自動更新の追加が必要になります。

1. Instagram アプリ → 設定 → **アカウントの種類とツール** → プロアカウントに切り替える
2. Facebook ページを1つ作る（[facebook.com/pages/create](https://www.facebook.com/pages/create)）
3. Instagram アプリ → 設定 → **ページをリンク** で、そのページと連携する

### 2-2. Meta アプリを作ってトークンを取る

1. [developers.facebook.com/apps](https://developers.facebook.com/apps) → **アプリを作成** → タイプは「ビジネス」
2. 製品から **Instagram** を追加 → 「API setup with Facebook login」
3. [Graph API エクスプローラ](https://developers.facebook.com/tools/explorer/) を開き、
   作成したアプリを選択して、次の権限にチェック → **アクセストークンを生成**
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
   - `business_management`
4. 同じ画面で `me/accounts` を実行 → 自分のページの `id` を控える
5. `{ページID}?fields=instagram_business_account` を実行
   → 出てきた `id` が **`IG_USER_ID`** です

**トークンは「システムユーザートークン」を強く推奨します（無期限）**

[Meta ビジネス設定](https://business.facebook.com/settings) → ユーザー → **システムユーザー** →
追加（管理者）→ **アセットを割り当て**（対象のページ／Instagram アカウント、権限は「フル管理」）→
**新しいトークンを生成** → 上と同じ権限を選択 → 有効期限「無期限」。
これが **`IG_ACCESS_TOKEN`** です。

> エクスプローラで出るトークンは1〜2時間で切れます。
> [アクセストークンデバッガ](https://developers.facebook.com/tools/debug/accesstoken/) の
> 「Extend Access Token」で60日には延ばせますが、2か月ごとの張り替えが必要になります。

> **アプリレビューは不要です。** 自分のアカウントに投稿するだけなら、あなたがそのアプリの
> 管理者／開発者である限り開発モードのままで動きます。

### 2-3. TMDB の API キー

[themoviedb.org](https://www.themoviedb.org/) に登録 → 設定 → API → **API Key (v3 auth)** を発行（無料）。
これが **`TMDB_API_KEY`** です。

### 2-4. GitHub リポジトリを用意する

```bash
cd movie-reels
git init && git add . && git commit -m "初期構築"
```

GitHub で **パブリックリポジトリ** を作り、push します。

> ⚠️ **リポジトリは public にしてください。** Instagram の API は
> 「インターネットから誰でも取得できる mp4 の URL」しか受け付けません。
> このワークフローは動画を GitHub Release に上げてその URL を渡す仕組みなので、
> private だと Instagram 側が動画を取得できず失敗します。
> 秘密情報（トークン類）は Secrets に入るのでリポジトリには含まれません。

### 2-5. Secrets を登録する

GitHub のリポジトリ → **Settings** → Secrets and variables → **Actions** → New repository secret

| 名前 | 中身 |
|---|---|
| `TMDB_API_KEY` | 2-3 で取得したキー |
| `IG_USER_ID` | 2-2 で取得した Instagram ビジネスアカウント ID |
| `IG_ACCESS_TOKEN` | 2-2 で取得したトークン |

### 2-6. BGM とハンドル名

- `assets/bgm/` に商用利用可の音源を置く（複数置くと日替わりで循環。→ [assets/bgm/README.md](assets/bgm/README.md)）
- `config.json` の `brand.handle` を自分のアカウント名に書き換える

> API 投稿では Instagram の「人気の音源」は付けられません（Meta の仕様）。
> 音は動画に焼き込む必要があるため、BGM ファイルを置くことを推奨します。

### 2-7. テスト実行

GitHub → **Actions** → `post-reel` → **Run workflow**

- まず `mode: weekday` / `dry_run: ✅` で実行 → 投稿せずに生成だけ。
  完了後 Artifacts から mp4 を落として中身を確認できます
- 問題なければ `dry_run` を外して本番実行

以降は月・水・金 19:00 / 土 20:00（JST）に自動で走ります。

---

## 3. ローカルで試す

```bash
winget install --id Gyan.FFmpeg -e
```

```bash
pip install -r requirements.txt
```

`.env.example` を `.env` にコピーして値を埋めてから:

```bash
python -m src.main check
```

キューを消費せず1本だけ作る:

```bash
python -m src.main preview --title "ブレードランナー2049" --comment "とにかく画。163分を浴びる映画。"
```

`out/` に mp4 とキャプション（.txt）が出ます。Windows なら `reel.bat` をダブルクリックでも使えます。

その他のコマンド:

| コマンド | 説明 |
|---|---|
| `python -m src.main build --mode weekday` | キューの先頭からリールを生成（まだ投稿しない） |
| `python -m src.main build --mode saturday` | 5選リールを生成 |
| `python -m src.main publish --video-url URL` | 直前に生成したものを投稿し、キューを消化 |
| `python -m src.main publish --dry-run` | 投稿せずキャプションだけ確認 |

---

## 4. 見た目を変える

すべて [`config.json`](config.json) です。

| キー | 効果 |
|---|---|
| `brand.accent` / `sub_accent` | バッジや強調文字の色 |
| `brand.series_label` / `series_label_sat` | 冒頭のバッジ文言 |
| `brand.outro_title` / `outro_sub` | 最後のCTA |
| `weekday.*_sec` / `saturday.*_sec` | 各シーンの秒数 |
| `caption.hashtags` / `hashtags_saturday` | ハッシュタグ |
| `video.fps` / `bitrate` / `crossfade` | 画質・カット間のクロスフェード |
| `video.bgm_volume` | BGMの音量（0.0〜1.0。既定 0.55） |
| `font.bold_path` | フォント指定（`assets/fonts/` に置けば自動検出） |

レイアウトそのものは [`src/reels.py`](src/reels.py) にまとまっています
（`build_single` が平日、`build_top5` が土曜）。

---

## 5. 制限と注意

- **投稿できるのは自分のプロアカウントのみ。** 他人のアカウントに出すにはアプリレビューが必要です
- **API のリール投稿は 24時間で 50件まで。** 週4本なら問題ありません
- **Instagram の音源ライブラリは使えません**（BGM は動画に焼き込む）
- **画像は TMDB のもの。** キャプション末尾に TMDB のクレジットを自動で入れています。
  映画本編・予告編の映像は使っていません
- **トークンが切れると投稿が止まります。** `token-check` ワークフローが毎週月曜に検査し、
  無効／残り14日未満なら Actions が失敗して通知が飛びます
- GitHub Actions の cron は混雑時に数分〜十数分遅れることがあります

---

## 6. うまくいかないとき

| 症状 | 原因と対処 |
|---|---|
| `動画URLが公開されていません` | リポジトリが private。public に変更する |
| `Graph API エラー ... code=190` | トークンが失効。2-2 の手順で取り直して Secret を更新 |
| `code=200` / 権限エラー | `instagram_content_publish` が付いていない。権限を付け直す |
| `動画の処理に失敗しました` | 尺・解像度・コーデックの不一致。`config.json` の `video` を既定値に戻す |
| 文字が □ になる | 日本語フォント未検出。`assets/fonts/` に Noto Sans JP を置く |
| `TMDB で見つかりませんでした` | CSV の `tmdb_id` に TMDB の URL の数字を直接入れる |
| キューが尽きた | `data/queue.csv` / `data/saturday.csv` に行を追加して push |

---

## 7. 構成

```
movie-reels/
├── config.json              見た目・尺・ハッシュタグの設定
├── data/queue.csv           平日キュー（あなたが編集する）
├── data/saturday.csv        土曜キュー（あなたが編集する）
├── assets/bgm/              BGM を置く
├── assets/fonts/            フォントを置く（任意）
├── src/
│   ├── main.py              CLI
│   ├── reels.py             リールの構成・レイアウト
│   ├── render.py            描画とエンコード（PIL → ffmpeg）
│   ├── tmdb.py              TMDB 取得・キャッシュ
│   ├── queue.py             CSV キューの読み書き
│   ├── caption.py           キャプション生成
│   ├── publish.py           Instagram Graph API
│   ├── textutil.py          日本語の折り返し・禁則
│   └── config.py            設定とフォント解決
└── .github/workflows/
    ├── post-reel.yml        月水金・土の自動投稿
    └── token-check.yml      トークン失効の見張り
```

---

このプロダクトは TMDB API を利用していますが、TMDB による承認・認定を受けたものではありません。
