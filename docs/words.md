# 第 4 階段：個人單字與封存

所有單字 API 需 Session 登入；只以 current_user 決定擁有者。首頁公開。

## 欄位與正規化

文字先檢查控制字元，再 trim 與 NFC；拒絕 Unicode C 類字元，單行欄位亦拒絕換行。長度按處理後 Unicode 碼點計算。例句、筆記允許 LF（CRLF 統一為 LF）。選填空字串存 null。

| 欄位 | 規則 |
| --- | --- |
| term | 必填，1–100 字元，無內部空白；不限定只能日文 |
| reading | 最多 200 字元，平／片假名、長音符、假名反覆記號；含 CJK 漢字（含擴展、相容漢字）或々〆〇時必填 |
| meaning | 必填，1–500 字元，允許一般內部空白，拒絕換行與控制字元 |
| part_of_speech | 選填，單行最多 30 字元 |
| example、notes | 選填，最多 800 字元，可換行 |
| source | 選填，單行純文字最多 100 字元，不抓取內容 |
| jlpt_level | null 或 N1–N5 |
| tags | JSONB 字串陣列，最多 10 個，每個 trim、NFC 後 1–20 字元，單行，移除完全相同的重複值，不合併大小寫 |

比較鍵以 NFKC 統一全半形，不合併平片假名或英文大小寫。讀音格式以 NFKC 後檢查，允許半形片假名。純假名省略讀音時以詞彙作為比較讀音；其他非漢字詞彙省略時使用空比較值。顯示不補讀音、不使用 ruby、不拼接假名。密碼規則不變。請求限制維持 16 KiB，超限回 JSON 413。

## REST API

- POST /api/words：新增，201，回傳 {word}。
- GET /api/words：回傳 {words, total, page, per_page}；q 字面子字串搜尋詞彙、讀音、中文意思（最多 100 字元，詞彙／讀音以 NFKC 比較鍵搜尋）；archived=false/true；page 1–1000000，per_page 預設 20、最多 100。created_at DESC、id DESC。拒絕未知或重複查詢參數。
- GET /api/words/{id}：本人單筆（含封存），回傳 {word}。
- PATCH /api/words/{id}：局部更新，驗證合併後完整資料，回傳 {word}。
- POST /api/words/{id}/archive：空 JSON 物件，回傳 {word}；重複封存成功且保留原時間。
- GET /api/words/tags：本人所有單字含封存的去重標籤，依 Unicode 碼點固定排序，回傳 {tags}。

未登入 401（缺少 CSRF 的寫入依既有機制可先回 400）；他人／不存在 ID 一律 404。驗證 400 附 error.fields，重複或編輯封存資料 409。拒絕 user_id、owner_id、系統欄位與未知欄位。所有個人回應 no-store；POST/PATCH 保留 CSRF。

封存保留資料、不提供還原、封存資料唯讀；允許重新新增相同單字。未封存 (user_id, normalized_term, normalized_reading) 部分唯一索引保證重複限制；同詞不同讀音允許，不同意思不解除限制。

## 範圍與驗證

沿用既有套件，不新增 tags 表、永久刪除、CSV、複習、分析、題目或內建內容。表單提供本人既有標籤點選及自由新增，不做標籤管理或篩選。

執行 PostgreSQL pytest、migration upgrade/check、TypeScript、build、Compose config 與 HTTP health smoke。不執行 migration 降級往返或真正並行新增測試；不新增前端／瀏覽器自動化及測試套件。測試 fixture 先清 words 再清 users。手動驗收見 README。
