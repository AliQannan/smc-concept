"""SMC crypto signal bot: alerts only, never places orders."""
import logging
import os
import time

import requests


log = logging.getLogger(__name__)
# Binance API configuration & credentials
API = "https://data-api.binance.vision"
API_KEY = "8kOTx7V96c8FDa2kxGI9OFuc7A6ofp8VIVUbdwrpxBYlvnwSbq5gRTgCNTa"
API_SECRET = "Xj15wrPbcz9FJjM1qU4zeBhRCmrc1tD6JAmyg3IHyXS7Qv3U1veFt5okMpuq5hmc"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
INTERVAL = "15m"
SWING = 3
RR = 2.0
POLL = 60

# Telegram Bot Details
TOKEN = "7892171761:AAFTAgpRJNLOGVU217Y2yZGjT7Vw7Nunt_c"
CHAT_ID = "-1002449588508"
def fetch_candles(symbol):
    r = requests.get(f"{API}/api/v3/klines",
                     params={"symbol": symbol, "interval": INTERVAL, "limit": 300}, timeout=15)
    r.raise_for_status()
    now = time.time() * 1000
    # keep closed candles only (k[6] = close time)
    return [{"t": k[0], "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4])}
            for k in r.json() if k[6] < now]


def is_swing(c, i, key, pick):
    window = c[i - SWING:i + SWING + 1]
    return c[i][key] == pick(x[key] for x in window)


def build_signal(c, side, start, end, kind):
    """Find an FVG and order block inside the impulse leg c[start..end]."""
    long = side == "BUY"
    for i in range(end, start + 1, -1):
        gap = c[i]["l"] > c[i - 2]["h"] if long else c[i]["h"] < c[i - 2]["l"]
        if not gap:
            continue
        # order block: last opposite-colour candle before the gap
        for j in range(i - 2, max(start - 1, 0) - 1, -1):
            opposite = c[j]["c"] < c[j]["o"] if long else c[j]["c"] > c[j]["o"]
            if opposite:
                entry = c[j]["h"] if long else c[j]["l"]
                stop = c[j]["l"] if long else c[j]["h"]
                risk = abs(entry - stop)
                if risk == 0:
                    return None
                target = entry + RR * risk if long else entry - RR * risk
                return {"side": side, "kind": kind, "entry": entry, "stop": stop,
                        "target": target, "time": c[end]["t"]}
    return None


def analyze(c):
    """Return a signal only if the LAST closed candle broke structure."""
    high = low = None  # (index, price) of the latest unbroken swing
    trend = 0
    last = len(c) - 1
    for i in range(2 * SWING, len(c)):
        p = i - SWING  # swing is confirmed SWING candles later
        if is_swing(c, p, "h", max):
            high = (p, c[p]["h"])
        if is_swing(c, p, "l", min):
            low = (p, c[p]["l"])
        if high and c[i]["c"] > high[1]:
            kind = "BOS" if trend == 1 else "CHoCH"
            if i == last and low:
                return build_signal(c, "BUY", low[0], i, kind)
            trend, high = 1, None
        elif low and c[i]["c"] < low[1]:
            kind = "BOS" if trend == -1 else "CHoCH"
            if i == last and high:
                return build_signal(c, "SELL", high[0], i, kind)
            trend, low = -1, None
    return None


def notify(text):
    log.info(text.replace("\n", " | "))
    if not (TOKEN and CHAT_ID):
        return
    try:
        r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                          json={"chat_id": CHAT_ID, "text": text}, timeout=15)
        if not r.ok:
            log.error("Telegram error %s", r.status_code)
    except requests.RequestException as e:
        log.error("Telegram failed: %s", type(e).__name__)  # never log the token


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    notify(f"SMC bot started: {', '.join(SYMBOLS)} ({INTERVAL})")
    sent = {}
    while True:
        for symbol in SYMBOLS:
            try:
                s = analyze(fetch_candles(symbol))
                if s and sent.get(symbol) != s["time"]:
                    sent[symbol] = s["time"]
                    notify(f"{s['side']} {symbol} ({INTERVAL}) - {s['kind']}\n"
                           f"Entry (order block): {s['entry']:.8g}\n"
                           f"Stop loss: {s['stop']:.8g}\n"
                           f"Take profit: {s['target']:.8g}\n"
                           "Not financial advice.")
            except Exception:
                log.exception("Error while checking %s", symbol)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
