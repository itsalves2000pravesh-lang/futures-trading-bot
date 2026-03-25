# ================== MODE ==================
MODE = "TESTNET"   # TESTNET / LIVE

# ================== API ==================
API_KEY = "FEZijsAktr8hT5xC24PBhVajZTEgKUL1wGTmUaOz5ukPQ8CHKJVO8pcmi7Yi4mpl"
API_SECRET = "8nCiy0nCrrfOJ3KoTr46Lmx1Wy8ub1cWbDctj8k82d8i9ZfK4Ihb8xM8Z1NS0ASF"

# ================== TELEGRAM ==================
TELEGRAM_TOKEN = "7715094998:AAHXfBmr12bdfGix23mVZClH_4KFD41q32s"
CHAT_ID = "5587005831"

# ================== IMPORTS ==================
from binance.client import Client
import pandas as pd
import ta
import time
import requests
import threading

# ================== CLIENT ==================
client = Client(API_KEY, API_SECRET)

if MODE == "TESTNET":
    client.FUTURES_URL = "https://testnet.binancefuture.com/fapi"
    print("🧪 TESTNET MODE")
else:
    print("💰 LIVE MODE")

# ================== CONFIG ==================
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVAL = "15m"
RISK_PER_TRADE = 0.018
MAX_RISK_TOTAL = 0.035
LEVERAGE = 10

balance = 50
peak_balance = 50

positions = {sym: None for sym in SYMBOLS}
last_heartbeat = time.time()

BOT_ACTIVE = True

# ================== TELEGRAM SEND ==================
def send(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": msg}
        )
    except:
        pass

# ================== TELEGRAM CONTROL ==================
def telegram_control():
    global BOT_ACTIVE
    last_update_id = None

    while True:
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
            res = requests.get(url).json()

            if "result" in res:
                for update in res["result"]:
                    uid = update["update_id"]

                    if last_update_id is None or uid > last_update_id:
                        last_update_id = uid

                        if "message" in update:
                            text = update["message"].get("text", "")

                            if text == "/start":
                                BOT_ACTIVE = True
                                send("✅ Bot STARTED")

                            elif text == "/stop":
                                BOT_ACTIVE = False
                                send("🛑 Bot STOPPED")

                            elif text == "/status":
                                send(f"📊 Balance: {balance:.2f}\nActive: {BOT_ACTIVE}")

        except:
            pass

        time.sleep(5)

threading.Thread(target=telegram_control, daemon=True).start()

# ================== DATA ==================
def get_data(symbol):
    df = pd.DataFrame(client.futures_klines(symbol=symbol, interval=INTERVAL, limit=120))
    df.columns = ["t","o","h","l","c","v","ct","q","n","tbb","tbq","i"]
    df[["c","o","h","l","v"]] = df[["c","o","h","l","v"]].astype(float)
    return df

def indicators(df):
    df["ema"] = ta.trend.EMAIndicator(df["c"], 50).ema_indicator()
    df["rsi"] = ta.momentum.RSIIndicator(df["c"]).rsi()
    df["atr"] = ta.volatility.AverageTrueRange(df["h"], df["l"], df["c"]).average_true_range()
    df["vol_avg"] = df["v"].rolling(20).mean()
    return df

# ================== FILTERS ==================
def whale(df):
    return df["v"].iloc[-1] > df["vol_avg"].iloc[-1] * 1.8

def momentum(df):
    return df["c"].iloc[-1] > df["c"].iloc[-4]

def clean_candle(df):
    body = abs(df["c"].iloc[-1] - df["o"].iloc[-1])
    rng = df["h"].iloc[-1] - df["l"].iloc[-1]
    return rng > 0 and (body / rng) > 0.5

# ================== SIGNAL ==================
def signal(df):
    price = df["c"].iloc[-1]
    ema = df["ema"].iloc[-1]
    rsi = df["rsi"].iloc[-1]

    if (price > ema and 35 < rsi < 65 and whale(df) and momentum(df) and clean_candle(df)):
        return "BUY"
    return None

# ================== ORDERS ==================
def buy(symbol, qty):
    return client.futures_create_order(symbol=symbol, side="BUY", type="MARKET", quantity=round(qty, 3))

def sell(symbol, qty):
    return client.futures_create_order(symbol=symbol, side="SELL", type="MARKET", quantity=round(qty, 3))

# ================== MAIN ==================
print("🔥 ELITE BOT STARTED 🔥")

while True:
    try:
        for sym in SYMBOLS:

            if not BOT_ACTIVE:
                continue

            df = indicators(get_data(sym))
            price = df["c"].iloc[-1]
            atr = df["atr"].iloc[-1]

            # DRAWDOWN CONTROL
            if balance < peak_balance * 0.75:
                print("⚠️ Drawdown hit, paused")
                continue

            # ENTRY
            if positions[sym] is None:
                sig = signal(df)

                if sig == "BUY":
                    risk_amt = balance * RISK_PER_TRADE
                    sl = price - 2.5 * atr

                    if (price - sl) > 0:
                        qty = (risk_amt / (price - sl)) * LEVERAGE

                        buy(sym, qty)

                        positions[sym] = {
                            "entry": price,
                            "sl": sl,
                            "qty": qty,
                            "highest": price,
                            "trail": False,
                            "scaled": False,
                            "risk_used": RISK_PER_TRADE
                        }

                        msg = f"📈 BUY {sym} @ {price:.2f}"
                        print(msg)
                        send(msg)

            # MANAGEMENT
            else:
                pos = positions[sym]

                if price > pos["highest"]:
                    pos["highest"] = price

                # Activate trailing
                if not pos["trail"] and price > pos["entry"] + 0.8 * atr:
                    pos["sl"] = pos["entry"]
                    pos["trail"] = True

                # Smart trailing
                if pos["trail"]:
                    profit_move = pos["highest"] - pos["entry"]

                    if profit_move > 2 * atr:
                        trail = 0.4 * atr
                    elif profit_move > 1 * atr:
                        trail = 0.6 * atr
                    else:
                        trail = 0.9 * atr

                    recent_low = df["l"].iloc[-4:].min()
                    pos["sl"] = max(pos["sl"], pos["highest"] - trail, recent_low)

                # Scaling
                if (not pos["scaled"] and price > pos["entry"] + 1.2*atr and momentum(df)):
                    add_risk = min(RISK_PER_TRADE, MAX_RISK_TOTAL - pos["risk_used"]) * balance

                    if add_risk > 0 and (price - pos["sl"]) > 0:
                        add_qty = (add_risk / (price - pos["sl"])) * LEVERAGE
                        buy(sym, add_qty)

                        pos["qty"] += add_qty
                        pos["risk_used"] += add_risk / balance
                        pos["scaled"] = True

                        print(f"{sym} scaled")

                # EXIT
                if price <= pos["sl"]:
                    pnl = (price - pos["entry"]) * pos["qty"]
                    balance += pnl
                    peak_balance = max(peak_balance, balance)

                    sell(sym, pos["qty"])

                    msg = f"❌ EXIT {sym} | PnL: {pnl:.2f} | Balance: {balance:.2f}"
                    print(msg)
                    send(msg)

                    positions[sym] = None

        # HEARTBEAT
        if time.time() - last_heartbeat > 60:
            print(f"❤️ Alive | Balance: {balance:.2f} | Active: {BOT_ACTIVE}")
            last_heartbeat = time.time()

        time.sleep(10)

    except Exception as e:
        print("Error:", e)
        time.sleep(10)