# TradingView version: setup

Same rules as the Telegram bot, drawn on your chart: green/red arrows, a red stop-loss line,
a green take-profit line and a label with the lot size (1% risk on $200k by default).

## 1. Add the indicator to your chart (free TradingView works for this part)
1. Open TradingView, load **EURUSD** (FTMO or OANDA feed) and set the timeframe to **1 hour**.
2. At the bottom of the screen click **Pine Editor**.
3. Delete everything in the editor. Open `ez_breakout_signals.pine`, copy all of it, paste it in.
4. Click **Save** (name it "EZ Breakout Signals"), then **Add to chart**.
5. To change account size, risk %, or your Telegram chat id: click the gear icon next to the
   indicator's name on the chart.

## 2. Send the signals to Telegram (needs a paid TradingView plan with webhooks)
No server or extra service needed: TradingView posts straight to Telegram.

1. Turn on two-factor authentication in TradingView (Settings > Security). Webhooks require it.
2. On the chart, click the **Alert** button (alarm-clock icon) or press Alt + A.
3. **Condition:** choose **EZ Breakout Signals**, then **Any alert() function call**.
4. **Expiration:** set it as far ahead as your plan allows (or "Open-ended").
5. Open the **Notifications** tab, tick **Webhook URL** and paste:
   `https://api.telegram.org/bot<YOUR_TOKEN>/sendMessage`
   Replace `<YOUR_TOKEN>` with your BotFather token, keeping the word `bot` in front of it,
   e.g. `https://api.telegram.org/bot123456:ABC.../sendMessage`.
6. Leave the **Message** box as it is (the script writes the message itself). Click **Create**.

You'll get the BUY/SELL message with entry, stop loss, take profit and lot size when a 1h candle
closes on a signal, plus a ✅ / ❌ message when the trade hits its take profit or stop loss.

**Free TradingView plan?** Skip the webhook. Create the alert the same way and tick
"Notify in app" / "Send email" instead, or just keep using the GitHub bot, which already sends
to Telegram for free.

## Good to know
* Run **either** the GitHub bot **or** the TradingView alert for Telegram, not both, or you'll get
  every signal twice. (They can disagree slightly, because Yahoo and your broker's feed differ a little.)
* Lot size assumes a USD-quoted pair (EURUSD, GBPUSD...). For other markets change "Pip size" and
  "$ per pip for 1 lot" in the settings.
* The alert is tied to the chart's symbol and timeframe when you create it. Make sure that's EURUSD 1h.
