import os
import time
import requests
import pandas as pd
import yfinance as yf

# ==========================================
# 1. TELEGRAM SETTINGS (GitHub Secrets)
# ==========================================
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# ==========================================
# 2. TIMEFRAMES (Minutes: 3m, 5m, 10m, 15m, 30m, 60m=1H, 120m=2H) & NIFTY 100
# ==========================================
TIMEFRAMES = ["3m", "5m", "10m", "15m", "30m", "60m", "120m"]

NIFTY_100_SYMBOLS = [
    "ABB.NS", "ACC.NS", "ADANIENT.NS", "ADANIGREEN.NS", "ADANIPORTS.NS",
    "ADANIPOWER.NS", "AMBUJACEM.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS", "DMART.NS",
    "AXISBANK.NS", "BAJAJ-AUTO.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "BAJAJHLDNG.NS",
    "BANKBARODA.NS", "BEL.NS", "BERGEPAINT.NS", "BHEL.NS", "BPCL.NS",
    "BHARTIARTL.NS", "BOSCHLTD.NS", "BRITANNIA.NS", "CANBK.NS", "CGPOWER.NS",
    "CHOLAFIN.NS", "CIPLA.NS", "COALINDIA.NS", "COLPAL.NS", "DLF.NS",
    "DABUR.NS", "DIVISLAB.NS", "DRREDDY.NS", "EICHERMOT.NS", "GAIL.NS",
    "GODREJCP.NS", "GRASIM.NS", "HCLTECH.NS", "HDFCBANK.NS", "HDFCLIFE.NS",
    "HAVELLS.NS", "HEROMOTOCO.NS", "HINDALCO.NS", "HAL.NS", "HINDUNILVR.NS",
    "ICICIBANK.NS", "ICICIGI.NS", "ICICIPRULI.NS", "ITC.NS", "INDHOTEL.NS",
    "IOC.NS", "IRCTC.NS", "IRFC.NS", "INDUSINDBK.NS", "NAUKRI.NS",
    "INFY.NS", "JSWSTEEL.NS", "JINDALSTEL.NS", "JIOFIN.NS", "KOTAKBANK.NS",
    "LTIM.NS", "LT.NS", "LICI.NS", "LODHA.NS", "M&M.NS",
    "MARUTI.NS", "MAXHEALTH.NS", "MAZDOCK.NS", "NESTLEIND.NS", "NHPC.NS",
    "NMDC.NS", "NTPC.NS", "OBEROIRLTY.NS", "ONGC.NS", "OFSS.NS",
    "PIDILITIND.NS", "PIIND.NS", "PFC.NS", "POWERGRID.NS", "PNB.NS",
    "RECLTD.NS", "RELIANCE.NS", "SBICARD.NS", "SBILIFE.NS", "SRF.NS",
    "MOTHERSON.NS", "SHREECEM.NS", "SIEMENS.NS", "SBIN.NS", "SUNPHARMA.NS",
    "TVSMOTOR.NS", "TCS.NS", "TATACONSUM.NS", "TATAMOTORS.NS", "TATAPOWER.NS",
    "TATASTEEL.NS", "TECHM.NS", "TITAN.NS", "TORNTPHARM.NS", "TRENT.NS",
    "ULTRACEMCO.NS", "UNITDSPR.NS", "VBL.NS", "VEDL.NS", "WIPRO.NS",
    "ZOMATO.NS", "ZYDUSLIFE.NS"
]

# ==========================================
# 3. STRICT SD ARROW LOGIC PARAMETERS
# ==========================================
IMP_RATIO = 0.55
BASE_TOL = 0.45
MIN_FIRST_RANGE_MULT = 1.15


def send_telegram(message: str):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram secrets missing; printing alert:\n" + message)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        r = requests.post(url, data=payload, timeout=15)
        if r.status_code != 200:
            print(f"Telegram Error: {r.text}")
    except Exception as e:
        print(f"Telegram Exception: {e}")


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if df.empty:
        return pd.DataFrame()
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
    ohlc = df.resample(rule).agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last"
    }).dropna()
    return ohlc


def fetch_timeframe_data(symbol: str, tf: str) -> pd.DataFrame:
    if tf in ["5m", "15m", "30m"]:
        df = yf.download(symbol, period="5d", interval=tf, progress=False, auto_adjust=False)
    elif tf == "60m":
        df = yf.download(symbol, period="30d", interval="60m", progress=False, auto_adjust=False)
    elif tf == "3m":
        df_1m = yf.download(symbol, period="5d", interval="1m", progress=False, auto_adjust=False)
        df = resample_ohlc(df_1m, "3min")
    elif tf == "10m":
        df_5m = yf.download(symbol, period="5d", interval="5m", progress=False, auto_adjust=False)
        df = resample_ohlc(df_5m, "10min")
    elif tf == "120m":
        df_60m = yf.download(symbol, period="30d", interval="60m", progress=False, auto_adjust=False)
        df = resample_ohlc(df_60m, "120min")
    else:
        return pd.DataFrame()

    if df is None or df.empty:
        return pd.DataFrame()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    return df


def detect_sd_arrow(df: pd.DataFrame):
    if df is None or len(df) < 26:
        return None

    c3 = df.iloc[-1]
    o3, h3, l3, cl3 = float(c3["Open"]), float(c3["High"]), float(c3["Low"]), float(c3["Close"])
    body3 = abs(cl3 - o3)
    range3 = h3 - l3
    if range3 <= 0 or body3 < range3 * IMP_RATIO:
        return None

    is_bull3 = cl3 > o3
    is_bear3 = cl3 < o3
    imp3_top = max(o3, cl3)
    imp3_bot = min(o3, cl3)

    c_last_bor = df.iloc[-2]
    bor1_top = max(float(c_last_bor["Open"]), float(c_last_bor["Close"]))
    bor1_bot = min(float(c_last_bor["Open"]), float(c_last_bor["Close"]))

    no_full_overlap = (imp3_bot > bor1_bot) or (imp3_top < bor1_top)
    if not no_full_overlap:
        return None

    ranges_all = (df["High"] - df["Low"]).astype(float)

    for bor_count in [1, 2, 3]:
        idx1 = -(bor_count + 2)
        if abs(idx1) + 20 > len(df):
            continue

        c1 = df.iloc[idx1]
        o1, h1, l1, cl1 = float(c1["Open"]), float(c1["High"]), float(c1["Low"]), float(c1["Close"])
        body1 = abs(cl1 - o1)
        range1 = h1 - l1
        if range1 <= 0 or body1 < range1 * IMP_RATIO:
            continue

        avg_slice = ranges_all.iloc[idx1 - 20:idx1]
        avg_range1 = float(avg_slice.mean()) if len(avg_slice) > 0 else 0.0
        strong1 = (avg_range1 <= 0) or (range1 >= avg_range1 * MIN_FIRST_RANGE_MULT)
        if not strong1:
            continue

        bor_candles = [df.iloc[-k] for k in range(2, bor_count + 2)]
        bor_ok = True
        for bc in bor_candles:
            br = float(bc["High"]) - float(bc["Low"])
            if br <= 0 or br >= range1 * 0.50 or br > range1 * BASE_TOL:
                bor_ok = False
                break
        if not bor_ok:
            continue

        base_high = max(float(bc["High"]) for bc in bor_candles)
        base_low = min(float(bc["Low"]) for bc in bor_candles)
        if (base_high - base_low) > range1 * BASE_TOL:
            continue

        is_3rd_bigger = (body3 > body1) and (range3 > range1)
        if not is_3rd_bigger:
            continue

        is_bull1 = cl1 > o1
        is_bear1 = cl1 < o1

        pattern = None
        side = None
        if is_bull1 and is_bull3:
            pattern, side = "RBR", "DEMAND"
        elif is_bear1 and is_bull3:
            pattern, side = "DBR", "DEMAND"
        elif is_bear1 and is_bear3:
            pattern, side = "DBD", "SUPPLY"
        elif is_bull1 and is_bear3:
            pattern, side = "RBD", "SUPPLY"

        if pattern and side:
            return side, pattern, bor_count, base_low, base_high

    return None


def main():
    alerts = []
    for tf in TIMEFRAMES:
        for symbol in NIFTY_100_SYMBOLS:
            try:
                df = fetch_timeframe_data(symbol, tf)
                res = detect_sd_arrow(df)
                if res:
                    side, pattern, bor_cnt, z_low, z_high = res
                    clean_sym = symbol.replace(".NS", "")
                    emoji = "🟢" if side == "DEMAND" else "🔴"
                    alerts.append(
                        f"{emoji} <b>{clean_sym}</b> | <b>{tf}</b> | <b>{pattern}</b> ({side})\n"
                        f"Boring: {bor_cnt} | Zone: {z_low:.2f} - {z_high:.2f}"
                    )
            except Exception as e:
                print(f"Error {symbol} [{tf}]: {e}")
            time.sleep(0.15)

    if alerts:
        header = "<b>📊 SD Arrow Scanner (Nifty 100)</b>\n━━━━━━━━━━━━━━━\n"
        chunk = header
        for item in alerts:
            if len(chunk) + len(item) + 2 > 3800:
                send_telegram(chunk)
                chunk = header
            chunk += item + "\n\n"
        if chunk != header:
            send_telegram(chunk)
    else:
        print("No matching SD arrows found in this run.")


if __name__ == "__main__":
    main()
