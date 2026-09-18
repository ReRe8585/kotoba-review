# 系統架構

目前為 React SPA、Flask 單體 REST API 與 PostgreSQL；本機以 Docker Compose 連接，不使用 Kubernetes、Redis、Celery、GraphQL 或微服務。整體圖與啟動指令見 [README](../README.md)。

## Request flow

1. 瀏覽器由 localhost:5173 取得 Vite 提供的 React／TypeScript 介面，以原生 hash 導覽切換單字、複習與進度。
2. 同源 fetch 使用 Cookie；Vite 將 `/api` 代理至 `backend:5000`。後端另映射 localhost:8000，DB 不對主機開放 port。
3. Flask application factory 註冊認證、單字、CSV、複習與進度 Blueprint。CSV 專用 before_request 先設定較大上限，再執行全域 CSRF。
4. 個人端點透過 Flask-Login 檢查 Session 固定到期時間、載入 current_user；查詢及寫入皆限制 owner。
5. SQLAlchemy／psycopg 執行查詢與交易；結果回 JSON，認證與個人 API 成功／失敗回應均 no-store。SQLAlchemy 錯誤 rollback 並回 503，CSV 中斷另帶部分結果。

`GET /api/health` 只回 `{"status":"ok"}`，不載入使用者或連 DB；app 啟動不建表，backend 沒有 db／db-test 啟動依賴。health 是程序可回應的訊號，不是 DB readiness。

## 依賴職責

| 依賴 | 用途 |
| --- | --- |
| React／react-dom、TypeScript | 元件、狀態、渲染與 strict 型別檢查。 |
| Vite／plugin-react、React／Node 型別套件 | 開發伺服器、HMR、API proxy、建置及設定型別。 |
| Flask、Flask-Login、Flask-WTF | REST API、Cookie 登入身分、CSRF。 |
| Werkzeug、email-validator | scrypt 雜湊驗證與 Email 格式驗證，不驗證信箱所有權。 |
| Flask-SQLAlchemy／SQLAlchemy、psycopg[binary] | ORM、SQL 聚合、交易、row lock 與 PostgreSQL driver。 |
| Flask-Migrate／Alembic | Schema 版本管理、向前升級與模型差異檢查。 |
| Python 標準函式庫 | csv／io 解析檔案、unicodedata 正規化、hmac／hashlib 簽章、datetime／zoneinfo 計時與時區。 |
| pytest、Docker Compose、GitHub Actions | 後端驗證、可重現開發環境及 CI。 |

容器與 CI 固定 Python 3.13.15、Node 24.21.0、PostgreSQL 17.11。npm lockfile 固定依賴樹，Python requirements 固定直接依賴。前端使用原生 fetch、FormData、AbortSignal 與 React state，沒有 routing、state management 或圖表套件。

## 認證與授權

Flask 簽章 Cookie Session 保存登入身分與絕對期限，固定 24 小時；沒有 server-side Session table 或個別撤銷機制。Flask-WTF 保護 POST／PATCH，前端先取得 token 再帶 X-CSRFToken；詳細契約見 [認證](authentication.md)。

owner 由 current_user 決定，單筆資源以 id + user_id 查詢，他人與不存在皆 404；tags、due、progress 也限制 owner。history join 同時檢查 history 與 word owner。這是應用層授權，未設定 PostgreSQL RLS。

## 資料庫與 migration

[模型](../backend/app/models.py) 與 [migration](../backend/migrations/versions) 管理三張業務表；另有 alembic_version。

| 表 | 資料與約束 |
| --- | --- |
| users | id、唯一 email、password_hash、預設 Asia/Taipei 的 timezone、created_at。 |
| words | user_id → users、九個業務欄位、NFKC 比較鍵、建立／更新／封存時間、review_stage 0–6、next_review_at、last_reviewed_at。tags 為 JSONB 陣列。 |
| review_history | user_id → users、word_id → words、reviewed_at、意思／讀音自評及 nullable reading_eligible。CHECK 限制已知資格與讀音 null 的搭配。 |

- `uq_words_active`：未封存 `(user_id, normalized_term, normalized_reading)` 唯一；重複判定不只依賴前端或先查再寫。
- `ix_words_user_created`：`(user_id, created_at, id)`；`ix_words_user_due`：未封存 `(user_id, next_review_at, id)`。
- `ix_review_history_user_word`：`(user_id, word_id)`。history 與 word owner 一致性由 API 維持，沒有 composite owner FK 或 cascade delete。
- 時間欄位使用 timestamptz，Compose 設定 DB 時區 UTC；updated_at 由應用程式更新，沒有 trigger。
- migration 鏈：`3d8eb06906db` users → `4a12bc34de56` words → `6b23cd45ef67` 排程／history → `7c34de56fa78` 歷史讀音資格。舊資格保留 null，不回填。

## 交易與一致性

- CSV 先完整解析與驗證整體限制，再逐列 flush／commit。只有 active-word 唯一索引衝突視為重複；其他 DB 錯誤中止並標示 unknown／not_processed。
- 複習、編輯與封存使用同一 word row 的 `FOR UPDATE`。複習在鎖後核對 HMAC-SHA256 答案／排程快照，歷史及 schedule 同交易提交；token 不取代 Session 或 CSRF。
- 進度由 PostgreSQL 即時聚合及最近活動查詢計算，不建統計表、不快取。各查詢使用同一 UTC as_of，但沒有設定跨 SQL statements 的一致快照隔離。
- 列表採 OFFSET 與字面 substring 搜尋；尚未做 query-plan 或負載效能量測，不宣稱效能改善。

欄位、API 與錯誤碼維持在 [單字規格](words.md)，排程與分母見 [領域規則](domain-rules.md)。

## 前端行為

原生 hash 支援重新整理與上一頁／下一頁。單字／匯入用 modal dialog，複習使用 CSS 3D 翻面、隱藏面不掛載內容，支援 prefers-reduced-motion；狀態只保存在本輪 React state。進度使用 Intl.DateTimeFormat 顯示帳號時區。這些是已實作行為，可近用性仍需手動驗收。

## CI 與測試

[CI](../.github/workflows/ci.yml) 在 push／pull_request 執行三個 job：

- frontend：npm ci、TypeScript noEmit、Vite build。
- backend：獨立 PostgreSQL service 健康後，migration upgrade 與 `pytest -q -k 'not concurrent'`。
- compose-smoke：可丟棄 Compose 環境、migration、HTTP 認證／非漢字自評／進度 smoke、HTML／proxy／DB／UTC，以及停 DB 重建 backend 後的 health；結束刪除 CI volumes。

測試使用獨立 PostgreSQL；migration 測試只向前升級與 check。前端沒有單元或 E2E 框架，沒有 coverage gate；不模擬 CSV commit 中斷，真正並行註冊測試被排除。實際驗證結果與手動清單見 [開發與驗收紀錄](development-plan.md)。

## 部署界線

目前 Dockerfile／Compose 供本機開發：Flask development server、Vite dev server、source bind mounts，前端啟動時 npm ci，backend 安裝 dev requirements。沒有已確認的公開部署或自動部署 workflow。

正式部署前需決定並驗證：

- 正式 WSGI server、前端靜態資產服務及同源 `/api` reverse proxy；不要直接公開開發伺服器。
- HTTPS、proxy 信任與安全 headers，後端實際環境啟用 `SESSION_COOKIE_SECURE=true`。Compose 目前寫死 false，僅在 `.env` 加同名值不會覆蓋。
- 隨機 SECRET_KEY、安全 DB 連線、最小權限 runtime／migration 帳號與 secrets 管理。app 只拒絕空 key，不會辨識範例值；DATABASE_URL 可覆蓋 app 的連線組態，但現有 Compose 未轉交此變數。
- 持久化、備份／還原、migration 發布與失敗復原、DB 可用性及錯誤監測。
- 公開註冊／登入的濫用防護。目前未做 rate limiting，Email 重複提示會透露帳號存在；登出不撤銷已複製 Cookie。

以上是部署前尚需處理的項目，不代表本次加入新功能或已完成 production 驗證。
