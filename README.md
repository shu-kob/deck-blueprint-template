# deck-blueprint-template

**LTスライドを「決定論×確率論」のパイプラインで組み立てるための、テンプレート / CLI 一体型リポジトリ。**

骨子は人間が JSON で書き (決定論)、挿絵だけ Vertex AI に任せ (確率論)、
Google Slides API で組み立てる (決定論)。**テキストは LLM に書かせない** のがこのテンプレの軸。

> このリポジトリは "LT準備を自動化する" 系の MVP CLI を **汎用テンプレート化** したものです。
> オリジナルのプロジェクト固有事例は `docs/` から外し、`docs/slide_outline.md` を **架空例の完成形** に、
> `docs/slides.json` を **プレースホルダ版** に書き換えてあります。

## このテンプレが解く問題

- LT 資料作成は **重い手動オペレーション** (構成・装飾・挿絵を毎回1〜数時間)
- AI に丸投げすると **もっともらしい違和感** が混入 (用語のズレ、数字の捏造)
- → 「揺れていい仕事 (挿絵)」と「揺れちゃダメな仕事 (本文)」に **境界線を引く**

## ファイル構成

```
deck-blueprint-template/
├── docs/
│   ├── slide_outline.md  # 架空例の完成形サンプル (読み物)
│   ├── slides.json       # プレースホルダ版テンプレート (CLI 入力)
│   └── ARCHITECTURE.md   # 設計思想
├── src/slide_toil/       # CLI 実装
│   ├── cli.py            # click エントリポイント
│   ├── schema.py         # Pydantic で slides.json を検証
│   ├── images.py         # Gemini で挿絵プロンプト整形 + Imagen で画像生成
│   ├── slides.py         # Slides API batchUpdate で組立
│   ├── auth.py           # ADC + サービスクライアント
│   ├── drive.py          # Drive 経由のアップロード (任意)
│   └── gcs.py            # Cloud Storage 経由のアップロード (推奨)
├── tests/
├── pyproject.toml
├── mise.toml
├── .env.example
└── README.md
```

## 使い方 — 2段構えのワークフロー

### Phase 0: フォーク

```bash
git clone <this-repo-url> my-talk-2099
cd my-talk-2099
```

### Phase 1: `docs/slide_outline.md` を自分のLT用に書き直す (人間)

サンプルの架空例 (`docs/slide_outline.md`) を **読んで構造を理解** → 自分のテーマ・事例・タイムテーブルで全面上書き。
タイムテーブルの累積秒数が持ち時間 (300秒 / 600秒など) に収まるように。

骨子作成プロンプトの「型」が `docs/slide_outline.md` 末尾の付録にあります。Claude Code 等に渡せばラフ案が出ます (ただし **人間が必ず通読** してください)。

### Phase 2: `docs/slides.json` を埋める (人間 + AI)

`docs/slides.json` のプレースホルダ (`{{...}}`) を、`slide_outline.md` の内容で埋めていきます。
構造変換だけなので AI 任せでも事故は少ない (詳細プロンプトは `docs/slide_outline.md` 末尾参照)。

### Phase 3: 検証 → 実走

```bash
# 1. JSON 検証 (決定論)
slide-toil validate docs/slides.json

# 2. 挿絵生成 (確率論)
slide-toil generate-images docs/slides.json --out-dir out/images

# 3. スライド組立 (決定論)
slide-toil build-slides docs/slides.json --presentation-id $PRESENTATION_ID

# まとめて
slide-toil run docs/slides.json --presentation-id $PRESENTATION_ID
```

### 確認だけしたい (dry-run)

```bash
slide-toil build-slides docs/slides.json --presentation-id $PRESENTATION_ID --dry-run
```

## セットアップ

### 1. 依存

```bash
mise install   # Python 3.11
pip install -e '.[dev]'
```

### 2. Google Cloud 認証

```bash
gcloud auth application-default login \
  --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/presentations"
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

> **重要**: Slides API のスコープを明示的に追加すること。`cloud-platform` だけでは Slides API は叩けません。
> 組織ポリシーで個人 ADC が制約される環境では **サービスアカウント (SA)** を使用してください
> (`docs/ARCHITECTURE.md` の "認証戦略" を参照)。

### 3. API 有効化

```bash
gcloud services enable \
  aiplatform.googleapis.com \
  slides.googleapis.com \
  --project=YOUR_PROJECT_ID
```

### 4. 環境変数

```bash
cp .env.example .env
# .env を編集して GOOGLE_CLOUD_PROJECT, PRESENTATION_ID を設定
```

### 5. ターゲット Google Slides を用意

ブラウザで空のプレゼンを新規作成 → URL の `<ID>` を `PRESENTATION_ID` に貼る:

```
https://docs.google.com/presentation/d/<ここをコピー>/edit
```

## 設計思想 (要約)

| レイヤ | 種別 | 役割 |
|---|---|---|
| `slides.json` | 決定論 | 人間がレビュー可能な構造化データ |
| 画像プロンプト整形 (Gemini) | 確率論 | 各ページの挿絵プロンプトを起こす |
| 画像生成 (Imagen) | 確率論 | 挿絵生成 |
| Slides API batchUpdate | 決定論 | 構造を一気に書き込む |
| 最終調整 (人間) | 人間判断 | デザインテーマ適用 |

詳細は [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) を参照。

## ライセンス

MIT
