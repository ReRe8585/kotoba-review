# 認證與 API

實作見 [auth.py](../backend/app/auth.py) 與 [app factory](../backend/app/__init__.py)。本文件涵蓋公開首頁、帳號、Session、CSRF 與目前使用者；單字／匯入／複習／進度 API 見 [單字規格](words.md)。

## 輸入與帳號

- 註冊 JSON 恰好包含 email、password、password_confirmation；登入恰好包含 email、password。拒絕缺欄、錯誤型別及額外 owner 等欄位。
- Email strip 後 lower，最多 254 字元，使用 email-validator 檢查格式，關閉 deliverability check；不驗證信箱所有權，不合併 `+` 別名或點號。
- 密碼完整符合 `[A-Za-z0-9]{12,32}`；區分大小寫，不 trim／正規化，不接受符號、空白或其他 Unicode，不要求英數混合。
- 註冊確認密碼必須完全相同，前後端均比對；確認值不儲存。Werkzeug scrypt 儲存 salted hash，驗證使用 check_password_hash，API 不回傳 hash。
- users.email 由 DB unique 約束保護，註冊遇唯一衝突 rollback 後回 409；註冊不自動登入。
- timezone 預設 Asia/Taipei；沒有 Email 驗證、忘記密碼、OAuth、角色權限、登入限流或帳號設定 API。

## REST API

user 回應固定為 `{id, email, timezone}`；expires_at 為 Unix 秒。

| Method / path | 認證與 request | 成功 response | 主要錯誤 |
| --- | --- | --- | --- |
| GET /api/health | 公開，無 request body | 200 `{"status":"ok"}` | 不查 DB 或 Session 身分。 |
| GET /api/auth/csrf | 公開，無 request body | 200 `{csrf_token}` | token 用於後續寫入。 |
| POST /api/auth/register | 公開＋CSRF；上述三個 JSON 欄位 | 201 `{user}` | 400 invalid_credentials／password_mismatch；409 email_exists。 |
| POST /api/auth/login | 公開＋CSRF；email、password | 200 `{user, expires_at}` | 400 invalid_credentials，帳號不存在與密碼錯誤使用相同訊息。 |
| POST /api/auth/logout | 公開＋CSRF；前端送 `{}`，後端忽略 body | 204，無 body | 冪等，不查 DB。 |
| GET /api/me | Session 登入 | 200 `{user, expires_at}` | 401 authentication_required，不 redirect。 |

錯誤格式為 `{"error":{"code":"...","message":"..."}}`。全部 POST 仍須有效 CSRF，失敗回 400 csrf_failed；SQLAlchemy 錯誤 rollback 後回 503 database_unavailable，不向 client 暴露 SQL 或連線資訊。一般 request body 上限 16 KiB，超限由 HTTP handler 回 413 request_failed。認證與 me 回應均 no-store；health 不在此快取規則中。

## Session Cookie 與 CSRF

- 同源 fetch 使用 `credentials: same-origin`，登入 token 不存 localStorage。Cookie 為 HttpOnly、SameSite=Lax；正式 HTTPS 需啟用 Secure，現有 Compose 固定 false。
- 使用 Flask 簽章 Cookie Session，不是加密資料或 server-side Session table。成功登入清除舊 Session，寫入 Flask-Login 身分、permanent Cookie 與 auth_expires_at；不提供 remember me。
- `PERMANENT_SESSION_LIFETIME=24h`、`SESSION_REFRESH_EACH_REQUEST=false`；user loader 先查絕對期限再查使用者，取得 CSRF token 即使重新簽 Cookie 也不延長認證。
- 前端每次寫入前 GET token，再放 X-CSRFToken；Flask-WTF 全域保護 POST／PATCH，登入清除 Session 後舊 token 失效。測試不關閉 CSRF。
- 登出清除目前瀏覽器 Cookie，不影響其他瀏覽器；沒有 auth_version 或伺服器撤銷，登出前複製的 Cookie 在原期限內仍有效。

## 個人資料授權

me 忽略 client 聲稱的 owner。單字建立由 current_user 指定 user_id，單筆讀／改／封存同時限制資源 ID 與 owner；他人與不存在皆回 404。CSV、tags、到期與進度也限制目前使用者，history join 額外驗證 word owner。這是應用層隔離，沒有 PostgreSQL RLS。

個人 GET 未登入回 JSON 401；POST／PATCH 若 CSRF 先失敗可回 400。首頁及介紹公開，登入狀態讀取失敗仍可閱讀。

## 驗證

[test_auth.py](../backend/tests/test_auth.py) 涵蓋密碼、Email unique／rollback、CSRF、Cookie 設定與篡改、固定期限、身分隔離與 Cookie-only 登出限制；單字與其他資源隔離在各功能測試中驗證。migration 測試是向前 upgrade／check，不做 downgrade roundtrip。攜帶登入 Cookie 的 health 測試禁止 DB connection。

執行結果與瀏覽器手動清單統一記錄於 [開發與驗收紀錄](development-plan.md)，不以 HTTP smoke 代替畫面驗收。
