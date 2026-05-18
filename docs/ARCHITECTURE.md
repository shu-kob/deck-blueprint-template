# deck-blueprint-template アーキテクチャ

LT用Google Slidesを「決定論的な骨子JSON」と「確率論的な生成AI素材」の合成で組み立てる MVP CLI のテンプレート。

## 設計方針: 自分のLTテーマを自分で体現する

LTのテーマが「確率論と決定論の使い分け」。本CLIも同じ原則で設計する。

| レイヤ | 種別 | 役割 |
|---|---|---|
| 骨子 (`slides.json`) | **決定論** | 人間がレビュー可能な構造化データ。順序・本文・見出し・話す内容は揺れない |
| 画像プロンプト生成 (Gemini) | **確率論** | 各ページの内容から挿絵プロンプトを起こす |
| 画像生成 (Imagen) | **確率論** | プロンプトから挿絵を生成 |
| スライド組立 (Slides API) | **決定論** | batchUpdate で構造を一気に書き込む。座標・サイズ・順序は完全に固定 |
| 最終調整 (人間 + Geminiアシスト) | **人間判断** | デザインテーマ適用と微修正 |

> 確率論の領域は **挿絵だけ** に限定。テキストはJSONに固定する。LLMを文面生成に使わない理由は LT のメインメッセージそのもの (再現性・監査可能性の担保)。

## システム構成

```
┌────────────────────────────────────────────────────────┐
│  入力: docs/slides.json (決定論的・人間レビュー済み)   │
└─────────────┬──────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│  Phase 1: validate                                     │
│  Pydantic スキーマでJSON検証 → 早期失敗               │
└─────────────┬──────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│  Phase 2: generate-images   [確率論ゾーン]             │
│  1. Gemini に「このスライドに合う挿絵プロンプト」を依頼 │
│  2. Imagen on Vertex AI で挿絵生成                     │
│  3. ローカル out/images/ に保存                       │
│  ※ 既に画像があればスキップ (冪等)                    │
└─────────────┬──────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│  Phase 3: build-slides    [決定論ゾーン]               │
│  Slides API batchUpdate で                             │
│   - スライド作成 (各ページ layout 指定)                │
│   - タイトル / 箇条書きを placeholder に挿入          │
│   - 画像を所定位置に貼付 (base64 経由)                 │
└─────────────┬──────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│  Phase 4: 人間 + Googleスライド Geminiアシスト         │
│  デザインテーマを当てる / 微調整 / リハーサル          │
└────────────────────────────────────────────────────────┘
```

## 技術スタック

- **Python 3.11+**
- **依存ライブラリ**:
  - `google-api-python-client` — Slides API
  - `google-auth` — ADC 認証
  - `google-genai` — Vertex AI Gemini & Imagen
  - `pydantic` — JSONスキーマ検証
  - `click` — CLI
  - `python-dotenv` — `.env` 読み込み
- **認証**: ADC (`gcloud auth application-default login`) または サービスアカウント (詳細は下記)
- **GCP**:
  - Vertex AI API (gemini, imagen)
  - Google Slides API (有効化必要)

## CLI

```bash
# 検証のみ
slide-toil validate docs/slides.json

# 挿絵生成のみ (確率論ゾーン)
slide-toil generate-images docs/slides.json --out-dir out/images

# スライド組立のみ (決定論ゾーン)
slide-toil build-slides docs/slides.json --presentation-id <google_slides_id>

# まとめて実行
slide-toil run docs/slides.json --presentation-id <google_slides_id>
```

## ターゲット Google Slides の用意

1. ブラウザで空のGoogle Slidesを作成
2. URLから presentation ID を取得 (`https://docs.google.com/presentation/d/<ID>/edit`)
3. `.env` に `PRESENTATION_ID=...` を設定

> 最初の1枚目 (空白タイトル) は CLI が削除し、骨子JSON通りに作り直す。

## スライド構造 (slides.json) スキーマ

```python
class SlideImage(BaseModel):
    prompt: str                 # 人間が書く挿絵指示 (Geminiでさらに整形)
    placement: Literal["right", "center", "bottom"] = "right"

class Slide(BaseModel):
    index: int                  # 1-indexed
    layout: Literal["title", "content", "compare", "table", "thanks"]
    title: str
    subtitle: str | None = None
    bullets: list[str] = []
    table: list[list[str]] | None = None  # rows × cols, 1行目はヘッダ
    compare: dict | None = None           # {"left_title": "", "left": [...], "right_title": "", "right": [...]}
    speaker_notes: str = ""
    image: SlideImage | None = None
    duration_seconds: int = 30  # 想定時間 (合計で 600 になることを検証)

class Deck(BaseModel):
    title: str
    subtitle: str
    presenter: str
    slides: list[Slide]
```

## 冪等性とデバッグ

- 画像生成は `out/images/slide_{index:02d}.png` がすでに存在すればスキップ
- `build-slides` は実行のたびに既存スライドを全削除して作り直し (再現性優先)
- `--dry-run` フラグで Slides API を叩かずに batchUpdate リクエストを stdout に出力

## 認証戦略

環境によって ADC か Service Account (SA) を選ぶ。

### A. 個人開発 / 制約なし環境: ADC

```bash
gcloud auth application-default login \
  --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/presentations"
```

> **重要**: Slides API のスコープを明示的に追加する。`cloud-platform` 単体では Slides API は通らない。

### B. 企業 Workspace で個人 ADC にスコープ追加が拒否される場合: SA + GCS public バケット

- SA に Vertex AI / Storage / Slides 権限を付与
- `.gcp/sa-key.json` で SA 鍵を読み込ませる (`.gitignore` 必須)
- 挿絵は **Cloud Storage の public バケット** に置き、Slides API `createImage` に GCS URL を渡す (SA の Drive 容量は 0 のため Drive 経由不可)
- 貼付後はオブジェクト削除で OK (Slides API が内部にコピーを取る)
- 対象の Google Slides は **ユーザーがブラウザで `slides.new`** で作成し、SA に編集権を共有する (SA に Drive 容量がないので SA 自身がファイルを作成できない)

### 落とし穴

| 落とし穴 | 症状 | 回避策 |
|---|---|---|
| ADC に Slides スコープなし | Slides API で 403 | `--scopes` でスコープ明示、または SA へ切替 |
| SA の Drive 容量 0 | `storageQuota.limit=0` で 403 | SA に Drive ファイルを作らせない / GCS public バケット経由 |
| Gemini 3 系の location | `us-central1` で 404 | `location=global` でクライアント分離 |

## 故意に削った機能

- Web UI / Next.js / Cloud Run デプロイ — MVP では不要
- MCP サーバ自作 — 同上
- Git Log からの自動構成生成 — 5分版に向く構想。10分版は決定論で固める方針なので逆行
- 既存 PPTX → Slides 移植 — スコープ外

> 「これCLIで作りました」と言える最小構成にフォーカス。
