# Kotoba Review

面向繁體中文母語日文學習者的個人單字工具：整合散落在講義、考題與日常生活中的單字，提供間隔複習與意思／讀音分開的自評分析。

## 為什麼做這個專案

單字容易散落於不同來源，記下來後也不一定會再複習。中文母語者可能看懂漢字意思，卻想不起日文讀音；只記錄「會／不會」容易忽略這項差異。Kotoba Review 將個人整理、到期複習與分項回想紀錄串在一起，協助觀察自己的學習情況。

本產品不是教材、官方 JLPT 題庫或能力診斷工具；比例代表使用者自評，不是答題正確率。

## 已實作的 MVP

- **帳號與隔離**：Email／密碼註冊、登入、登出、固定 24 小時 Session；個人 API 只存取目前使用者資料，首頁公開。
- **個人單字 CRUD**：新增、查看、編輯與封存；支援詞彙／讀音／意思搜尋、分頁、標籤及選填筆記。詞彙與完整讀音分開顯示。
- **CSV partial success**：UTF-8／BOM、最多 1 MiB 與 500 筆非空資料；逐列回報結果，合法列可獨立儲存。
- **Deterministic spaced repetition**：每輪最多 20 筆到期單字，以固定六段間隔安排下次複習；不需要背景排程器。
- **意思／讀音自評**：翻面後自行評估回想情況；含漢字詞彙有四種組合，非漢字詞彙即使填了讀音，也只自評意思。
- **學習進度**：最近 7 天、30 天或全部的完成次數、意思／讀音 recall，以及最近 10 筆活動；另顯示目前單字與到期數。

## 技術架構

```mermaid
flowchart LR
    B[Browser] --> F[React / TypeScript frontend]
    F -->|同源 /api，由 Vite 代理| A[Flask REST API]
    A -->|SQLAlchemy / psycopg| D[(PostgreSQL)]
```

圖示為本機開發環境。React 在瀏覽器執行，Vite 提供資產及 API proxy；Flask 負責認證、驗證與交易。PostgreSQL 保存使用者、單字、排程及複習歷史，Flask-Migrate／Alembic 管理 schema。Docker Compose 固定開發環境；pytest 與 GitHub Actions 檢查後端、前端型別／建置及 HTTP 整合。

## 技術決策與取捨

| 決策 | 理由與界線 |
| --- | --- |
| Session Cookie + CSRF | 同源介面使用 HttpOnly、SameSite=Lax Cookie，寫入附 CSRF token；不在 localStorage 存登入 token。Cookie-only Session 簡單，但登出無法撤銷已複製的 Cookie。 |
| Current-user 授權 | owner 由後端填入；單筆查詢同時限制資源 ID 與使用者 ID，他人資源回 404。隔離在應用層實作，沒有 DB RLS。 |
| Archive / soft delete | 保留單字與複習歷史，退出到期列表；封存後可重新新增同詞，目前不提供還原。 |
| Unicode 與唯一索引 | 詞彙／讀音採 NFKC，其他文字採 NFC；未封存資料以使用者與正規化比較鍵的部分唯一索引防重複，不合併平片假名或大小寫。 |
| CSV 逐列交易 | 全檔先解析，再逐列 commit；單列錯誤不撤銷先前成功。DB 故障時區分結果未知與未處理，不自動重送。 |
| 固定複習間隔 | 全部所需項目記得就升階，依序 1、3、7、14、30、60 天；任一未記得重設，24 小時後再複習。規則可解釋，但不做個人化參數學習。 |
| 分項 recall | 新紀錄的 reading_recalled 為 true／false 表示記得／想不起來，null 表示未測讀音；資格另存 reading_eligible，舊資格未知不猜測回填。 |
| Self-reported recall | 不收集回想文字或自動判分；意思／讀音分開統計，但共用一個排程，不能據此宣稱能力或正確率。 |

複習提交使用 row lock 與 HMAC 卡片快照，拒絕過時／重複提交；歷史與排程在同一交易寫入。詳細設計見 [架構](docs/architecture.md) 與 [領域規則](docs/domain-rules.md)。

## 本機啟動

需要 Docker Engine 與 Docker Compose v2.13 以上（支援 `up --wait`）。容器固定 Python 3.13.15、Node 24.21.0、PostgreSQL 17.11，主機不需安裝 Python／Node；首次建置需要網路。

在 repo 根目錄執行；已有 `.env` 時不要覆寫：

```sh
cp .env.example .env
docker compose build
docker compose run --rm --no-deps backend python -c 'import secrets; print(secrets.token_hex(32))'
```

將產生的隨機值填入 `.env` 的 `SECRET_KEY`，再啟動。範例帳密只供本機開發，不要提交真實 secrets。

```sh
docker compose up -d --wait
docker compose exec backend flask --app app:create_app db upgrade
```

開啟 [本機網站](http://localhost:5173)；[後端 health](http://localhost:8000/api/health) 回傳 `{"status":"ok"}`。health 不檢查 DB，app 啟動也不自動建表／升級。升級既有資料前先備份。

```sh
docker compose logs -f
docker compose stop
docker compose start
```

原始碼 bind mount，支援開發重載；前端啟動時執行 `npm ci`。Python 依賴更新後使用 `docker compose up --build -d --wait`。`stop`／`start` 與 `down` 都保留 PostgreSQL named volume；**`docker compose down --volumes` 會刪除本專案 DB 與前端依賴 volumes**，只在確定丟棄本機資料時使用。DB 不開放主機 port；修改 `.env` 帳密不會更新既有 DB volume 的帳密。

## 驗證

服務啟動後執行：

```sh
docker compose config --quiet
docker compose --profile test up --build -d --wait backend db-test
docker compose exec backend python -m pytest -q -k 'not concurrent'
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
docker compose exec backend flask --app app:create_app db check
curl --fail http://localhost:5173/api/health
docker compose exec db sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 1" -c "SHOW timezone"'
```

DB 預期回傳 `1` 與 `UTC`。pytest 僅使用 `TEST_DATABASE_URL` 的獨立 PostgreSQL；Compose 的 `db-test` 使用 tmpfs，測試會清理其中資料，禁止指向開發／正式 DB。測試涵蓋認證、隔離、Unicode、匯入、排程、統計及 migration 向前升級；排除既有真正並行註冊測試，不做 downgrade roundtrip。前端沒有測試框架，build 會寫入 `frontend/dist`。

認證與複習 HTTP smoke 會建立假帳號、單字及複習紀錄，**僅對可丟棄環境**執行：

```sh
docker compose exec -T backend python scripts/auth_smoke.py
```

[CI workflow](.github/workflows/ci.yml) 在 push／PR 執行後端 pytest、前端 typecheck／build 與 Compose smoke，包含 DB 停止後 backend 仍能啟動。HTTP smoke 不驗證 React 渲染；[開發與驗收紀錄](docs/development-plan.md) 保留手動清單及本次盤點結果。

### 手動驗收入口

依 [手動驗收清單](docs/development-plan.md#手動驗收清單) 檢查註冊／登入、單字、CSV、複習與進度，並在桌機與窄螢幕確認鍵盤、drawer 焦點與翻面行為。瀏覽器驗收與遠端 CI 必須分別確認。

## 專案狀態

MVP 功能已實作；既有紀錄標示第 2–6 階段已驗證，第 7 階段手動驗收也已由開發者確認完成。最近盤點僅完成部分本機檢查，完整測試／build 重跑與遠端 CI 結果尚未確認，因此不將手動驗收完成等同所有驗證通過。詳見 [狀態紀錄](docs/development-plan.md)。

目前提供本機開發設定，沒有已確認的公開部署。正式服務、HTTPS／Secure Cookie、secrets、DB 權限與備份等仍需部署設計；現有 Dockerfile 使用開發伺服器。詳見 [部署界線](docs/architecture.md#部署界線)。

## 文件

- [產品需求](docs/product-requirements.md)：使用情境、MVP 與排除範圍。
- [領域規則](docs/domain-rules.md)：單字、CSV、排程與統計語意。
- [認證 API](docs/authentication.md)／[單字、匯入、複習與進度 API](docs/words.md)：請求、回應及錯誤契約。
- [架構](docs/architecture.md)／[開發與驗收紀錄](docs/development-plan.md)／[開發規範](AGENTS.md)。

## Copyright / Content policy

內容由使用者自行建立；本專案不內建、直接匯入或重製官方 JLPT、參考書或其他未授權試題。匯入功能供整理有權使用的個人內容。[CSV 範例](frontend/public/words-example.csv) 僅使用自行撰寫的格式示意資料。

## Future possibilities

以下僅為未承諾實作的可能方向，不屬於已完成功能或下一版承諾：

- Email verification and password recovery。
- 使用適當授權來源（例如 JMdict）的 dictionary-assisted reading suggestions，導入前確認授權與標示要求。
- 更進階或可設定的 review scheduling。
- Browser E2E 與更完整的 accessibility testing。

## Development workflow

本專案採 specification-driven AI-assisted development。開發者負責產品規則、架構限制、驗收條件、程式審查與測試；AI 協助規劃、實作與重構。規格、實作與驗證結果分開記錄，避免把產生程式碼視為已通過驗收。
