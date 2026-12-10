import os
import json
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
# 3. SD ARROW & 50% MIDPOINT PARAMETERS
# ==========================================
IMP_RATIO = 0.55
BASE_TOL = 0.45
MIN_FIRST_RANGE_MULT = 1.15

MID_TOL_PCT = 0.008  # 50% मध्यबिंदूच्या 0.8% आत किंमत आल्यावर अलर्ट
LOOKBACK_BARS = 80
STATE_FILE =  "sent_alerts.json"


def send_telegram(message: str):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram secrets missing; printing alert:\n" + message)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        r = requests.post(url, data=payload, timeout=15)
        if r.status_code != 200:
            print(f"Telegram Error ({r.status_code}): {r.text}")
        else:
            print("Telegram message sent successfully.")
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


def check_sd_at_index(df: pd.DataFrame, end_idx: int):
    if end_idx < 25 or end_idx >= len(df):
        return None

    c3 = df.iloc[end_idx]
    o3, h3, l3, cl3 = float(c3["Open"]), float(c3["High"]), float(c3["Low"]), float(c3["Close"])
    body3 = abs(cl3 - o3)
    range3 = h3 - l3
    if range3 <= 0 or body3 < range3 * IMP_RATIO:
        return None

    # 3rd impulse candle 50% midpoint
    imp3_mid = l3 + (range3 * 0.5)

    imp3_top = max(o3, cl3)
    imp3_bot = min(o3, cl3)

    c_last_bor = df.iloc[end_idx - 1]
    bor1_top = max(float(c_last_bor["Open"]), float(c_last_bor["Close"]))
    bor1_bot = min(float(c_last_bor["Open"]), float(c_last_bor["Close"]))

    no_full_overlap = (imp3_bot > bor1_bot) or (imp3_top < bor1_top)
    if not no_full_overlap:
        return None

    ranges_all = (df["High"] - df["Low"]).astype(float)

    for bor_count in [1, 2, 3]:
        idx1 = end_idx - (bor_count + 1)
        if idx1 - 20 < 0:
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

        bor_candles = [df.iloc[end_idx - k] for k in range(1, bor_count + 1)]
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
        is_bull3 = cl3 > o3
        is_bear3 = cl3 < o3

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
            zone_ts = str(df.index[end_idx])
            return side, pattern, bor_count, base_low, base_high, zone_ts, imp3_mid

    return None


def find_midpoint_alerts(df: pd.DataFrame):
    if df is None or len(df) < 30:
        return []

    cmp_price = float(df.iloc[-1]["Close"])
    results = []
    start_idx = max(25, len(df) - LOOKBACK_BARS)

    for end_idx in range(len(df) - 1, start_idx - 1, -1):
        res = check_sd_at_index(df, end_idx)
        if not res:
            continue

        side, pattern, bor_cnt, z_low, z_high, zone_ts, imp3_mid = res

        after_slice = df.iloc[end_idx + 1:]
        already_passed_mid = False
        if len(after_slice) > 0:
            if side == "DEMAND":
                if float(after_slice["Low"].min()) < imp3_mid * (1.0 - MID_TOL_PCT):
                    already_passed_mid = True
            elif side == "SUPPLY":
                if float(after_slice["High"].max()) > imp3_mid * (1.0 + MID_TOL_PCT):
                    already_passed_mid = True

        if already_passed_mid:
            continue

        diff_pct = abs(cmp_price - imp3_mid) / imp3_mid * 100.0
        if (diff_pct / 100.0) <= MID_TOL_PCT:
            alert_key = f"{side}_{pattern}_{round(imp3_mid, 2)}_{zone_ts}_MID50"
            results.append((side, pattern, bor_cnt, z_low, z_high, imp3_mid, cmp_price, diff_pct, alert_key))

    return results


def load_sent_keys():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return set(data)
        except Exception:
            pass
    return set()


def save_sent_keys(keys_set):
    try:
        trimmed = list(keys_set)[-1000:]
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, indent=2)
    except Exception as e:
        print(f"State save error: {e}")


def main():
    sent_keys = load_sent_keys()
    alerts = []
    matched_count = 0
    skipped_dup_count = 0

    for tf in TIMEFRAMES:
        for symbol in NIFTY_100_SYMBOLS:
            try:
                df = fetch_timeframe_data(symbol, tf)
                matches = find_midpoint_alerts(df)
                for side, pattern, bor_cnt, z_low, z_high, imp3_mid, cmp_price, diff_pct, alert_key in matches:
                    matched_count += 1
                    alert_id = f"{symbol}_{tf}_{alert_key}"
                    if alert_id in sent_keys:
                        skipped_dup_count += 1
                        continue
                    sent_keys.add(alert_id)

                    clean_sym = symbol.replace(".NS", "")
                    emoji = "🟢" if side == "DEMAND" else "🔴"
                    alerts.append(
                        f"{emoji} <b>{clean_sym}</b> | <b>{tf}</b> | <b>{pattern}</b> ({side} 50% Mid)\n"
                        f"CMP: <b>{cmp_price:.2f}</b> | 50% Level: <b>{imp3_mid:.2f}</b> (Diff: {diff_pct:.2f}%)\n"
                        f"Base: <b>{z_low:.2f} - {z_high:.2f}</b> | Boring: {bor_cnt}"
                    )
            except Exception as e:
                print(f"Error {symbol} [{tf}]: {e}")
            time.sleep(0.15)

    print(f"Summary -> Matches found: {matched_count}, Skipped (duplicate): {skipped_dup_count}, New alerts: {len(alerts)}")

    if alerts:
        header = "<b>🎯 SD 50% Midpoint Alerts (Nifty 100)</b>\n━━━━━━━━━━━━━━━\n"
        chunk = header
        for item in alerts:
            if len(chunk) + len(item) + 2 > 3800:
                send_telegram(chunk)
                chunk = header
            chunk += item + "\n\n"
        if chunk != header:
            send_telegram(chunk)
        save_sent_keys(sent_keys)
    else:
        print("No 50% midpoint alerts found in this run.")


if __name__ == "__main__":
    main()
