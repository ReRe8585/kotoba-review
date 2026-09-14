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

帳號建立與登入機制、資料存取套件、業務 REST API 端點與請求／回應格式，以及正式部署方式。

## 第 2 階段開發環境

- frontend 使用 React／TypeScript、Vite 與 npm；backend 使用 Flask application factory、pip 與 pytest。
- 固定 Node 24.21.0、Python 3.13.15、PostgreSQL 17.11，Docker 與 CI 使用相同執行環境版本。
- 瀏覽器存取 localhost:5173；Vite 將 `/api` 代理到 `backend:5000`。後端另映射至 localhost:8000。
- `GET /api/health` 回傳 HTTP 200 與 `{"status":"ok"}`，不讀取資料庫；backend 無 db 啟動或健康依賴。
- db 僅在 Compose 網路內提供服務，使用 named volume、UTC 與獨立健康檢查；不建立應用資料表。
- 前端使用獨立 node_modules volume，原始碼 bind mount；Dockerfile 以本機開發為主。
- CI 執行 pytest、TypeScript 檢查、build 與 Compose HTTP smoke test；React 顯示與重試行為手動驗收，不加入前端測試框架。
