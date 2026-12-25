from binance import Client
import pandas as pd
import requests
import time
from datetime import datetime, timedelta
import threading

# Binance API credentials
api_key = '8kOTx7V96c8FDa2kxGI9OFuc7A6ofp8VIVUbdwrpxBYlvnwSbq5gRTgCNTa'
api_secret = 'Xj15wrPbcz9FJjM1qU4zeBhRCmrc1tD6JAmyg3IHyXS7Qv3U1veFt5okMpuq5hmc'

# Telegram Bot Details
bot_token = '7892171761:AAFTAgpRJNLOGVU217Y2yZGjT7Vw7Nunt_c'  # Replace with your Telegram bot token
chat_id = '-1002449588508'  # Replace with your Telegram chat ID


# Initialize Binance Client
client = Client(api_key, api_secret)

# List to store tracked coins
tracked_coins = []
tracked_coins_lock = threading.Lock()

# Configuration
take_profit_percentages = [0.04, 0.08, 0.12]
max_coins_per_day = 3
analysis_interval = 5 * 3600  # 5 hours in seconds

def send_to_telegram(message):
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {'chat_id': chat_id, 'text': message, 'parse_mode': 'Markdown'}
        requests.post(url, data=payload)
    except Exception as e:
        print(f"Telegram error: {e}")

def get_current_price(symbol):
    try:
        avg_price = client.get_avg_price(symbol=symbol)
        return float(avg_price['price'])
    except Exception as e:
        print(f"Price error for {symbol}: {e}")
        return None

def analyze_smc(symbol):
    try:
        klines = client.get_klines(symbol=symbol, interval='1h', limit=50)
        data = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_asset_volume', 'trades', 
            'taker_buy_base', 'taker_buy_quote', 'ignore'
        ]).astype(float)
        
        bos_up = data['close'].iloc[-1] > data['high'].shift(1).iloc[-1]
        fvg_up = max(0, data['low'].iloc[-3] - data['high'].iloc[-2])
        return 5 * bos_up + 3 * (fvg_up > 0)
    except Exception as e:
        print(f"SMC analysis failed: {e}")
        return None

def monitor_coins():
    while True:
        with tracked_coins_lock:
            for coin in tracked_coins[:]:
                symbol = coin['symbol']
                price = get_current_price(symbol)
                
                if price:
                    for i, tp in enumerate(coin['take_profit_prices']):
                        if not coin['tp_hit'][i] and price >= tp:
                            print(f"🎯 TP{i+1} Hit! {symbol} @ ${price:.5f}")
                            send_to_telegram(f"🎯 TP{i+1} Hit! {symbol} @ ${price:.5f}")
                            coin['tp_hit'][i] = True
                    
                    time_diff = datetime.now() - coin['tracking_start_time']
                    if all(coin['tp_hit']) or time_diff > timedelta(hours=48):
                        tracked_coins.remove(coin)
                        send_to_telegram(f"⏳ Tracking ended for {symbol}")
        time.sleep(60)

def find_best_coins():
    symbols = [s['symbol'] for s in client.get_exchange_info()['symbols'] 
               if s['status'] == 'TRADING' and s['symbol'].endswith('USDT')]
    
    best_symbol = None
    best_score = -1
    
    for symbol in symbols:
        with tracked_coins_lock:
            if any(c['symbol'] == symbol for c in tracked_coins):
                continue
        
        price = get_current_price(symbol)
        if not price or price < 0.001:
            continue
            
        score = analyze_smc(symbol)
        if score and score > best_score:
            best_symbol, best_score = symbol, score
    
    return best_symbol

def main_operation():
    daily_counter = 0
    last_reset = datetime.now()
    
    while True:
        if (datetime.now() - last_reset) >= timedelta(hours=24):
            daily_counter = 0
            last_reset = datetime.now()
            send_to_telegram("🔄 Daily counter reset")
        
        if daily_counter < max_coins_per_day:
            best_symbol = find_best_coins()
            
            if best_symbol:
                price = get_current_price(best_symbol)
                if price:
                    tp_prices = [price * (1 + p) for p in take_profit_percentages]
                    
                    with tracked_coins_lock:
                        tracked_coins.append({
                            'symbol': best_symbol,
                            'take_profit_prices': tp_prices,
                            'tp_hit': [False]*3,
                            'tracking_start_time': datetime.now()
                        })
                    
                    message = f"""🚀 New Trade Alert! 🚀
🔶 Symbol: {best_symbol}
💰 Entry Price: ${price:.5f}
🎯 TP1: ${tp_prices[0]:.5f}
🎯 TP2: ${tp_prices[1]:.5f}
🎯 TP3: ${tp_prices[2]:.5f}
🔻 Stop Loss: ${price * 0.92:.5f}
⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""
                    print(f'the best symbole is {best_symbol}')
                    send_to_telegram(message)
                    daily_counter += 1
        
        time.sleep(analysis_interval)
if __name__ == "__main__":
    threading.Thread(target=monitor_coins, daemon=True).start()
    main_operation()