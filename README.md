## BidBot - 台灣法拍屋通知機器人（Telegram Bot）

### 簡介
BidBot 是一個 Telegram 機器人，用於自動追蹤台灣法院公告的法拍屋資訊，並每日推播最新增列的案件摘要到你的聊天視窗。

### 功能
- 使用 `schedule` 每日排程（預設台北時間 09:00）
- 以 `requests` + `BeautifulSoup4` 進行資料爬取
- 以 `python-telegram-bot` 發送 Telegram 通知
- 以 `data.json` 緩存已通知案件，避免重複推播
- 環境變數設定：`BOT_TOKEN`, `CHAT_ID`，可選 `RUN_AT`
- 內建 Railway 佈署設定（`Procfile`, `requirements.txt`）

### 需求
- Python >= 3.10

### 本地執行
1. 下載專案並進入目錄。
2. 建議建立並啟用虛擬環境。
3. 安裝相依：
   ```bash
   pip install -r requirements.txt
   ```
4. 設定環境變數：
   ```bash
   export BOT_TOKEN=你的_Telegram_Bot_Token
   export CHAT_ID=你的_chat_id
   # 可選：設定每日執行時間（台北時區 HH:MM）
   export RUN_AT=09:00
   ```
5. 啟動：
   ```bash
   python app.py
   ```

### Railway 佈署
1. 將此專案推到 GitHub。
2. 在 Railway 建立新專案並連結此 Repo。
3. 在專案環境變數中設定 `BOT_TOKEN`, `CHAT_ID`,（可選）`RUN_AT`。
4. Railway 會使用 `Procfile` 啟動：
   ```
   worker: python app.py
   ```
5. 佈署後可在 Logs 檢視排程與每日訊息。

### 備註
- 法拍公告網站結構可能變動，如需可調整 `crawler.py` 的選擇器與解析邏輯。
- 若要重置狀態，可刪除 `data.json`。