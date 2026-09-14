# kotoba-review

協助中文母語日文學習者整理散落在講義、考古題與日常生活中的單字，並透過間隔重複安排複習。

目前完成第 2 階段的最小開發環境：前端頁面、REST 健康檢查、獨立 PostgreSQL 與 CI 設定；產品功能尚未實作。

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
docker compose up --build --wait
```

開啟 http://localhost:5173，頁面應顯示「後端連線正常」。後端直接入口為 http://localhost:8000/api/health，回傳 `{"status":"ok"}`。此端點不檢查資料庫；backend 沒有 db 啟動依賴。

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
docker compose exec backend python -m pytest -q
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
curl --fail http://localhost:5173/api/health
docker compose exec db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 1" -c "SHOW timezone"'
```

資料庫應回傳 `1` 與 `UTC`。手動驗收：確認頁面成功狀態；`docker compose stop backend` 後按「重新檢查」應顯示失敗；`docker compose start backend` 後重試應恢復。另可停止 db、重建 backend，確認健康檢查仍成功，完成後再啟動 db。

GitHub Actions 在 push／PR 執行三個 job：後端 pytest、前端 TypeScript／build，以及 Compose HTTP smoke test（頁面、代理、API、資料庫與無 db 啟動）。HTTP smoke test 不驗證 React 渲染，未加入前端測試框架。遠端 CI 結果需實際觸發後確認。

連接埠衝突時先停止占用 5173／8000 的程序，或調整 Compose 主機端口。啟動失敗先查看 `docker compose ps` 與 `docker compose logs`；首次建置需要網路下載映像與套件。

## 依賴用途

| 依賴 | 用途 |
| --- | --- |
| react、react-dom | 建立與渲染介面。 |
| vite、@vitejs/plugin-react | 開發伺服器、React 熱更新、建置與本機 API 代理。 |
| typescript | 嚴格型別檢查。 |
| @types/react、@types/react-dom、@types/node | React 與 Vite 設定的型別。 |
| Flask | REST API 與開發伺服器。 |
| pytest | 後端健康檢查測試。 |

前端使用原生 fetch；npm lockfile 固定依賴樹，Python requirements 固定直接依賴。PostgreSQL 使用官方容器，目前不加入 driver、ORM 或 migration。Python／Node／PostgreSQL 版本依據：[Python](https://www.python.org/downloads/release/python-31315/)、[Node](https://nodejs.org/en/blog/release/v24.21.0)、[PostgreSQL](https://www.postgresql.org/docs/release/17.11/)。
