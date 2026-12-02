# Put the bot live on Telegram

## Step 1: Make the Telegram bot (5 minutes, on your phone)
1. In Telegram, search **@BotFather**, tap Start, send `/newbot`.
2. Pick a name (e.g. "Wes FTMO Signals") and a username ending in `bot`.
3. BotFather replies with a **token** like `7012345678:AAH...`. Keep it private.
4. Open your new bot and send it `hi`.
5. In a browser open `https://api.telegram.org/bot<TOKEN>/getUpdates` (paste your token in place of `<TOKEN>`).
   Find `"chat":{"id":123456789` and copy that number. That is your **chat id**.
   (Want signals in a group or channel? Add the bot there, post a message, and use that id; it starts with `-`.)

## Step 2: Pick where it runs

### Option A (recommended): free on GitHub, runs 24/7 even when your computer is off
1. Make a free account at github.com.
2. Click **+ > New repository**, name it `signal-bot`, choose **Private**, create it.
   (Hourly checks use roughly 600 of the 2,000 free GitHub Actions minutes a private repo gets
   each month. Your token stays hidden in Secrets.)
3. Click **uploading an existing file**, drag in everything from this folder **including the
   `.github` folder**, and click Commit. (If the `.github` folder doesn't upload, click
   Add file > Create new file, name it `.github/workflows/signals.yml`, and paste that file's text.)
4. Go to **Settings > Secrets and variables > Actions > New repository secret** and add:
   * `TELEGRAM_TOKEN` = your token
   * `TELEGRAM_CHAT_ID` = your chat id
5. Optional, on the **Variables** tab: `RISK_PCT` (default 1.0), `ACCOUNT_SIZE` (default 200000),
   `SYMBOL` (default EURUSD=X), `MODE` (default high_winrate).
6. Go to **Actions**, enable workflows if asked, open **signals > Run workflow**, tick
   "Send a test message only", and run it. You should get "Signal bot connected" in Telegram.
7. Done. It checks 4 minutes after every hourly candle, Sunday to Friday. GitHub sometimes starts
   scheduled runs 5 to 20 minutes late, so a signal can arrive a bit after the candle closes.
   A red X in the Actions tab means a run failed; click it to see why.

### Option B: on your own computer (must stay on and awake)
1. Install Python from python.org (Windows: tick "Add Python to PATH").
2. Open `start_bot_windows.bat` (Windows) or `start_bot_mac.command` (Mac) in a text editor and
   paste your token and chat id where it says `PASTE_..._HERE`. Save.
3. Double-click it. It sends a test message, then keeps running. Closing the window stops it.

## What a signal looks like
```
🔴 SELL EURUSD  (1h, high_winrate)
Entry: 1.22904
Stop loss: 1.23455
Take profit: 1.22629
Size: 3.63 lots = $2,000 risk (55.1 pip stop)
Signal candle (open time): 2018-02-07 15:00
```
Place the stop loss and take profit with the order. It's a market order at the current price;
if price has already moved a lot since the candle closed, skip the trade.
