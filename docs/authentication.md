# 第 3 階段：登入與資料隔離

## 範圍

公開首頁與介紹、Email／密碼註冊、登入、登出、CSRF、目前使用者資料。沒有單字表、單字 CRUD、CSV、複習或分析；沒有 Email 驗證、找回密碼、OAuth、角色權限、登入限流與 auth_version。

## 輸入與資料

- 登入只接受 JSON object 的 `email`、`password`；註冊另需 `password_confirmation`，必須是與 password 完全相同的字串，缺少、不一致或型別錯誤回 400，不建立帳號。額外 user_id／owner_id 等欄位回 400。確認密碼不儲存。
- 註冊畫面提供「再次輸入密碼」，送出前先比對；API 仍獨立驗證。密碼規則、兩次密碼不一致、Email 已註冊及其他失敗提示使用紅字，成功提示保持一般文字。
- Email 去前後空白後統一小寫，驗證格式，不做 DNS 或收信驗證，不合併 `+` 別名或點號。
- 密碼長度 12–32 個字元，只接受 ASCII 英文字母 `A–Z`、`a–z` 與阿拉伯數字 `0–9`；全面拒絕其他 Unicode 字元、符號及空白。區分大小寫。前端只提示，後端驗證。密碼使用 Werkzeug scrypt 雜湊，回應不含雜湊。
- users：整數 id 主鍵、email 唯一且非空、password_hash 非空、timezone 預設 Asia/Taipei、created_at 為 timestamptz。PostgreSQL 時區為 UTC。
- 唯一衝突回 409，交易 rollback；不以「先查有沒有」代替資料庫約束。

## API

| Endpoint | 成功 | 錯誤／限制 |
| --- | --- | --- |
| GET /api/health | 200 `{"status":"ok"}` | 公開、不讀 Session 身分或連接資料庫 |
| GET /api/auth/csrf | 200 `{"csrf_token":"..."}` | 公開，no-store |
| POST /api/auth/register | 201 `{"user":{"id":1,"email":"a@example.com","timezone":"Asia/Taipei"}}` | 輸入 400、重複 Email 409；不自動登入 |
| POST /api/auth/login | 200 user 與 expires_at（Unix 秒） | 帳密錯誤統一 400，避免把公開登入入口當作受保護資源 |
| POST /api/auth/logout | 204 | 公開、冪等，不查資料庫，仍須 CSRF |
| GET /api/me | 200 user 與 expires_at | 未登入、Cookie 無效或登入到期：JSON 401，不 redirect |

錯誤格式為 `{"error":{"code":"...","message":"..."}}`。CSRF 失敗回 400 `csrf_failed`；資料庫失敗回 503，不回傳 SQL、帳密或連線字串。認證與 me 回應一律 no-store。

## Cookie、CSRF 與授權

- 前端以同源 `/api` + `credentials: same-origin` 呼叫，Cookie 為 HttpOnly、SameSite=Lax，正式 HTTPS 要啟用 Secure。前端不把 token 放入 localStorage。
- 每次送出 POST 前 GET CSRF token，再放入 X-CSRFToken。註冊、登入與登出都驗證，測試不關閉 CSRF。
- 成功登入清除舊 Session，寫入 Flask-Login 身分、永久 Cookie 與絕對到期時間。期限固定 24 小時且 SESSION_REFRESH_EACH_REQUEST=false；即使 CSRF 操作重新簽發 Cookie，也不能延長認證期限。
- user loader 先驗證期限再查目前使用者。me 忽略前端聲稱的擁有者資訊，不提供任意使用者查詢入口。
- 登出只清除目前瀏覽器 Session；其他瀏覽器不受影響。簽章 Cookie 不是加密資料，也沒有伺服器撤銷；登出前複製的 Cookie 在原到期時間前仍能使用。
- 首頁與介紹不套登入保護；前端登入狀態失敗也保留公開內容。

## 驗收界線

pytest 使用獨立 PostgreSQL，驗證密碼邊界／原樣保存、Email 約束與 rollback、CSRF、Cookie 屬性與篡改、24 小時期限、兩個 client 的 me 身分隔離、單瀏覽器登出、migration 升降級，以及攜帶登入 Cookie 的 health 不查資料庫。

這證明的是目前使用者身分隔離，尚未證明單字資源授權。第 4 階段新增單字時，由後端填入 user_id，所有讀取／更新／封存查詢同時限制資源 id 與目前使用者 id，並新增 A 存取 B 單字被拒絕的測試。

前端執行 typecheck、build 與瀏覽器手動驗收；CI HTTP smoke 不代表瀏覽器渲染通過。正式部署、HTTPS Cookie、跨瀏覽器驗收與遠端 CI 應分別回報實際結果。
