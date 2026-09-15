# kotoba-review

協助中文母語日文學習者整理散落在講義、考古題與日常生活中的單字，並透過間隔重複安排複習。

已完成第 3 階段登入與資料隔離；第 4 階段加入個人單字新增、列表、查看、編輯、封存與既有標籤點選。首頁公開；匯入、複習與分析尚未實作。

## MVP

- 使用者登入與個人單字 CRUD，刪除採封存。
- 日文詞彙與完整讀音分開顯示，記錄中文意思；可選填詞性、例句、個人筆記、標籤、預估 JLPT 等級與來源。
- CSV 匯入，逐筆回報成功或失敗。
- 間隔重複複習，每次最多 20 筆到期單字，以四種狀態自評意思與讀音是否記得。
- 基本複習進度分析，分開呈現意思與讀音表現。

技術目標：Flask、PostgreSQL、React、TypeScript、Docker、pytest、GitHub Actions。

前後端採 REST API。MVP 使用者預設時區為 Asia/Taipei，資料庫時間以 UTC 儲存。不提供官方 JLPT 試題、參考書題目或其他未授權內容。

## 文件

- [產品需求](docs/product-requirements.md)：範圍與驗收條件。
- [領域規則](docs/domain-rules.md)：已確認規則與待決定事項。
- [架構方向](docs/architecture.md)：技術職責與資料邊界。
- [開發計畫](docs/development-plan.md)：實作順序與完成條件。
- [開發規範](AGENTS.md)：開發與 AI 協作的必要約定。

## 本機開發

需要已啟動的 Docker Engine 與 Docker Compose v2.13 以上（支援 `up --wait`）。容器固定 Python 3.13.15、Node 24.21.0、PostgreSQL 17.11；主機不需安裝 Python 或 Node。

首次使用先複製設定（已有 `.env` 時不要覆寫）：

```sh
cp .env.example .env
# 產生 SECRET_KEY，將結果填入 .env（不要提交真實值）。
docker compose run --rm --no-deps backend python -c 'import secrets; print(secrets.token_hex(32))'
docker compose up --build --wait
docker compose exec backend flask --app app:create_app db upgrade
```

既有第 2 階段環境請先在 `.env` 加入隨機 `SECRET_KEY`，再重新 build。範例中的 key 只是佔位值，不可用於公開部署。

開啟 http://localhost:5173，未登入也能閱讀介紹、看到「後端連線正常」，並註冊或登入。後端直接入口為 http://localhost:8000/api/health，回傳 `{"status":"ok"}`。此端點不檢查資料庫；backend 沒有 db 啟動依賴。

原始碼掛載至容器，前後端支援開發重載。前端啟動時以 `npm ci` 同步獨立 volume 中的依賴；更新 Python 依賴後重新執行 `docker compose up --build --wait`。這些 Dockerfile 僅供本機開發。

```sh
docker compose logs -f
docker compose down
```

`down` 保留資料庫 volume。`down --volumes` 會刪除本專案的資料庫及前端依賴 volume，只有明確需要重設本機資料時才使用。資料庫未對主機開放連接埠；修改 `.env` 的帳密不會更新既有資料庫 volume 中的帳密。

## 驗證

服務啟動後，於專案根目錄執行：

```sh
docker compose config --quiet
docker compose --profile test up --build -d --wait backend db-test
docker compose exec backend python -m pytest -q -k 'not concurrent'
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
curl --fail http://localhost:5173/api/health
docker compose exec db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 1" -c "SHOW timezone"'
```

資料庫應回傳 `1` 與 `UTC`。手動驗收：確認頁面成功狀態；`docker compose stop backend` 後按「重新檢查」應顯示失敗；`docker compose start backend` 後重試應恢復。另可停止 db、重建 backend，確認健康檢查仍成功，完成後再啟動 db。

pytest 使用 `TEST_DATABASE_URL` 指定的獨立 PostgreSQL `db-test`；資料庫名稱必須以 `_test` 結尾。它使用 tmpfs，測試先清理 words 再清理 users，執行 migration upgrade 與 schema check，不可指向開發或正式資料庫。本階段不執行降級往返或真正並行新增測試；`-k 'not concurrent'` 排除既有並行註冊測試，CI 使用相同選項。

只執行後端測試時，準備好 `.env` 後直接執行上述 `up --build -d --wait backend db-test` 與 pytest 兩行即可；不需預先啟動 frontend 或開發 db。`--wait` 確認 backend 與 db-test 健康後才執行測試。CI 的後端 job 使用獨立 PostgreSQL service，等待健康後執行 migration 與同一套 pytest。backend 不加入 db／db-test 的啟動依賴。

GitHub Actions 在 push／PR 執行三個 job：後端搭配 PostgreSQL 執行 migration 與 pytest、前端 TypeScript／build，以及 Compose HTTP smoke test（公開頁面、註冊／登入／登出、代理、API、資料庫與無 db 啟動）。HTTP smoke test 不驗證 React 渲染，未加入前端測試框架。遠端 CI 結果需實際觸發後確認。

連接埠衝突時先停止占用 5173／8000 的程序，或調整 Compose 主機端口。啟動失敗先查看 `docker compose ps` 與 `docker compose logs`；首次建置需要網路下載映像與套件。

## 依賴用途

| 依賴 | 用途 |
| --- | --- |
| react、react-dom | 建立與渲染介面。 |
| vite、@vitejs/plugin-react | 開發伺服器、React 熱更新、建置與本機 API 代理。 |
| typescript | 嚴格型別檢查。 |
| @types/react、@types/react-dom、@types/node | React 與 Vite 設定的型別。 |
| Flask | REST API 與開發伺服器。 |
| pytest | 後端認證、密碼、隔離、健康檢查與 migration 測試。 |
| Flask-Login | Session 登入狀態與目前使用者。 |
| Flask-WTF | JSON API 的 CSRF 保護。 |
| Flask-SQLAlchemy、SQLAlchemy | 使用者模型、SQL 查詢與交易。 |
| psycopg[binary] | PostgreSQL driver；binary extra 提供容器可用的 libpq。 |
| Flask-Migrate、Alembic | Schema migration 與版本管理。 |
| email-validator | Email 格式驗證；不驗證信箱所有權或寄送郵件。 |
| Werkzeug | scrypt 密碼雜湊與驗證，列為直接依賴。 |

前端使用原生 fetch；npm lockfile 固定依賴樹，Python requirements 固定直接依賴。PostgreSQL 使用官方容器；schema 由 migration 檔管理，不在 app 啟動時建表。Python／Node／PostgreSQL 版本依據：[Python](https://www.python.org/downloads/release/python-31315/)、[Node](https://nodejs.org/en/blog/release/v24.21.0)、[PostgreSQL](https://www.postgresql.org/docs/release/17.11/)。

## 第 3 階段認證

API、密碼規則、Session 邊界與驗收方式見 [認證規格](docs/authentication.md)。前端使用同源 `/api`，不儲存登入 token 到 localStorage；登入 Cookie 為 HttpOnly、SameSite=Lax。正式 HTTPS 部署需設定 `SESSION_COOKIE_SECURE=true`，目前 Compose 是本機 HTTP 設定。

`SECRET_KEY` 必須由環境提供。Compose 使用 DB_HOST／POSTGRES_* 組成連線資訊；其他環境可提供 `DATABASE_URL`（`postgresql+psycopg://...`）覆蓋。測試只使用 `TEST_DATABASE_URL`。

密碼必須為 12–32 個英文字母或 0–9 阿拉伯數字，區分大小寫；其他符號、Unicode 字元與空白均拒絕。

註冊需輸入兩次相同密碼，前後端都會比對；密碼規則、不一致、帳號已註冊及其他失敗提示顯示紅字。登入只需輸入一次密碼。

Session 自登入起固定 24 小時；取得 CSRF token 或重新整理不會延長登入。登出只清除目前瀏覽器 Cookie；沒有 auth_version／伺服器撤銷，因此登出前複製的 Cookie 到期前仍有效。

新增模型變更時先產生並審查 migration，再升級：

```sh
docker compose exec backend flask --app app:create_app db migrate -m "describe change"
docker compose exec backend flask --app app:create_app db upgrade
docker compose exec backend flask --app app:create_app db check
```

不要在開發或正式資料庫隨意執行 downgrade。本階段測試不執行 migration roundtrip。

HTTP 認證 smoke script 為 `backend/scripts/auth_smoke.py`，CI 於可丟棄環境執行 `docker compose exec -T backend python scripts/auth_smoke.py`。腳本會建立一筆隨機 `@example.com` 測試帳號，不應對正式資料庫執行。

手動驗收：未登入可閱讀首頁；註冊成功後回登入頁；登入後顯示自己的 Email；重新整理保持登入；另一個瀏覽器登入不同帳號只顯示自己的 Email；登出後回登入表單且另一瀏覽器不受影響。登入或資料庫暫時不可用時，網站介紹仍可閱讀。

## 第 4 階段單字

欄位、正規化、REST API 與封存契約見 [單字規格](docs/words.md)。沿用既有依賴，無新增套件；migration 新增 words、外鍵與未封存資料的部分唯一索引。啟動服務後執行 `docker compose exec backend flask --app app:create_app db upgrade`，再開啟首頁。16 KiB request limit 保留，過長請求會提示縮短內容。

手動驗收（本階段不執行瀏覽器自動化）：

1. 未登入確認首頁公開且沒有個人單字；登入帳號 A，新增「食べる／たべる／吃」，填選填欄位並儲存。
2. 確認詞彙與完整讀音分行，沒有 ruby 或重複拼接假名；重新整理後資料仍在，查看並編輯意思及筆記。
3. 含漢字不填讀音、意思空白或換行、例句超過 800 字、來源超過 100 字應顯示錯誤並保留表單內容。
4. 新增「ねこ」不填讀音，再新增「ねこ／ねこ」應提示重複；「ｶﾀｶﾅ」與「カタカナ」同讀音亦重複。
5. 標籤欄聚焦才顯示建議；輸入文字篩選，點選建議或按 Enter／逗號加入新標籤。已選標籤不再建議，使用各標籤的移除按鈕只影響目前表單。標籤最多 10 個、每個最多 20 字。
6. 搜尋詞彙／讀音／意思；資料超過 20 筆時檢查分頁與新增時間倒序。切換封存範圍，沒有符合項目時顯示空列表。
7. 封存單字，確認預設列表消失、封存列表可唯讀查看、不提供還原；相同單字可重新新增，封存資料的標籤仍可選用。
8. 用另一個瀏覽器登入 B：看不到 A 的列表或標籤。以 B Session 在開發者工具請求 A 的 `/api/words/{id}` 應回 404；編輯／封存帶有效 CSRF 也應回 404。
9. 登出 A 後個人資料消失，B 不受影響；未登入請求 `/api/words`、`/api/words/tags` 應回 JSON 401。

驗證指令沿用上方 pytest、typecheck、build、Compose config 與 HTTP health smoke；遠端 CI 與上述手動驗收需分別回報，不以 HTTP smoke 代替畫面驗證。

### 前端資訊架構手動驗收

登入後以未封存列表為主；上方提供搜尋、新增及「查看已封存單字」按鈕，封存模式可按「返回未封存單字」。不混合兩種狀態。新增／編輯以獨立 drawer 開啟，沿用原 API 與欄位規則。

- 桌機（例如 1280px）確認單字卡至少兩欄、詞彙／讀音分開、無標籤時不留標籤區；窄螢幕（例如 375px）確認單欄且無水平溢出。
- 確認右側新增 drawer 約 460px；窄螢幕為全螢幕，可捲動至所有欄位與儲存按鈕。開啟後焦點在表單，Tab 不進背景，關閉後焦點返回原按鈕。
- 空表單關閉不確認；輸入後按取消、關閉或 Escape 必須確認，選擇保留時輸入不消失。
- 空欄位提交後才顯示欄位錯誤；含漢字省略讀音、超長內容與重複單字均保持輸入。新增成功關閉 drawer、清除搜尋、回未封存第一頁並顯示成功訊息。
- 標籤可用滑鼠及 Tab 點選建議，Enter／逗號新增；日文輸入法 Enter 選字不提前加入。檢查去重、移除、超長／超量錯誤在標籤欄下方，以及失焦後建議收起。
- 分別在兩種寬度檢查封存往返、搜尋、詳情與編輯；關閉未儲存的編輯同樣要求確認。
