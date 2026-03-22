# Salesforce Release Note Scraper 高速化プラン

## 背景・現状

- 1466ページを逐次スクレイピング
- 1ページあたり約11秒（ページロード約10秒 + インターバル1.5秒）
- 合計推定時間: 約4.5時間 → 遅すぎる

## 目標

- 1466ページを **90分以内** に完了
- エラー率を現在と同等以下（0%に近い）に保つ

## 確定した要件

| 項目 | 設定値 |
|------|--------|
| 並列数 | 4（デフォルト） |
| リソースブロック | 画像・CSS・フォントをブロック |
| 出力順序 | TOC順を維持 |
| リトライ | タイムアウトエラー時は最大3回 |

---

## 変更ファイルと実装内容

### Phase 1: `config.py`

**File:** `src/sf_releasenote/config.py`

- `REQUEST_INTERVAL_SECONDS` を `1.5` → `0.5` に変更
- `CONTENT_WAIT_TIMEOUT_MS` を `30_000` → `8_000` に変更（networkidleの代わりにセレクター待ち）
- 以下の定数を追加:
  ```python
  CONCURRENCY = 4                       # 並列ワーカー数
  MAX_RETRIES = 3                       # タイムアウト時のリトライ上限
  CONTENT_READY_SELECTOR = "div#content"  # ページロード完了の判定セレクター
  ```

---

### Phase 2: `client.py`

**File:** `src/sf_releasenote/scraper/client.py`

#### 2-1. `fetch_html(page, url)` メソッドを追加（タブ再利用）

```python
async def fetch_html(self, page: Page, url: str) -> str:
    """既存のページオブジェクトを再利用してHTMLを取得する（new_page()コストを排除）"""
    await page.goto(url, wait_until="domcontentloaded", timeout=self._timeout_ms)
    try:
        await page.wait_for_selector(
            config.CONTENT_READY_SELECTOR, timeout=config.CONTENT_WAIT_TIMEOUT_MS
        )
    except Exception:
        pass  # セレクターが見つからなくても現在のHTMLを返す
    return await page.content()
```

#### 2-2. リソースブロックの設定

`start()` または `create_pages()` で各Pageに対してルートを設定:

```python
# 画像・CSS・フォントをブロックしてページロードを高速化
BLOCKED_RESOURCES = {"image", "stylesheet", "font", "media"}

async def _setup_page_blocking(self, page: Page) -> None:
    async def block_route(route):
        if route.request.resource_type in BLOCKED_RESOURCES:
            await route.abort()
        else:
            await route.continue_()
    await page.route("**/*", block_route)
```

#### 2-3. `create_pages(count)` メソッドを追加

```python
async def create_pages(self, count: int) -> list[Page]:
    """指定数のPageを事前生成してリソースブロックを設定して返す"""
    pages = []
    for _ in range(count):
        page = await self.new_page()
        await self._setup_page_blocking(page)
        pages.append(page)
    return pages
```

#### 2-4. 既存の `fetch_page()` は変更しない

`navigator.py` の TOC収集で使用しているため互換性維持。

---

### Phase 3: `scraper_runner.py`

**File:** `src/sf_releasenote/scraper_runner.py`

#### アーキテクチャ変更: 逐次 → asyncio.Queue + Nワーカー並列

```
run_scraper()
  |-- Step 1: TOC収集（変更なし）
  |-- Step 2: 並列スクレイピング
      |-- asyncio.Queue に (toc_index, category, subcategory, url) を全投入
      |-- N個のワーカーコルーチンを asyncio.gather() で起動
      |-- 各ワーカー:
          |-- 起動時に専用の Page を1つ受け取る（タブ再利用）
          |-- Queue から取り出し
          |-- client.fetch_html(page, url) でHTML取得（リトライあり）
          |-- parser.parse() で解析
          |-- results_dict[toc_index] = note で結果を保存（TOC順維持用）
          |-- asyncio.sleep(interval) で間隔を空ける
          |-- Queue が空になるまで繰り返す
      |-- 全ワーカー完了後、各 Page を close()
      |-- results_dict を toc_index 順にソートして ScrapingResult に追加
```

#### リトライ実装

```python
async def _fetch_with_retry(client, page, url, max_retries=3):
    for attempt in range(1, max_retries + 1):
        try:
            return await client.fetch_html(page, url)
        except Exception as exc:
            if attempt == max_retries:
                raise
            wait = 2 ** attempt  # 2秒, 4秒, 8秒
            logger.warning("Retry %d/%d for %s: %s", attempt, max_retries, url, exc)
            await asyncio.sleep(wait)
```

#### 進捗表示

- `processed_count` アトミックカウンターで進捗管理
- ログ形式: `[W2][345/1466] https://...`
- 100ページごとに経過時間と推定残り時間をサマリー表示

#### シグネチャ変更

```python
async def run_scraper(
    language: str = "ja",
    max_pages: int = config.MAX_PAGES,
    interval: float = config.REQUEST_INTERVAL_SECONDS,
    headless: bool = True,
    concurrency: int = config.CONCURRENCY,      # 新規追加
) -> ScrapingResult:
```

---

### Phase 4: `cli.py`

**File:** `src/sf_releasenote/cli.py`

- `--concurrency` 引数を追加:
  ```python
  p.add_argument(
      "--concurrency",
      type=int,
      default=config.CONCURRENCY,
      help="Number of parallel workers (default: %(default)s)",
  )
  ```
- `run_scraper()` に `concurrency=args.concurrency` を渡す

---

## 期待される性能改善

| 指標 | 改善前 | 改善後（4並列） |
|------|--------|--------------|
| 1ページあたり | ~11秒 | ~5秒 |
| 実効スループット | ~5.5 pages/min | ~48 pages/min |
| 1466ページ合計 | ~267分（4.5h） | **約30〜75分** |

## リスクと対処

| リスク | 対処 |
|--------|------|
| Salesforce 429レートリミット | 指数バックオフ（2/4/8秒）でリトライ、最大3回 |
| `div#content` が見つからない | タイムアウト後にそのままHTMLを返す（パーサーが処理） |
| メモリ増加（複数タブ） | リソースブロックにより軽減、4タブなら問題なし |
| TOC順が崩れる | `toc_index` をキーにした `dict` で結果管理し最後にソート |
