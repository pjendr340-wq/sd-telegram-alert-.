import os
import pandas as pd
import requests
import yfinance as yf


NIFTY_100_SYMBOLS = [
    "ABB.NS", "ACC.NS", "ADANIENSOL.NS", "ADANIENT.NS", "ADANIGREEN.NS",
    "ADANIPORTS.NS", "ADANIPOWER.NS", "AMBUJACEM.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS",
    "DMART.NS", "AXISBANK.NS", "BAJAJ-AUTO.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS",
    "BAJAJHLDNG.NS", "BANKBARODA.NS", "BEL.NS", "BERGEPAINT.NS", "BHARATFORG.NS",
    "BHARTIARTL.NS", "BHEL.NS", "BPCL.NS", "BRITANNIA.NS", "CANBK.NS",
    "CHOLAFIN.NS", "CIPLA.NS", "COALINDIA.NS", "COLPAL.NS", "CONCOR.NS",
    "DLF.NS", "DABUR.NS", "DIVISLAB.NS", "DRREDDY.NS", "EICHERMOT.NS",
    "GAIL.NS", "GODREJCP.NS", "GRASIM.NS", "HCLTECH.NS", "HDFCBANK.NS",
    "HDFCLIFE.NS", "HAVELLS.NS", "HEROMOTOCO.NS", "HINDALCO.NS", "HAL.NS",
    "HINDUNILVR.NS", "ICICIBANK.NS", "ICICIGI.NS", "ICICIPRULI.NS", "INDHOTEL.NS",
    "IOC.NS", "IRCTC.NS", "IRFC.NS", "ITC.NS", "JINDALSTEL.NS",
    "JSWSTEEL.NS", "JIOFIN.NS", "KOTAKBANK.NS", "LTIM.NS", "LT.NS",
    "LICI.NS", "LODHA.NS", "M&M.NS", "MARICO.NS", "MARUTI.NS",
    "MAXHEALTH.NS", "MAZDOCK.NS", "NESTLEIND.NS", "NHPC.NS", "NMDC.NS",
    "NTPC.NS", "OBEROIRLTY.NS", "ONGC.NS", "PAGEIND.NS", "PAYTM.NS",
    "PFC.NS", "PIDILITIND.NS", "PIIND.NS", "PNB.NS", "POWERGRID.NS",
    "RECLTD.NS", "RELIANCE.NS", "SBICARD.NS", "SBILIFE.NS", "SBIN.NS",
    "SHREECEM.NS", "SIEMENS.NS", "SOLARINDS.NS", "SONACOMS.NS", "SRF.NS",
    "SUNPHARMA.NS", "TVSMOTOR.NS", "TATACONSUM.NS", "TATAMOTORS.NS", "TATAPOWER.NS",
    "TATASTEEL.NS", "TCS.NS", "TECHM.NS", "TITAN.NS", "TORNTPHARM.NS",
    "TRENT.NS", "ULTRACEMCO.NS", "UNITDSPR.NS", "VBL.NS", "VEDL.NS",
    "WIPRO.NS", "ZOMATO.NS", "ZYDUSLIFE.NS"
]

SYMBOLS = list(dict.fromkeys(NIFTY_100_SYMBOLS))[:100]
TIMEFRAMES = ["3m", "5m", "10m", "15m", "30m", "60m"]


def send_telegram_alert(message: str):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("TELEGRAM_BOT_TOKEN किंवा TELEGRAM_CHAT_ID सापडला नाही.")
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}
    resp = requests.post(url, data=payload, timeout=15)
    resp.raise_for_status()


def candle_hl_range(row) -> float:
    return float(row["High"]) - float(row["Low"])


def candle_body(row) -> float:
    return abs(float(row["Close"]) - float(row["Open"]))


def body_to_range(row) -> float:
    r = candle_hl_range(row)
    return candle_body(row) / r if r > 0 else 0.0


def is_green(row) -> bool:
    return float(row["Close"]) > float(row["Open"])


def is_red(row) -> bool:
    return float(row["Close"]) < float(row["Open"])


def detect_strong_pattern(c1, c2, c3, avg_hl: float, min_body_ratio: float = 0.55, min_vs_avg: float = 1.2):
    r1 = candle_hl_range(c1)
    r2 = candle_hl_range(c2)
    r3 = candle_hl_range(c3)

    if r1 <= 0 or r2 <= 0 or r3 <= 0 or avg_hl <= 0:
        return None

    # 1. बोरिंग कॅंडल पहिल्या कॅंडलच्या अर्ध्यापेक्षा लहानच असावी (बॉडीवर बंधन नाही)
    if r2 >= 0.5 * r1:
        return None

    # 2. तिसरी कॅंडल पहिल्या कॅंडलपेक्षा मोठी किंवा समान असावी
    if r=3 < r1:
        return None

    # 3. लेग-इन आणि लेग-आउट स्ट्रॉँग इम्पल्स असावेत
    if body_to_range(c1) < min_body_ratio or body_to_range(c3) < min_body_ratio:
        return None

    if r1 < min_vs_avg * avg_hl or r3 < min_vs_avg * avg_hl:
        return None

    if is_green(c1) and is_green(c3):
        return "RBR"
    if is_red(c1) and is_green(c3):
        return "DBR"
    if is_red(c1) and is_red(c3):
        return "DBD"
    if is_green(c1) and is_red(c3):
        return "RBD"

    return None


def check_untested_pre_touch(
    df: pd.DataFrame,
    symbol: str,
    tf: str,
    pre_touch_pct: float = 0.004,
    min_body_ratio: float = 0.55,
    min_vs_avg: float = 1.2,
    lookback_avg: int = 10,
):
    if len(df) < lookback_avg + 5:
        return None

    last_idx = len(df) - 1
    curr = df.iloc[last_idx]
    curr_low = float(curr["Low"])
    curr_high = float(curr["High"])
    curr_close = float(curr["Close"])

    hl_series = df["High"].astype(float) - df["Low"].astype(float)

    for i in range(lookback_avg, last_idx - 3):
        c1 = df.iloc[i]
        c2 = df.iloc[i + 1]
        c3 = df.iloc[i + 2]

        avg_hl = float(hl_series.iloc[i - lookback_avg : i].mean())
        pattern = detect_strong_pattern(
            c1,
            c2,
            c3,
            avg_hl=avg_hl,
            min_body_ratio=min_body_ratio,
            min_vs_avg=min_vs_avg,
        )
        if pattern is None:
            continue

        zone_top = float(c2["High"])
        zone_bottom = float(c2["Low"])
        after_zone = df.iloc[i + 3 : last_idx]

        # Demand Zone (RBR / DBR): झोनमध्ये येण्याआधीच (zone_top च्या वर असताना) अलर्ट
        if pattern in ("RBR", "DBR"):
            already_tested = any(float(row["Low"]) <= zone_top for _, row in after_zone.iterrows())
            if already_tested:
                continue

            pre_touch_line = zone_top * (1.0 + pre_touch_pct)
            if curr_close > zone_top and curr_low <= pre_touch_line:
                return (
                    f"🟢 DEMAND Pre-Touch ({pattern})\n"
                    f"Stock: {symbol} | TF: {tf}\n"
                    f"CMP: {curr_close:.2f}\n"
                    f"Entry Zone: {zone_bottom:.2f} - {zone_top:.2f}\n"
                    f"Status: Untested (Before Touch)"
                )

        # Supply Zone (DBD / RBD): झोनमध्ये येण्याआधीच (zone_bottom च्या खाली असताना) अलर्ट
        elif pattern in ("DBD", "RBD"):
            already_tested = any(float(row["High"]) >= zone_bottom for _, row in after_zone.iterrows())
            if already_tested:
                continue

            pre_touch_line = zone_bottom * (1.0 - pre_touch_pct)
            if curr_close < zone_bottom and curr_high >= pre_touch_line:
                return (
                    f"🔴 SUPPLY Pre-Touch ({pattern})\n"
                    f"Stock: {symbol} | TF: {tf}\n"
                    f"CMP: {curr_close:.2f}\n"
                    f"Entry Zone: {zone_bottom:.2f} - {zone_top:.2f}\n"
                    f"Status: Untested (Before Touch)"
                )

    return None


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = {
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
    }
    return df.resample(rule).agg(agg).dropna(subset=["Open", "High", "Low", "Close"])


def fetch_ohlc(symbol: str, tf: str) -> pd.DataFrame:
    if tf == "3m":
        raw = yf.download(symbol, period="3d", interval="1m", progress=False, auto_adjust=False)
        if raw is None or raw.empty:
            return pd.DataFrame()
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        raw = raw.dropna(subset=["Open", "High", "Low", "Close"]).copy()
        return resample_ohlc(raw, "3min")

    if tf == "10m":
        raw = yf.download(symbol, period="5d", interval="5m", progress=False, auto_adjust=False)
        if raw is None or raw.empty:
            return pd.DataFrame()
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        raw = raw.dropna(subset=["Open", "High", "Low", "Close"]).copy()
        return resample_ohlc(raw, "10min")

    period = "5d" if tf in ("5m", "15m", "30m") else "1mo"
    df = yf.download(symbol, period=period, interval=tf, progress=False, auto_adjust=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    needed = {"Open", "High", "Low", "Close"}
    if not needed.issubset(df.columns):
        return pd.DataFrame()
    return df.dropna(subset=["Open", "High", "Low", "Close"]).copy()


def main():
    sent_count = 0
    for symbol in SYMBOLS:
        for tf in TIMEFRAMES:
            try:
                df = fetch_ohlc(symbol, tf)
                alert_msg = check_untested_pre_touch(df, symbol=symbol, tf=tf)
                if alert_msg:
                    send_telegram_alert(alert_msg)
                    sent_count += 1
            except Exception as exc:
                print(f"{symbol} ({tf}) साठी एरर: {exc}")
    print(f"स्कॅन पूर्ण झाले. एकूण अलर्ट पाठवले: {sent_count}")


if __name__ == "__main__":
    main()
