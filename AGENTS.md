# 開發規範

- 修改前先閱讀 README 與本次功能相關的 docs 文件。
- 維持 MVP 範圍；遇到影響行為的待決定事項，先向使用者確認，再實作。
- 前後端採 REST API；MVP 不加入 Kubernetes、Redis、Celery、GraphQL 或微服務。
- 刪除單字採封存，不永久刪除。遵守領域文件的顯示、自評與時區規則。
- 不提供官方 JLPT 試題、參考書題目或其他未授權內容；未來資料來源也不可直接匯入或重製受著作權保護的題目內容。
- 不得直接匯入、重製或使用未授權的官方 JLPT／參考書題目內容。
- 採取小幅、可驗證的修改；文件保持簡潔，行為改變時同步更新。
- 遵循既有命名與格式；尚無慣例時採一致且簡單的做法，避免提前抽象化。
- 新增依賴前說明用途；不要為尚未開發的功能預先安裝套件。
- 個人資料存取必須限制於目前使用者，不信任客戶端提供的擁有者資訊。
- 不提交密碼、金鑰、真實使用者資料或本機資料庫；環境變數範例只能使用假值。
- 後端使用 pytest；優先驗證資料隔離、重複判定、匯入結果與排程規則。第 2 階段前端僅做 TypeScript 檢查、build、手動驗收與 HTTP smoke test，不加入前端測試框架。
- 執行與修改相關且已存在的檢查；回報修改內容、驗證結果及未驗證項目，不宣稱未執行的檢查通過。
- 未經使用者要求，不執行 git commit、git push 或破壞性操作；保留使用者既有修改。

## 第 2 階段檢查

- 啟動方式與依賴用途見 README；使用固定版本容器，避免依賴主機版本。
- 後端：`docker compose exec backend python -m pytest -q`。
- 前端：`docker compose exec frontend npm run typecheck` 與 `docker compose exec frontend npm run build`。
- 整合：`docker compose config --quiet`，確認前端 `/api/health`、資料庫 SELECT 1 與 UTC，以及 db 停止時 backend 仍可啟動。
- `/api/health` 不得連線資料庫；backend 不依賴 db healthy。
- HTTP smoke test 不代表瀏覽器渲染已驗證；遠端 CI 未執行時須明確回報。

## 第 3 階段檢查

- 依 [認證規格](docs/authentication.md) 驗證密碼、CSRF、固定 Session 期限與目前使用者隔離；首頁必須公開。
- pytest 前執行 `docker compose --profile test up --build -d --wait backend db-test`，確保 backend 與測試資料庫均已健康；測試使用獨立 PostgreSQL，禁止指向開發或正式資料庫。
- users schema 透過 migration 管理；啟動 app 不自動建表或升級資料庫。
- 沿用前端 TypeScript、build、手動驗收及 HTTP smoke，不新增前端測試框架。
- 保留第 2 階段 health 不依賴 db 的驗收；本階段不建立單字表或實作學習功能。

## 第 4 階段檢查

- 已確認規則見 [單字規格](docs/words.md)；本階段可建立 words 與個人 CRUD／封存，不加入其他學習功能。
- pytest 使用 `docker compose exec backend python -m pytest -q -k 'not concurrent'`；排除既有真正並行註冊測試，不做 migration 降級往返。保留部分唯一索引與一般重複、欄位、隔離及授權測試。
- 保留 typecheck、build、Compose config 與 HTTP health smoke；不加入前端、瀏覽器或截圖自動化，不新增測試套件。手動驗收步驟見 README。
