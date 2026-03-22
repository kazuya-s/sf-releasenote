# sf-releasenote

Salesforce Spring '26 リリースノート スクレイパー & エクスポーター

Salesforce Help SPA から最大 1,466 記事を並列スクレイピングし、Excel / CSV / JSON 形式で出力します。

## 特徴

- **高速並列スクレイピング** — デフォルト 4 並列ワーカー、1,466 ページを約 50 分で完了
- **日本語優先** — 日本語版が存在すれば日本語を取得し、存在しない場合は英語にフォールバック
- **3 形式出力** — Excel（カテゴリ別シート）、CSV（UTF-8 BOM）、JSON（メタデータ付き）
- **信頼性** — タイムアウト時に指数バックオフで最大 3 回リトライ
- **TOC 順序保持** — テーブルオブコンテンツの順序どおりに結果を出力

## 必要な環境

| ソフトウェア | バージョン |
|-------------|-----------|
| Python | 3.11 以上 |
| Playwright Chromium | `playwright install chromium` で自動インストール |

## インストール

```bash
pip install -e ".[dev]"
playwright install chromium
```

mise を使っている場合:

```bash
mise exec python -- python -m pip install -e ".[dev]"
mise exec python -- python -m playwright install chromium
```

## 使い方

<!-- AUTO-GENERATED: cli-reference -->

```
sf-releasenote [オプション]
```

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--format {excel,csv,json,all}` | `all` | 出力フォーマット |
| `--output DIR` | `./output` | 出力先ディレクトリ |
| `--language {ja,en_US}` | `ja` | 言語（日本語 / 英語） |
| `--max-pages N` | `0`（全件） | 取得ページ数の上限（0 = 無制限） |
| `--interval SEC` | `0.5` | ワーカーあたりのリクエスト間隔（秒） |
| `--concurrency [1-32]` | `4` | 並列ワーカー数 |
| `--stem STEM` | `sf_spring26_releasenotes` | 出力ファイル名（拡張子なし） |
| `--no-headless` | off | ブラウザウィンドウを表示（デバッグ用） |
| `--verbose, -v` | off | DEBUG ログを有効化 |

<!-- END AUTO-GENERATED: cli-reference -->

### 典型的な使用例

```bash
# 全件取得（日本語、全フォーマット）
sf-releasenote

# 英語のみ、Excel だけ出力
sf-releasenote --language en_US --format excel

# 動作確認用：最初の 10 ページだけ取得
sf-releasenote --max-pages 10 --verbose

# 並列数を増やして高速化（ネットワーク環境が良い場合）
sf-releasenote --concurrency 8

# 出力先とファイル名を指定
sf-releasenote --output ./results --stem spring26_ja
```

## 出力ファイル

| ファイル | 説明 |
|---------|------|
| `sf_spring26_releasenotes.xlsx` | カテゴリ別シート + サマリーシート付き Excel |
| `sf_spring26_releasenotes.csv` | UTF-8 BOM 付き CSV（Excel で直接開ける） |
| `sf_spring26_releasenotes.json` | メタデータ（バージョン・取得日時・件数）付き JSON |

Excel カラム構成:

| カラム | フィールド |
|-------|----------|
| カテゴリ | `category` |
| サブカテゴリ | `subcategory` |
| 機能名 | `feature_name` |
| 説明 | `description` |
| 影響度 | `impact` |
| 対象エディション | `editions` |
| URL | `url`（ハイパーリンク） |

## 環境変数

このツールは外部 API キーや認証情報を必要としません。
ただし、以下の環境変数で動作を制御できます。

<!-- AUTO-GENERATED: env-reference -->

| 変数 | 必須 | 説明 |
|-----|------|------|
| `CI` | いいえ | `1` を設定すると Chromium の `--no-sandbox` フラグを有効化（CI 環境用） |
| `PLAYWRIGHT_NO_SANDBOX` | いいえ | `1` を設定すると `--no-sandbox` を強制有効化（Docker コンテナ等） |

> **注意:** `--no-sandbox` を有効にすると Chromium のプロセス分離が弱まります。
> 信頼できるサイト（Salesforce Help）のみを対象とする本ツールでは実害はありませんが、
> 汎用スクレイパーとして転用する場合は注意してください。

<!-- END AUTO-GENERATED: env-reference -->

## プロジェクト構成

```
src/sf_releasenote/
├── cli.py              # エントリポイント（argparse）
├── config.py           # 設定定数
├── models.py           # データモデル（ReleaseNote, ScrapingResult）
├── scraper_runner.py   # 並列スクレイピング制御（asyncio.Queue + N ワーカー）
├── scraper/
│   ├── client.py       # Playwright ブラウザクライアント
│   ├── navigator.py    # TOC 収集（aria-level ベース）
│   └── parser.py       # HTML パーサー（BeautifulSoup）
└── exporters/
    ├── base.py         # 抽象エクスポーター基底クラス
    ├── excel.py        # Excel エクスポーター（openpyxl）
    ├── csv_exporter.py # CSV エクスポーター
    └── json_exporter.py# JSON エクスポーター
```

## 開発

```bash
# テスト実行
python -m pytest

# リント
python -m ruff check src/

# リントの自動修正
python -m ruff check --fix src/
```

詳細は [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) を参照してください。

## ライセンス

このツールは個人利用・社内利用を目的として作成されています。
Salesforce Help のコンテンツは [Salesforce の利用規約](https://www.salesforce.com/company/legal/sfdc-website-terms-of-service/) に従ってください。
