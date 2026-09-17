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

單字詳情 drawer 以主摘要（日文詞彙、獨立讀音、中文意思）及補充資訊分區，欄位名稱小而淡、內容大而深。沒有值的選填欄位隱藏；短欄位桌機兩欄、窄螢幕單欄，例句／筆記保留空白與換行，標籤採 chip。固定 header 的 X 按鈕標示「關閉單字詳情」，固定 footer 保留編輯與封存；內容獨立捲動，不改變資料或操作規則。

## 範圍與驗證

沿用既有套件，不新增 tags 表、永久刪除、分析、題目或內建內容。表單提供本人既有標籤點選及自由新增，不做標籤管理或篩選。第 5 階段加入下列 CSV 匯入，第 6 階段加入最小複習。

執行 PostgreSQL pytest、migration upgrade/check、TypeScript、build、Compose config 與 HTTP health smoke。不執行 migration 降級往返或真正並行新增測試；不新增前端／瀏覽器自動化及測試套件。測試 fixture 依序清 review_history、words、users。手動驗收見 README。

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

## 第 6 階段最小複習

### 排程與資料

migration `6b23cd45ef67` 新增 words.review_stage（0–6，預設 0）、next_review_at（UTC，預設 now()）、last_reviewed_at（UTC，可為 null），保留既有資料且立即到期。新建單字（包括沿用既有匯入建立的單字）使用同一預設值；未封存到期查詢有 (user_id, next_review_at, id) 部分索引。

review_history 保存 id、user_id → users、word_id → words、reviewed_at、meaning_recalled（boolean）與 reading_recalled（nullable boolean），不保存暫存輸入或建立 review session table。不提供歷史管理 API；第 7 階段僅提供統計與最近活動讀取。封存單字保留所有歷史。

只選本人未封存且 next_review_at <= 現在時間的單字，按 next_review_at ASC、id ASC，固定上限 20。一次讀取不改排程。任一需回想項目未記得，review_stage = 0 並於作答起 24 小時後到期；全部記得升階，最高 6，六階依序為 1、3、7、14、30、60 天。term 不含漢字時，即使 reading 有值也僅看 meaning_recalled，reading_recalled 必須為 null。每天固定 24 小時，不採曆日計算。

PATCH 後正規化的 term、reading 或 meaning 有改變，重設 stage = 0、立即到期；metadata 與答案值未變不重設。last_reviewed_at 保留實際作答時間。CRUD 原回應欄位不變，不能由前端寫入排程欄位。

### REST API

`GET /api/reviews/due` 不接受查詢參數，回傳目前總待複習數與最多 20 筆卡片：

```json
{"total_due": 21, "words": [{"id": 1, "term": "食べる", "reading": "たべる", "meaning": "吃", "reading_eligible": true, "review_token": "opaque-signed-snapshot"}]}
```

答案隨卡片傳至前端，但揭示前不呈現在畫面或可近用樹中；不作自動判分。review_token 是伺服器以 SECRET_KEY 簽署的答案／排程快照，不能自行產生或替代登入。metadata 編輯不使卡片失效。

`POST /api/reviews/{word_id}` 使用 Session 與 X-CSRFToken，JSON 恰好包含：

```json
{"meaning_recalled": true, "reading_recalled": false, "review_token": "opaque-signed-snapshot"}
```

自評必須是 JSON boolean；term 不含漢字的單字必須傳 reading_recalled: null；資格由後端判定，不能提交 reading_eligible。拒絕 user_id、owner_id、暫存答案及其他欄位。201 回應：

```json
{"review": {"review_stage": 0, "next_review_at": "2026-09-17T08:00:00+00:00", "reviewed_at": "2026-09-16T08:00:00+00:00", "meaning_recalled": true, "reading_recalled": false, "reading_eligible": true}}
```

未登入 JSON 401（缺 CSRF 寫入可能先回 400），他人與不存在 ID 均 404，格式／自評錯誤 400。封存、未到期、卡片快照失效或重複提交均 409 `review_stale`，前端只提示「這張卡片已更新或不再待複習，請重新載入待複習單字。」，不追加斷線說明、不自動重送；資料庫錯誤沿用 503。個人成功與失敗回應均 no-store；請求沿用 16 KiB 上限。

提交時先鎖定本人 word row，再核對到期與快照；單字編輯、封存採同一 row lock。作答時間採取得鎖後的 UTC 時間；寫入 history 與 schedule 為同一交易。重複提交即使等到下次到期，也因快照過時而被拒絕。中途離開只放棄本機未作答狀態，已提交資料保留。

### 前端與驗證

登入後以固定置頂導覽列切換個人單字、複習與學習進度頁面，帳號資訊及登出位於導覽列。採原生 hash 導覽（#words／#reviews／#progress），支援重新整理與瀏覽器上一頁／下一頁，不新增套件。開始前使用最大寬 720px 的置中介紹「先回想，再看答案」與三步驟說明，搭配單張「今日待複習」狀態卡；數量沿用 API 回傳的總待複習數（不限於本輪 20 筆，不改成曆日篩選）。有資料時顯示本輪最多 20 筆、開始複習及重新整理；0 筆時顯示新增單字提示並只保留重新整理。按開始時再次取得最新卡片，以等寬 toolbar 顯示目前筆數／本輪總數、已完成進度與結束複習。移除頁面標題及外層卡片，主卡最大寬 760px、高 460px，長內容可捲動；正面置中顯示醒目的日文詞彙，不提供讀音或意思輸入欄位。按卡片內帶分隔線 footer 的「顯示答案 →」後顯示完整答案並自評。背面維持相同尺寸及 footer，以 2×2 等尺寸按鈕呈現四個選項；詞彙不含漢字時只有兩個意思選項。

詞彙含漢字時自評為「都想不起來／只記得意思／只記得讀音／意思和讀音都記得」；詞彙不含漢字時（即使 reading 有值）為「想不起意思／記得意思」。提交成功換下一張並回到正面。不收集、傳送、儲存或分析使用者的回想文字。

CSS 3D transform 翻面，隱藏面不掛載內容並設 aria-hidden，避免 Tab 或螢幕閱讀器重複存取；減少動態效果偏好直接切換。完成顯示本輪完成數及各自評數量，重新取得剩餘數量，有剩餘時可「繼續複習」。重新載入開始新一輪；斷線時明示最後一次提交可能已儲存，不自動重試。

pytest 覆蓋到期、上限／排序、六段間隔／封頂、失敗重設、meaning-only、隔離／CSRF、過時提交、編輯重設、封存保留歷史、中途離開及舊資料向前升級。CI 沿用全套 pytest 與前端檢查，不加套件或瀏覽器自動化。桌機／窄螢幕、鍵盤、螢幕閱讀器與減少動態效果的手動驗收見 README。

## 第 7 階段最小進度分析

migration `7c34de56fa78` 新增 review_history.reading_eligible nullable boolean，無預設值、不回填舊紀錄。true 時 reading_recalled 必須非 null；false 時必須 null，以 CHECK 約束保障；null 資格保留舊 reading_recalled。新作答以既有 has_kanji 判斷當下正規化詞彙（CJK 漢字、々、〆、〇），寫入不可變的資格；卡片回傳 reading_eligible 供前端顯示兩個或四個按鈕。更新前的卡片 token 失效，需重新載入。

`GET /api/progress?range=7d`，range 僅接受 7d（預設）、30d、all；未知或重複參數回 400。Session 未登入回 JSON 401；成功及失敗均 no-store。不接受使用者 ID。使用帳號 timezone 的曆日，區間 `[from, as_of)`，all 的 from 為 null。7 天指今天及前 6 天，30 天指今天及前 29 天；畫面標示「含今天，截至目前」。

回應欄位：

- range、timezone、from、as_of：期間與 ISO UTC 邊界。
- active_words：本人未封存單字數；due_words：其中 next_review_at <= as_of 的筆數；兩者不受期間限制。
- review_count：期間本人 history 總數，包含封存與同一單字多次作答。
- meaning_recall、reading_recall：各含 recalled、total、rate（0–1；無分母為 null）。意思分母是全部 history；讀音只計 reading_eligible=true；分子是其中 recalled=true。前端百分比一位小數並顯示分子／分母。
- reading_unknown_count：期間資格為 null 的舊紀錄數，僅供說明讀音排除，仍納入意思及完成次數。
- recent_reviews：期間最近 10 筆，依作答時間及 id 倒序；含 id、word_id、目前 term、archived、reviewed_at、meaning_recalled、reading_recalled、reading_eligible。不因後續編輯改寫歷史判定。

前端使用 #progress 獨立頁，五項指標與最近活動表；無紀錄顯示空狀態、讀音分母 0 顯示尚無資料；只有封存單字時目前數量為 0，歷史照常顯示。載入與錯誤不顯示成零值，支援重新整理、鍵盤與窄螢幕。不新增圖表、快取、背景工作或統計歷史表。

pytest 覆蓋分母、舊資格、封存、目前詞彙、最近 10 筆及穩定排序、台北午夜與兩端區間邊界、認證／隔離／CSRF、非漢字有讀音的意思自評與 migration 資料保留。沿用 CI 與手動驗收，不加入新框架。
