# Contributing Guide

## 開発環境セットアップ

### 前提条件

| ツール | バージョン | 入手先 |
|-------|-----------|-------|
| Python | 3.11 以上 | [python.org](https://www.python.org/) / mise |
| Playwright Chromium | 自動インストール | `playwright install chromium` |

### インストール手順

```bash
# 1. 依存ライブラリをインストール（開発用依存を含む）
pip install -e ".[dev]"

# 2. Playwright ブラウザをインストール
playwright install chromium

# mise を使っている場合
mise exec python -- python -m pip install -e ".[dev]"
mise exec python -- python -m playwright install chromium
```

---

## コマンドリファレンス

<!-- AUTO-GENERATED: command-reference -->

| コマンド | 説明 |
|---------|------|
| `sf-releasenote` | スクレイピングを実行して全フォーマットで出力（デフォルト） |
| `python -m sf_releasenote.cli` | モジュールとして直接実行（インストール不要） |
| `python -m pytest` | テストスイートを実行（カバレッジレポート付き） |
| `python -m ruff check src/` | リント実行（PEP 8 + import ソート） |
| `python -m ruff check --fix src/` | 自動修正可能な違反を修正 |

<!-- END AUTO-GENERATED: command-reference -->

---

## テスト

### テスト実行

```bash
# 全テストを実行
python -m pytest

# 特定ファイルのみ
python -m pytest tests/test_parser.py

# カバレッジレポートを HTML で出力
python -m pytest --cov-report=html
```

### テスト構成

<!-- AUTO-GENERATED: test-structure -->

| ファイル | テスト対象 |
|---------|-----------|
| `tests/test_cli.py` | CLI 引数パース・バリデーション |
| `tests/test_client.py` | Playwright ブラウザクライアント |
| `tests/test_config.py` | 設定定数 |
| `tests/test_exporters.py` | Excel / CSV / JSON エクスポーター |
| `tests/test_models.py` | `ReleaseNote` / `ScrapingResult` データモデル |
| `tests/test_navigator.py` | TOC 収集ロジック |
| `tests/test_parser.py` | HTML パーサー |
| `tests/test_scraper_runner.py` | 並列スクレイピングオーケストレーター |
| `tests/conftest.py` | 共有フィクスチャ（`sample_note`, `sample_result`） |

<!-- END AUTO-GENERATED: test-structure -->

### 新しいテストを書く

1. **ファイル命名**: `tests/test_<モジュール名>.py`
2. **フィクスチャ**: 共通データは `tests/conftest.py` の `sample_note` / `sample_result` を使用
3. **カバレッジ目標**: 80% 以上を維持
4. **ネットワーク不要**: スクレイパーのテストは `unittest.mock` でブラウザをモック化

---

## コードスタイル

### ツール

| ツール | 用途 | 設定 |
|-------|------|------|
| [ruff](https://docs.astral.sh/ruff/) | リント + import ソート | `pyproject.toml` `[tool.ruff]` |

### 主なルール

- 行の最大長: **100 文字**
- import の順序: `isort` 互換（ruff I001）
- 型ヒント: 公開関数にはすべて付ける
- 例外処理: 裸の `except Exception` は避け、具体的な例外型を指定する
- ファイルサイズ: 1 ファイル 800 行以内、関数 50 行以内

### セキュリティルール

- セルへの書き込み前に `_safe_cell_value()` でフォーミュラインジェクションを防ぐ
- `--stem` / `--output` のパスバリデーションを必ず通す
- `--no-sandbox` は `CI=1` または `PLAYWRIGHT_NO_SANDBOX=1` の環境変数がある場合のみ有効化

---

## アーキテクチャ概要

```
CLI (cli.py)
  └── run_scraper() (scraper_runner.py)
        ├── Navigator.collect_article_urls()   # TOC 解析
        │     └── PlaywrightClient.fetch_page()
        └── asyncio.Queue + N Workers          # 並列フェッチ
              ├── PlaywrightClient.fetch_html() # タブ再利用
              ├── ArticleParser.parse()         # BeautifulSoup
              └── results_dict[toc_index]       # TOC 順序保持
  └── Exporters (exporters/)
        ├── ExcelExporter  → .xlsx
        ├── CsvExporter    → .csv
        └── JsonExporter   → .json
```

### 並列化の仕組み

- `asyncio.Queue` に全 URL を投入
- N 個のワーカーコルーチン（デフォルト 4）が同時に走る
- 各ワーカーは起動時に専用の `Page` オブジェクトを受け取り、タブを再利用
- 結果は `toc_index` をキーにした `dict` に格納し、最後にソートして TOC 順を復元

---

## PR チェックリスト

- [ ] `python -m ruff check src/` がエラーなし
- [ ] `python -m pytest` が全件 PASS
- [ ] 新しいパブリック関数に型ヒントがある
- [ ] ユーザー入力のバリデーションが入口（CLI / API）で行われている
- [ ] ハードコードされた認証情報がない
- [ ] Excel / CSV 出力に `_safe_cell_value()` が適用されている
