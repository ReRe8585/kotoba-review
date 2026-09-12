# kotoba-review

協助中文母語日文學習者整理散落在講義、考古題與日常生活中的單字，並透過間隔重複安排複習。

目前為規劃階段，尚無可執行的應用程式。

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
