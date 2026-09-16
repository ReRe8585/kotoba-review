# 第 4 階段：個人單字與封存

所有單字 API 需 Session 登入；只以 current_user 決定擁有者。首頁公開。

## 欄位與正規化

文字先檢查控制字元，再 trim 與 NFC；拒絕 Unicode C 類字元，單行欄位亦拒絕換行。長度按處理後 Unicode 碼點計算。例句、筆記允許 LF（CRLF 統一為 LF）。選填空字串存 null。

詞彙與讀音另外採 NFKC 作為新建／編輯的儲存值，轉換後亦檢查長度；API 回傳舊資料時也採 NFKC，因此舊半形片假名會顯示為全形，例如 `ﾎﾟｽﾄ` → `ポスト`。不批次改寫舊資料，不改變既有比較鍵、平片假名區別或封存規則；其他文字與標籤仍維持 NFC。

| 欄位 | 規則 |
| --- | --- |
| term | 必填，1–100 字元，無內部空白；不限定只能日文 |
| reading | 最多 200 字元，平／片假名、長音符、假名反覆記號；含 CJK 漢字（含擴展、相容漢字）或々〆〇時必填 |
| meaning | 必填，1–500 字元，允許一般內部空白，拒絕換行與控制字元 |
| part_of_speech | 選填，單行最多 30 字元 |
| example、notes | 選填，最多 800 字元，可換行 |
| source | 選填，單行純文字最多 100 字元，不抓取內容 |
| jlpt_level | null 或 N1–N5 |
| tags | JSONB 字串陣列，最多 10 個，每個 trim、NFC 後 1–20 字元，單行且禁止包含 ASCII `\|`，移除完全相同的重複值，不合併大小寫 |

比較鍵以 NFKC 統一全半形，不合併平片假名或英文大小寫。讀音格式以 NFKC 後檢查，允許半形片假名。純假名省略讀音時以詞彙作為比較讀音；其他非漢字詞彙省略時使用空比較值。顯示不補讀音、不使用 ruby、不拼接假名。密碼規則不變。一般請求限制維持 16 KiB，超限回 JSON 413；CSV 上傳例外見下節。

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

沿用既有套件，不新增 tags 表、永久刪除、複習、分析、題目或內建內容。表單提供本人既有標籤點選及自由新增，不做標籤管理或篩選。第 5 階段加入下列 CSV 匯入。

執行 PostgreSQL pytest、migration upgrade/check、TypeScript、build、Compose config 與 HTTP health smoke。不執行 migration 降級往返或真正並行新增測試；不新增前端／瀏覽器自動化及測試套件。測試 fixture 先清 words 再清 users。手動驗收見 README。

## 第 5 階段 CSV 匯入

### 檔案格式

標頭必須恰好包含以下九個名稱，大小寫精確，不接受額外空白、缺欄、重複或未知欄位；順序不限。下載範例採此順序：

```csv
term,reading,meaning,part_of_speech,example,notes,tags,jlpt_level,source
```

全部欄位都必須保留，選填內容可留空；必填及所有欄位驗證、正規化與一般新增共用同一函式。CSV tags 儲存格以 `|` 分隔，例如 `動詞|講義`；空白為空陣列。分隔後逐個套用既有 trim、NFC、去重與長度驗證，不忽略中間空標籤（例如 `a||b` 失敗）。JSON API 的 tags 仍為字串陣列，但新增／編輯均禁止單一標籤包含 `|`。既有資料不批次改寫；若舊資料含此字元，編輯時須修正。

只接受 UTF-8，可含開頭 BOM；LF、CRLF 均可。逗號／換行／雙引號以標準 CSV 雙引號引用及 `""` 轉義，不猜測分隔符或其他編碼。CSV 解析不預先修剪非空列內容；例句、筆記允許換行，其他欄位依既有規則拒絕。檔案只供本次解析，不保存上傳檔案或匯入歷史。

真正空行、所有儲存格皆為空白的記錄都略過並計數（包含標頭前空行）。只有部分欄位有值時才執行欄數／領域驗證；儲存格數量不是九個則該列失敗。編碼錯誤、錯誤標頭、不可解析引號、沒有非空資料或超過限制，一律在任何寫入前拒絕整份。

### API 與限制

`POST /api/words/import`：multipart/form-data，僅一個 `file`，不接受其他 form／query 欄位。Session 與 X-CSRFToken 必須有效，擁有者由 current_user 判定，回應 no-store。HTTP 200 表示處理完成（可全部列失敗）；格式錯誤 400、未登入 401、大小／列數超限 413。CSRF 失敗依既有機制回 400。

檔案本體最多 1 MiB（1,048,576 bytes），最多 500 筆非空資料記錄，失敗列亦計入；多行儲存格算一筆。Flask 全域 MAX_CONTENT_LENGTH 保持 16 KiB；在 csrf.init_app 之前註冊的 before_request，針對此 endpoint 使用 Flask 3.1 的 request.max_content_length 設為 1 MiB + 64 KiB（multipart 開銷），不是在 route 解析之後才放寬。route 再有界讀取 file，單獨驗證 1 MiB 檔案上限。

回應包含 summary：total、succeeded、failed、unknown、not_processed、skipped_blank_rows；前五項中 total 等於各狀態筆數之和，空白記錄另計。results 按順序包含 record（標頭後 CSV 記錄序號，含略過記錄）、line（實體起始行）、status，以及成功的 word_id 或失敗的 error（code、message、fields）。多行內容與空行不會使實體行號失準。tags 欄位失敗訊息追加「CSV 標籤請使用 | 分隔，例如：動詞|講義」。

results 新增 row（試算表列號，含標頭及空白列，儲存格內換行不增加列號）。畫面僅顯示「第 N 列 · 成功／失敗」，無額外清單序號；record、line 留作 API 診斷資訊。若標頭前有空白列，row 仍包含它們，record 為 row - 1。例如首列資料含內部換行時，row 可為 2、5、7，line 則為 2、6、8。重複訊息簡化為「已有相同詞彙與讀音的單字。」，但只檢查未封存資料的行為不變。

### Partial success 與交易

完整解析、檢查限制後按檔案順序處理，每列獨立 flush／commit。第一筆合法寫入保留，後續相同鍵回 word_exists；前列驗證失敗不占鍵。與本人既有未封存單字重複也失敗，不覆寫／合併；封存版本與其他使用者資料不阻擋新增。既有部分唯一索引為最終保障，衝突 rollback 該列後繼續。

其他資料庫故障停止處理並回 503：已確認提交的列保留，當列標記 unknown、後續 not_processed，不把任意資料庫錯誤當重複。不保存 SQL 參數或上傳內容至 log。網路中斷／commit 回覆不確定時不自動重試，介面要求先檢查列表再重傳；本階段不模擬系統中斷測試。

### 前端

列表上方「匯入 CSV」開啟獨立 drawer，檔案附近固定顯示「標籤以 | 分隔，例如：動詞|講義」及範例下載；一般單字表單不顯示此 CSV 說明。FormData 使用瀏覽器 boundary，匯入 timeout 為 60 秒；提交時禁止重複點擊與關閉，無自動重送。結果留在當次畫面，可只看失敗／未完成；成功或未知結果會刷新未封存列表及標籤建議，清除搜尋並返回第一頁。沒有背景工作、通知、歷史、匯出、Excel 或 Google Sheets 串接。
