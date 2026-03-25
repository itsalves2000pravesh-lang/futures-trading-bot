# ================== OVERVIEW ==================
# Phase 4 ELITE Bot (LIVE - Monitoring Enabled + Heartbeat)
# ✅ SAME trading logic (UNCHANGED)
# ✅ Added Flask server for FREE Render deploy
# ✅ Runs 24/7 as Web Service

# ================== FLASK (NEW - DO NOT TOUCH) ==================
from flask import Flask
import threading
import os

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running ✅"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)

# ================== IMPORTS ==================
import pandas as pd
import numpy as np
from binance.client import Client
import ta
import time
import requests

# ================== CONFIG ==================
API_KEY = "RdSTRODUBJbQC22zs79EqH1cpQPu4fPzcswXqSTSbEAbA9kQrjdErpwTxQPcojOr"
API_SECRET = "NbgVstkOxlPZ0i6JKDtgKqo01tv9IXGyDHpbQ3v0aPoFumvskWxALJv0TtAki8aM"
client = Client(API_KEY, API_SECRET)

TELEGRAM_TOKEN = "7715094998:AAHXfBmr12bdfGix23mVZClH_4KFD41q32s"
TELEGRAM_CHAT_ID = "5587005831"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVAL = "15m"
RISK_PER_TRADE = 0.018
MAX_RISK_TOTAL = 0.035
EMA_PERIOD = 50
RSI_LOW = 35
RSI_HIGH = 65

# ================== TELEGRAM ==================
def telegram_message(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": msg})

# ================== DATA ==================
def get_data(symbol, limit=500):
    df = pd.DataFrame(client.get_klines(symbol=symbol, interval=INTERVAL, limit=limit))
    df.columns = ["t","o","h","l","c","v","ct","q","n","tbb","tbq","i"]
    df[["c","o","h","l","v"]] = df[["c","o","h","l","v"]].astype(float)
    return df

# ================== INDICATORS ==================
def apply_indicators(df):
    df["ema"] = ta.trend.EMAIndicator(df["c"], window=EMA_PERIOD).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["c"]).rsi()
    df["atr"] = ta.volatility.AverageTrueRange(df["h"], df["l"], df["c"]).average_true_range()
    df["vol_avg"] = df["v"].rolling(20).mean()
    return df

# ================== SMART FILTERS ==================
def whale_activity(df, i):
    return df["v"].iloc[i] > df["vol_avg"].iloc[i] * 1.8

def momentum(df, i):
    return df["c"].iloc[i] > df["c"].iloc[i-3]

def avoid_stop_hunt(df, i):
    rng = df["h"].iloc[i] - df["l"].iloc[i]
    body = abs(df["c"].iloc[i] - df["o"].iloc[i])
    return rng > 0 and (body / rng) > 0.5

# ================== ADAPTIVE ML ==================
ml_stats = {"wins":0, "losses":0, "recent":[]}
def ml_allow_trade():
    if len(ml_stats["recent"]) < 10:
        return True
    wr = sum(1 for x in ml_stats["recent"] if x>0)/len(ml_stats["recent"])
    return wr >= 0.45

# ================== SIGNAL ==================
def generate_signal(df, i):
    price = df["c"].iloc[i]
    ema = df["ema"].iloc[i]
    rsi = df["rsi"].iloc[i]
    if (price > ema and RSI_LOW < rsi < RSI_HIGH
        and whale_activity(df, i)
        and momentum(df, i)
        and avoid_stop_hunt(df, i)
        and ml_allow_trade()):
        return "BUY"
    return None

# ================== LIVE BOT ==================
positions = {sym: None for sym in SYMBOLS}
balance = 50
last_heartbeat = time.time()

def start_bot():
    global balance, last_heartbeat

    print("🔥 BOT STARTED (RENDER FREE MODE) 🔥")

    while True:
        try:
            for sym in SYMBOLS:
                df = apply_indicators(get_data(sym, limit=100))
                price = df["c"].iloc[-1]
                atr = df["atr"].iloc[-1]

                # ENTRY
                if positions[sym] is None:
                    signal = generate_signal(df, -1)
                    if signal == "BUY":
                        risk_amount = balance * RISK_PER_TRADE
                        sl = price - 2.5 * atr
                        if (price - sl) > 0:
                            qty = risk_amount / (price - sl)
                            positions[sym] = {
                                "entry": price,
                                "sl": sl,
                                "qty": qty,
                                "trail_active": False,
                                "highest": price,
                                "scaled": False,
                                "risk_used": RISK_PER_TRADE
                            }
                            msg = f"💹 {sym} BUY at {price:.2f}"
                            print(msg)
                            telegram_message(msg)

                # POSITION MANAGEMENT
                else:
                    pos = positions[sym]

                    if price > pos["highest"]:
                        pos["highest"] = price

                    if not pos["trail_active"] and price > pos["entry"] + 0.8*atr:
                        pos["sl"] = pos["entry"]
                        pos["trail_active"] = True

                    if pos["trail_active"]:
                        trail = 0.6 * atr
                        pos["sl"] = max(pos["sl"], pos["highest"] - trail)

                    if price <= pos["sl"]:
                        pnl = (pos["sl"] - pos["entry"]) * pos["qty"]
                        balance += pnl
                        msg = f"❌ EXIT {sym} | PnL: {pnl:.2f} | Bal: {balance:.2f}"
                        print(msg)
                        telegram_message(msg)
                        positions[sym] = None

            if time.time() - last_heartbeat > 60:
                print(f"❤️ Alive | Balance: {balance:.2f}")
                last_heartbeat = time.time()

            time.sleep(10)

        except Exception as e:
            print("Error:", e)
            time.sleep(10)

# ================== START EVERYTHING ==================
threading.Thread(target=run_web).start()
start_bot()