# 架構方向

## 已確認：技術職責

| 技術 | 預計用途 |
| --- | --- |
| React、TypeScript | 單字管理、匯入結果、複習與進度介面。 |
| Flask | 登入驗證、個人資料授權、欄位驗證、匯入與複習邏輯。 |
| PostgreSQL | 保存使用者、個人單字、複習紀錄與排程資料。 |
| Docker | 提供可重現的開發執行環境。 |
| pytest | 驗證後端行為與重要領域規則。 |
| GitHub Actions | 自動執行專案已建立的檢查與測試。 |

## 已確認：介面與資料邊界

- 前後端介面採 REST API；前端透過此介面存取資料，不直接連接資料庫。
- 後端負責確認目前使用者，以及所有個人資料的存取權限。
- 使用者擁有單字，單字關聯複習紀錄與排程；資料表結構於實作時設計。
- 重複判定必須考慮同時寫入的情況，不能只依賴前端檢查。
- 單字刪除採封存（soft delete），不永久刪除。
- 資料庫時間以 UTC 儲存；MVP 使用者預設時區為 Asia/Taipei。
- 架構維持 MVP 範圍，不加入 Kubernetes、Redis、Celery、GraphQL 或微服務。

## 仍待確認

正式部署方式。進度 API 見單字規格。單字、匯入與複習 API 已確認，見 [單字規格](words.md)；認證見 [認證規格](authentication.md)。

## 第 2 階段開發環境

- frontend 使用 React／TypeScript、Vite 與 npm；backend 使用 Flask application factory、pip 與 pytest。
- 固定 Node 24.21.0、Python 3.13.15、PostgreSQL 17.11，Docker 與 CI 使用相同執行環境版本。
- 瀏覽器存取 localhost:5173；Vite 將 `/api` 代理到 `backend:5000`，並只額外允許 Compose 服務 Host `frontend` 供 HTTP smoke 使用。後端另映射至 localhost:8000。
- `GET /api/health` 回傳 HTTP 200 與 `{"status":"ok"}`，不讀取資料庫；backend 無 db 啟動或健康依賴。
- db 僅在 Compose 網路內提供服務，使用 named volume、UTC 與獨立健康檢查；第 2 階段不建立應用資料表，第 3 階段以 migration 加入 users。
- 前端使用獨立 node_modules volume，原始碼 bind mount；Dockerfile 以本機開發為主。
- CI 執行 pytest、TypeScript 檢查、build 與 Compose HTTP smoke test；React 顯示與重試行為手動驗收，不加入前端測試框架。

## 第 3 階段認證與隔離

- Flask-Login + Flask Cookie Session；Flask-WTF 保護全部 POST。JSON API 未登入的 401 只用於 `/api/me` 等受保護個人端點；首頁、介紹與認證入口公開。
- SQLAlchemy／psycopg 連線 PostgreSQL，Flask-Migrate／Alembic 管理 users schema。資料庫連線延後到查詢，app factory 與 health 不查詢資料庫。
- Session 保存 user id 與絕對到期時間，後端 user loader 載入目前使用者。前端 user_id／owner_id 不參與授權。
- 第 4 階段資源查詢需同時限制資源 id 與目前使用者 id；本階段不提前建單字表或 CRUD。
- 測試使用獨立、可丟棄的 PostgreSQL；CI 與 Compose 使用同一 PostgreSQL 版本。

## 第 4 階段個人單字

- words.user_id 外鍵連到 users；所有資源查詢同時限制目前使用者及資源 ID。
- 顯示文字與 NFKC 比較鍵分開存；未封存資料以部分唯一索引限制使用者／詞彙／讀音組合。
- 標籤存 JSONB 字串陣列，查詢只展開目前使用者的資料（含封存），去重後固定 Unicode 排序。
- 沿用 Flask Blueprint、原生 fetch、React state，不新增依賴、資料服務或 tags 表。health 保持不查資料庫。

## 第 6 階段最小複習

- words 保存 review_stage、next_review_at、last_reviewed_at；review_history 保存 owner、word、自評布林與作答 UTC 時間。未測讀音存 null；無 session table 或暫存答案欄位。
- 排程在自評寫入時同步計算，待複習以資料庫時間欄位查詢；不需要背景排程器。本人未封存單字以 (user_id, next_review_at, id) 部分索引查詢。
- GET 發回以伺服器 SECRET_KEY 簽署的卡片快照 token，POST 鎖定本人 word row 後核對目前答案與排程、確實到期才接受；更新單字／封存使用同一 row lock。歷史和排程同交易提交。token 不取代 Session 或 CSRF，不存 session 資料表。
- 以原生 hash 導覽分開單字與複習頁，置頂列提供導覽、帳號及登出；React state 保存單輪進度與翻面狀態，CSS 3D 翻面；隱藏面的內容不掛載。prefers-reduced-motion 直接切換。離開或重新整理不保留本輪 UI，但已提交歷史保留。
- 所有複習回應 no-store，health 與 app 啟動仍不連資料庫；沿用既有套件、Docker 與 CI。

## 第 7 階段最小進度

- review_history 新增 nullable reading_eligible，舊資料保留 null；CHECK 保證已知資格 true 搭配布林讀音結果、false 搭配 null。不新增統計表或套件。
- GET /api/progress 使用 PostgreSQL 聚合目前單字與期間歷史，再查最近 10 筆；每次查詢均限制 current_user，歷史 join 也驗證 word owner。沿用既有 user_id 開頭索引，本階段未新增索引或做查詢計畫效能測試。
- 以同一 UTC 查詢時間及 ZoneInfo(current_user.timezone) 決定期間。回應 no-store，不快取；health 不依賴資料庫。
- #progress 為獨立 React 頁面，原生 fetch、CSS 卡片及表格，沿用導覽、Session 與既有 CI。
