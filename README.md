# 映画リール 自動投稿

CSV に映画と自分のコメントを書いておくだけで、縦型リール（1080×1920 / H.264+AAC）を
自動生成して Instagram に自動投稿します。

| 曜日 | 内容 | 実行時刻 |
|---|---|---|
| 月・水・金 | 1本紹介（フック → タイトル → ひとこと → こんな人に → CTA） 約20秒 | 19:00 JST |
| 土 | 5選まとめ（イントロ → 5作品 → CTA） 約32秒 | 20:00 JST |

## 権利についての設計方針

**このツールは著作物を一切使いません。**

- 映画のポスター・スチル・予告編を使わない
- あらすじなどの文章を外部から引用しない
- 背景はすべて ffmpeg / Pillow でその場から合成（メッシュグラデーション＋グレイン＋ビネット）
- 画面に出る文章は**すべてあなたが CSV に書いたもの**

そのため、**アフィリエイトや PR 案件などで収益化しても権利上の問題が発生しません。**
TMDB のような外部 API も使わないため、APIキーも商用ライセンスも不要です。

> 配色は作品タイトルから決定論的に選ばれます（8種類）。同じ作品なら毎回同じ色、
> 違う作品なら違う色になるので、並べたときに単調になりません。

---

## 1. 日々の運用

やることは CSV に行を足すだけです。

### 平日用 → [`data/queue.csv`](data/queue.csv)

```csv
title,year,director,hook,comment,extra,posted_at,post_id
ショーシャンクの空に,1994,フランク・ダラボン,"「希望はいいものだ」を２時間２２分かけて証明する映画","刑務所の壁より、諦めない心の方が硬い。","何かに行き詰まっている人へ",,
```

| 列 | 必須 | 画面での位置 |
|---|---|---|
| `title` | ✅ | タイトルカードの主役。最も大きく出る |
| `year` | | タイトル下の情報行＋背景の巨大数字 |
| `director` | | タイトル下の情報行 |
| `hook` | | 冒頭の掴み。空なら `comment` が使われる |
| `comment` | | 「ここが好き」の本文。ここが一番読まれる |
| `extra` | | 「こんな人に」の本文。空ならこのシーンごと省略 |
| `posted_at` / `post_id` | | 投稿後に自動で埋まる。**手で触らない** |

上から順に、未投稿（`posted_at` が空）の行が1件ずつ消化されます。

### 土曜用 → [`data/saturday.csv`](data/saturday.csv)

5行で1セット。`batch` が同じ行がひとつの投稿になり、`theme` は先頭行にだけ書けばOKです。

```csv
batch,theme,rank,title,year,director,comment,posted_at,post_id
2026-w1,泣きたい夜に観る映画,1,グリーンブック,2018,ピーター・ファレリー,"車内の会話だけで、人の見方が変わっていく",,
2026-w1,,2,リトル・ミス・サンシャイン,2006,ジョナサン・デイトン,"家族全員ポンコツなのが、いちばんの救い",,
```

キューが減ると投稿ログに警告が出ます（平日3件以下 / 土曜1バッチ以下）。

> Excel で編集する場合、保存時は必ず **「CSV UTF-8 (コンマ区切り)」** を選んでください。
> 通常の CSV 形式で保存すると日本語が壊れます。

---

## 2. セットアップ

### 2-1. Instagram をプロアカウントにして Facebook ページと連携

API 投稿は **ビジネスアカウント** でないと使えません。

1. Instagram アプリ → 設定とプライバシー → **アカウントの種類とツール** → プロアカウントに切り替える
2. Facebook ページを作る（[facebook.com/pages/create](https://www.facebook.com/pages/create)）
3. Instagram アプリ → プロフェッショナルダッシュボード → **Facebookページをリンク**

> **なぜ Facebook ページが要るのか**
> Instagram の投稿 API には2つのルートがあり、Facebook Login ルートは
> ビジネス管理（システムユーザー）を使えるぶん運用が安定します。
> Facebook ページは API 権限の受け皿として一度作るだけで、以後は運用に登場しません。

### 2-2. Meta アプリとアクセストークン

1. [developers.facebook.com](https://developers.facebook.com/) → 右上「開始する」で開発者登録
   （**先に [アカウントセンター](https://accountscenter.facebook.com/personal_info) で電話番号を確認済みにしておく**）
2. 「アプリを作成」→ ユースケースは **コンテンツ管理 → Instagramでメッセージとコンテンツを管理**
3. ビジネスポートフォリオを選択して作成
4. アプリ内 → ユースケースをカスタマイズ → 左メニュー **「FacebookログインによるAPI設定」**
   → **「Add required content permissions」** をクリック

`IG_USER_ID` の確認場所:
[Meta Business Suite](https://business.facebook.com/latest/settings) → 設定 →
アカウント → **Instagramアカウント** → 表示される `17841...` の17桁。

トークンの発行:

1. ビジネス設定 → ユーザー → **システムユーザー** → 追加（役割は Employee で可）
2. **アセットを割り当てる**（3つとも必須）
   - Facebookページ → フルアクセス
   - Instagramアカウント → フルアクセス
   - アプリ → フル管理
3. **新しいトークンを生成** → アプリを選択 → 有効期限 **60日** → 権限は4つ:
   `instagram_basic` / `instagram_content_publish` / `pages_show_list` / `pages_read_engagement`

> ⚠️ **トークンは60日で失効します。** 「無期限」は現在の Meta では選択できません。
> [token-check.yml](.github/workflows/token-check.yml) が毎週月曜に検査し、
> 残り14日を切ると Actions が失敗して通知が飛びます。届いたら同じ手順で再発行してください。
>
> ビジネスポートフォリオ作成から7日経つと **Admin** システムユーザーを作れるようになります。
> Admin なら無期限が選べる可能性があるので、試す価値はあります。

> **アプリレビューは不要です。** 自分のアカウントに投稿するだけなら、
> アクセスレベルが「テスト準備完了（スタンダードアクセス）」のままで動きます。

### 2-3. GitHub リポジトリ

```bash
git init && git add . && git commit -m "初期構築"
```

GitHub で **パブリックリポジトリ** を作って push します。

> ⚠️ **public にしてください。** Instagram の API は「インターネットから誰でも取得できる
> mp4 の URL」しか受け付けません。このワークフローは動画を GitHub Release に上げて
> その URL を渡す仕組みなので、private だと Instagram が動画を取得できず失敗します。
> トークンは Secrets に入るのでリポジトリには含まれません。

### 2-4. Secrets を登録

リポジトリ → Settings → Secrets and variables → **Actions**

| 名前 | 中身 |
|---|---|
| `IG_USER_ID` | `17841...` の17桁 |
| `IG_ACCESS_TOKEN` | システムユーザートークン |

### 2-5. BGM とハンドル名

- `assets/bgm/` の音源を好みのものに差し替え（→ [assets/bgm/README.md](assets/bgm/README.md)）
- `config.json` の `brand.handle` を自分のアカウント名に

> API 投稿では Instagram の「人気の音源」は付けられません（Meta の仕様）。
> 音は動画に焼き込む必要があります。同梱の `placeholder-ambient.mp3` は
> ffmpeg で合成した自作音源なので、そのまま使っても権利上の問題はありません。

### 2-6. テスト実行

GitHub → **Actions** → `post-reel` → **Run workflow**

- まず `mode: weekday` / `dry_run: ✅` → 投稿せず生成のみ。Artifacts から mp4 を確認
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
python -m src.main preview --title "ドライブ・マイ・カー" --year 2021 --comment "3時間、車内の沈黙がずっと雄弁だった。"
```

`out/` に mp4 とキャプション（.txt）が出ます。Windows なら `reel.bat` でも使えます。

| コマンド | 説明 |
|---|---|
| `python -m src.main build --mode weekday` | キューの先頭からリールを生成（投稿はしない） |
| `python -m src.main build --mode saturday` | 5選リールを生成 |
| `python -m src.main publish --video-url URL` | 直前に生成したものを投稿し、キューを消化 |
| `python -m src.main publish --dry-run` | 投稿せずキャプションだけ確認 |

---

## 4. 見た目を変える

| キー（[config.json](config.json)） | 効果 |
|---|---|
| `brand.series_label` / `series_label_sat` | 冒頭のバッジ文言 |
| `brand.outro_title` / `outro_sub` / `handle` | 最後のCTA |
| `weekday.*_sec` / `saturday.*_sec` | 各シーンの秒数 |
| `caption.hashtags` / `hashtags_saturday` | ハッシュタグ |
| `video.bgm_volume` | BGMの音量（0.0〜1.0。既定 0.55） |
| `video.fps` / `bitrate` / `crossfade` | 画質・カット間のクロスフェード |
| `font.bold_path` | フォント指定（`assets/fonts/` に置けば自動検出） |

- 配色そのものは [`src/backdrop.py`](src/backdrop.py) の `PALETTES`（8種類）
- レイアウトは [`src/reels.py`](src/reels.py)（`build_single` が平日、`build_top5` が土曜）

---

## 5. 制限と注意

- 投稿できるのは自分のプロアカウントのみ
- API のリール投稿は 24時間で 50件まで（週4本なら問題なし）
- Instagram の音源ライブラリは使えない（BGM は動画に焼き込む）
- **トークンは60日で失効する**（`token-check` が監視）
- GitHub Actions の cron は混雑時に数分〜十数分遅れることがある

---

## 6. うまくいかないとき

| 症状 | 原因と対処 |
|---|---|
| `動画URLが公開されていません` | リポジトリが private。public に変更する |
| `Graph API エラー ... code=190` | トークン失効。2-2 の手順で再発行して Secret を更新 |
| `code=200` / 権限エラー | `instagram_content_publish` が付いていない |
| `動画の処理に失敗しました` | 尺・解像度の不一致。`config.json` の `video` を既定値に戻す |
| 文字が □ になる | 日本語フォント未検出。`assets/fonts/` に Noto Sans JP を置く |
| キューが尽きた | `data/*.csv` に行を追加して push |

---

## 7. 構成

```
movie-reels/
├── config.json              見た目・尺・ハッシュタグの設定
├── data/queue.csv           平日キュー（あなたが編集する）
├── data/saturday.csv        土曜キュー（あなたが編集する）
├── assets/bgm/              BGM（動画に焼き込まれる）
├── assets/fonts/            フォント（任意）
├── src/
│   ├── main.py              CLI
│   ├── reels.py             リールの構成・レイアウト
│   ├── backdrop.py          背景の手続き生成（パレット/グレイン/ビネット）
│   ├── render.py            描画とエンコード（Pillow → ffmpeg）
│   ├── movies.py            CSV 1行 → 作品データ
│   ├── queue.py             CSV キューの読み書き
│   ├── caption.py           キャプション生成
│   ├── publish.py           Instagram Graph API
│   ├── textutil.py          日本語の折り返し・禁則
│   └── config.py            設定とフォント解決
└── .github/workflows/
    ├── post-reel.yml        月水金・土の自動投稿
    └── token-check.yml      トークン失効の見張り
```
