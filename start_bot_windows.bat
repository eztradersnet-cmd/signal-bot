@echo off
REM Double-click to run the bot. Fill in your token and chat id below first.
set TELEGRAM_TOKEN=PASTE_TOKEN_HERE
set TELEGRAM_CHAT_ID=PASTE_CHAT_ID_HERE
set RISK_PCT=1
set ACCOUNT_SIZE=200000
cd /d "%~dp0"
pip install -r requirements.txt
python bot.py --test
python bot.py
pause
