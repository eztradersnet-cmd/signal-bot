#!/bin/bash
# Double-click to run the bot (Mac). Fill in your token and chat id below first.
export TELEGRAM_TOKEN=PASTE_TOKEN_HERE
export TELEGRAM_CHAT_ID=PASTE_CHAT_ID_HERE
export RISK_PCT=1 ACCOUNT_SIZE=200000
cd "$(dirname "$0")"
pip3 install -r requirements.txt
python3 bot.py --test
caffeinate -i python3 bot.py     # caffeinate keeps the Mac awake while the bot runs
