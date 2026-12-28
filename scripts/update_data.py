#!/usr/bin/env python3
"""Build data/market.json for the Trade Mojo dashboard.

Pulls MNQ 2-minute bars (NQ=F fallback) and daily bars for the Roth IRA
swing watchlist from Yahoo Finance, computes SMAs, RSI and trigger status,
and writes data/market.json. Standard library only. No account data, no keys.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "market.json")
UA = {"User-Agent": "Mozilla/5.0 (Trade Mojo data refresh)"}

# Roth IRA plan sleeves, from the Fidelity Roth IRA active trading plan.
SLEEVES = [
    ("Core 1x", ["SPY", "QQQ", "GLD", "SLV"]),
    ("Low-Price 1x", ["SPYM", "QQQM", "GLDM", "IAU"]),
    ("Leveraged Long", ["SSO", "UPRO", "QLD", "TQQQ", "UGL", "AGQ"]),
    ("Inverse", ["SH", "SDS", "PSQ", "QID", "SQQQ", "GLL", "ZSL"]),
    ("Single Stock", ["NVDA", "AAPL", "MSFT", "TSLA", "AMD"]),
]
SLEEVE_OF = {t: s for s, ts in SLEEVES for t in ts}
UNDERLYING = {
    "SPYM": "SPY", "QQQM": "QQQ", "GLDM": "GLD", "IAU": "GLD",
    "SSO": "SPY", "UPRO": "SPY", "QLD": "QQQ", "TQQQ": "QQQ", "UGL": "GLD", "AGQ": "SLV",
    "SH": "SPY", "SDS": "SPY", "PSQ": "QQQ", "QID": "QQQ", "SQQQ": "QQQ", "GLL": "GLD", "ZSL": "SLV",
}
INVERSE_UNDERLYING = {"SH": "SPY", "SDS": "SPY", "PSQ": "QQQ", "QID": "QQQ", "SQQQ": "QQQ", "GLL": "GLD", "ZSL": "SLV"}
LEV_UNDERLYING = {"SSO": "SPY", "UPRO": "SPY", "QLD": "QQQ", "TQQQ": "QQQ", "UGL": "GLD", "AGQ": "SLV"}
RANGE_NAMES = {"GLD", "SLV", "GLDM", "IAU"}

# Plan levels from the Dec 24, 2026 scan that are fixed swing points (not moving averages).
PLAN_LEVELS = {
    "SPY": {"res": [(741.32, "Dec 2 swing high"), (755.42, "Nov 9 high")], "sup": [(686.75, "Nov 20 / Dec 16 double bottom")]},
    "QQQ": {"res": [(701.45, "Nov 4 high")], "sup": [(675.47, "Dec 3 swing high, reclaimed Dec 18"), (626.34, "Dec 15 higher low")]},
    "GLD": {"res": [(352.91, "Dec 9 swing high")], "sup": [(313.96, "Nov 25 low (52 week low)")]},
    "SLV": {"res": [(42.55, "Dec 9 swing high")], "sup": [(34.48, "Nov 25 low (52 week low)")]},
    "NVDA": {"res": [(145.93, "Dec 21 high")], "sup": [(118.25, "Dec 16 low")]},
    "AAPL": {"res": [(360.83, "Nov 13 high")], "sup": [(323.20, "Dec 16 low")]},
    "MSFT": {"res": [(484.80, "Dec 1 high")], "sup": [(418.67, "Dec 16 low")]},
    "TSLA": {"res": [(406.20, "Dec 21 high")], "sup": [(343.60, "Dec 11 low")]},
    "AMD": {"res": [(515.64, "Dec 18 high")], "sup": [(402.69, "Dec 11 low")]},
}
# Falling trend lines from the plan, anchored on weekly bars (week ending Friday).
# value(date) = p1 + (p2 - p1) * weeks_between(anchor1, date) / weeks_between(anchor1, anchor2)
TRENDLINES = {
    "GLD": [("2025-11-07", 380.18, "2025-12-12", 352.91, "Falling trend line, Nov 9 to Dec 9 highs")],
    "SLV": [("2025-11-07", 48.32, "2025-12-12", 42.55, "Falling trend line, Nov 9 to Dec 9 highs")],
    "SPY": [("2025-10-10", 781.62, "2025-11-07", 775.64, "Falling trend line, Oct 6 to Nov 4 highs")],
}


def fetch_chart(symbol, interval, rng, tries=3):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?interval={interval}&range={rng}&includePrePost=false"
    last_err = None
    for i in range(tries):
        for host in ("query1", "query2"):
            try:
                req = urllib.request.Request(url.replace("query1", host), headers=UA)
                with urllib.request.urlopen(req, timeout=25) as r:
                    data = json.load(r)
                res = data["chart"]["result"][0]
                return res
            except Exception as e:  # noqa
                last_err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"{symbol} {interval} {rng}: {last_err}")


import urllib.parse  # noqa: E402


def ct_label(dt):
    dt = dt.astimezone(CT)
    return dt.strftime("%a, %b ") + str(dt.day) + dt.strftime(", %Y, ") + dt.strftime("%I:%M %p").lstrip("0") + " CT"


def r2(x, n=2):
    return None if x is None else round(float(x), n)


def sma_at(closes, n, end=None):
    end = len(closes) if end is None else end
    if end < n:
        return None
    return sum(closes[end - n:end]) / n


def rsi_series(closes, n=14):
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    g = l = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        g += max(d, 0)
        l += max(-d, 0)
    g /= n
    l /= n
    out[n] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l = (l * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    return out


def atr_pct(highs, lows, closes, n=14):
    if len(closes) <= n:
        return None
    trs = []
    for i in range(1, len(closes)):
        trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    atr = sum(trs[:n]) / n
    for tr in trs[n:]:
        atr = (atr * (n - 1) + tr) / n
    return atr / closes[-1] * 100


# ---------------- market hours ----------------

def futures_status(now):
    n = now.astimezone(CT)
    wd = n.weekday()  # Mon 0
    mins = n.hour * 60 + n.minute
    halt = 16 * 60 <= mins < 17 * 60
    if wd == 5:
        open_ = False
    elif wd == 6:
        open_ = mins >= 17 * 60
    elif wd == 4:
        open_ = mins < 16 * 60
    else:
        open_ = not halt
    if open_:
        label = "CME futures open"
    elif wd == 5 or (wd == 4 and mins >= 16 * 60) or (wd == 6 and mins < 17 * 60):
        label = "CME futures closed for the weekend (reopens Sun 5:00 PM CT)"
    else:
        label = "CME daily halt (4:00 to 5:00 PM CT)"
    return {"open": open_, "label": label}


def stocks_status(now):
    n = now.astimezone(CT)
    wd = n.weekday()
    mins = n.hour * 60 + n.minute
    holidays = {"2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
                "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"}
    early = {"2026-12-24": 12 * 60, "2027-11-26": 12 * 60}
    key = n.strftime("%Y-%m-%d")
    close = early.get(key, 15 * 60)
    open_ = wd < 5 and key not in holidays and (8 * 60 + 30) <= mins < close
    return {"open": open_, "label": "US stock market open" if open_ else "US stock market closed"}


# ---------------- MNQ ----------------

def build_mnq(now):
    errors = []
    for sym in ("MNQ=F", "NQ=F"):
        try:
            res = fetch_chart(sym, "2m", "5d")
            break
        except Exception as e:
            errors.append(str(e))
            res = None
    if res is None:
        raise RuntimeError("MNQ fetch failed: " + "; ".join(errors))
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    bars = []
    for i, t in enumerate(ts):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue  # closed-market filler rows
        bars.append({"t": int(t), "o": float(o), "h": float(h), "l": float(l), "c": float(c)})
    live_point = False
    if len(bars) >= 2 and bars[-1]["t"] % 120 != 0:
        live_point = True
        last = bars.pop()
        if bars and bars[-1]["t"] == last["t"] - (last["t"] % 120):
            b = bars[-1]
            b["h"] = max(b["h"], last["h"])
            b["l"] = min(b["l"], last["l"])
            b["c"] = last["c"]
            live_t = last["t"]
        else:
            last["t"] = last["t"] - (last["t"] % 120)
            bars.append(last)
            live_t = None
    meta = res.get("meta", {})
    closes = [b["c"] for b in bars]
    if len(closes) < 200:
        raise RuntimeError(f"Only {len(closes)} valid 2-minute bars; need at least 200 for the 200 SMA")
    price = float(meta.get("regularMarketPrice") or closes[-1])
    # Latest price replaces the last bar close so the SMAs include the newest trade.
    closes_live = closes[:-1] + [price]
    sma20 = sum(closes_live[-20:]) / 20
    sma200 = sum(closes_live[-200:]) / 200
    s20_series = []
    s200_series = []
    for i in range(len(closes_live)):
        s20_series.append(sma_at(closes_live, 20, i + 1))
        s200_series.append(sma_at(closes_live, 200, i + 1))
    show = 120
    chart = []
    for i in range(max(0, len(bars) - show), len(bars)):
        b = bars[i]
        chart.append({
            "t": b["t"], "o": r2(b["o"]), "h": r2(b["h"]), "l": r2(b["l"]),
            "c": r2(closes_live[i]),
            "s20": r2(s20_series[i]), "s200": r2(s200_series[i]),
        })
    last_bar_t = datetime.fromtimestamp(bars[-1]["t"], CT)
    mkt_t = datetime.fromtimestamp(meta.get("regularMarketTime") or bars[-1]["t"], CT)
    prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
    above20 = price > sma20
    above200 = price > sma200
    if above20 and above200:
        pos = "Above 20 SMA and above 200 SMA"
    elif not above20 and not above200:
        pos = "Below 20 SMA and below 200 SMA"
    elif above20:
        pos = "Above 20 SMA, below 200 SMA"
    else:
        pos = "Below 20 SMA, above 200 SMA"
    return {
        "symbol": meta.get("symbol", sym),
        "requested": "MNQ=F",
        "fallbackUsed": sym != "MNQ=F",
        "interval": "2m",
        "source": "Yahoo Finance chart API",
        "price": r2(price),
        "sma20": r2(sma20),
        "sma200": r2(sma200),
        "pctFromSma20": r2((price / sma20 - 1) * 100),
        "pctFromSma200": r2((price / sma200 - 1) * 100),
        "aboveSma20": above20,
        "aboveSma200": above200,
        "sma20AboveSma200": sma20 > sma200,
        "position": pos,
        "dayHigh": r2(meta.get("regularMarketDayHigh")),
        "dayLow": r2(meta.get("regularMarketDayLow")),
        "prevClose": r2(prev_close),
        "changePct": r2(meta.get("regularMarketChangePercent")),
        "validBars": len(bars),
        "livePointMerged": live_point,
        "lastBarStartCt": ct_label(last_bar_t),
        "lastTradeCt": ct_label(mkt_t),
        "lastTradeIso": mkt_t.isoformat(),
        "market": futures_status(now),
        "chart": chart,
    }


# ---------------- Roth ----------------

def load_daily(sym):
    res = fetch_chart(sym, "1d", "2y")
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(ts):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        d = datetime.fromtimestamp(t, ZoneInfo("America/New_York")).date()
        rows.append({"d": d, "o": float(o), "h": float(h), "l": float(l), "c": float(c)})
    # Drop duplicate dates (Yahoo sometimes repeats the latest session).
    dedup = {}
    for r in rows:
        dedup[r["d"]] = r
    rows = [dedup[k] for k in sorted(dedup)]
    return rows, res.get("meta", {})


def trendline_value(t, sym, on_date):
    a1, p1, a2, p2, label = t
    d1 = datetime.strptime(a1, "%Y-%m-%d").date()
    d2 = datetime.strptime(a2, "%Y-%m-%d").date()
    weeks = (on_date - d1).days / 7
    span = (d2 - d1).days / 7
    return p1 + (p2 - p1) * weeks / span, label


def pivots(rows, lookback=60, k=3):
    highs, lows = [], []
    n = len(rows)
    start = max(k, n - lookback)
    for i in range(start, n - k):
        win = rows[i - k:i + k + 1]
        if rows[i]["h"] >= max(w["h"] for w in win):
            highs.append((rows[i]["h"], rows[i]["d"]))
        if rows[i]["l"] <= min(w["l"] for w in win):
            lows.append((rows[i]["l"], rows[i]["d"]))
    return highs, lows


def fmt_day(d):
    return d.strftime("%b ") + str(d.day)


def analyze(sym, rows):
    closes = [r["c"] for r in rows]
    highs = [r["h"] for r in rows]
    lows = [r["l"] for r in rows]
    rsi = rsi_series(closes)
    last = rows[-1]
    prev = rows[-2]
    a = {
        "ticker": sym,
        "date": last["d"].isoformat(),
        "close": last["c"],
        "prevClose": prev["c"],
        "changePct": (last["c"] / prev["c"] - 1) * 100,
        "open": last["o"], "high": last["h"], "low": last["l"],
        "sma20": sma_at(closes, 20),
        "sma50": sma_at(closes, 50),
        "sma200": sma_at(closes, 200),
        "rsi": rsi[-1],
        "rsiSeries": rsi,
        "atrPct": atr_pct(highs, lows, closes),
        "rows": rows,
        "closes": closes,
    }
    return a


def levels_for(sym, a):
    """Candidate support and resistance levels around the latest close."""
    base = UNDERLYING.get(sym, sym)
    price = a["close"]
    cands = []
    for n, key in ((20, "sma20"), (50, "sma50"), (200, "sma200")):
        if a[key] is not None:
            cands.append((a[key], f"{n} day average"))
    rows = a["rows"]
    ph, pl = pivots(rows)
    swing_highs = [(p, f"{fmt_day(d)} swing high") for p, d in ph]
    swing_lows = [(p, f"{fmt_day(d)} swing low") for p, d in pl]
    plan = PLAN_LEVELS.get(sym) or PLAN_LEVELS.get(base) if base == sym else PLAN_LEVELS.get(sym)
    if plan:
        for p, lab in plan["res"] + plan["sup"]:
            cands.append((p, lab))
    for tl in TRENDLINES.get(sym, []):
        v, lab = trendline_value(tl, sym, rows[-1]["d"])
        cands.append((v, lab))
    # Swing lows count as support and swing highs as resistance; a level price is sitting on (within 0.3%) counts for both.
    # Support: nearest level at or below the close. Resistance: nearest level above the close.
    # A level the close is sitting on (within 0.05%) counts as support.
    sup = [(p, lab) for p, lab in cands + swing_lows if p <= price * 1.0005]
    res = [(p, lab) for p, lab in cands + swing_highs if p > price * 1.0005]
    support = max(sup, key=lambda x: x[0]) if sup else None
    resistance = min(res, key=lambda x: x[0]) if res else None
    return support, resistance


def recent_swing_low(a, lookback=15):
    rows = a["rows"][-lookback:]
    lo = min(rows, key=lambda r: r["l"])
    return lo["l"], lo["d"]


def pct(a, b):
    return (a / b - 1) * 100


def status_rank(s):
    return {"TRIGGERED": 0, "NEAR": 1, "WATCH": 2}[s]


def eval_core_index(sym, a):
    """Pullback into support in an uptrend, or price at resistance (scale-out level)."""
    price = a["close"]
    support, resistance = levels_for(sym, a)
    uptrend = price > a["sma50"] or price > a["sma200"]
    ds = pct(price, support[0]) if support else None
    dr = pct(resistance[0], price) if resistance else None
    sup_dist = abs(ds) if ds is not None else None
    tested = support and a["low"] <= support[0] * 1.003 and price >= support[0] * 0.998
    status = "WATCH"
    cond = "Pullback into support in an uptrend"
    at_res_pre = dr is not None and dr <= 0.5
    # A pullback trigger needs the session to have tested support and closed back at or above it, while not sitting at resistance.
    if uptrend and tested and sup_dist is not None and sup_dist <= 0.75 and not at_res_pre:
        status = "TRIGGERED"
    elif uptrend and sup_dist is not None and sup_dist <= 1.5:
        status = "NEAR"
    elif at_res_pre:
        status = "NEAR"
    level = support
    at_res = dr is not None and dr <= 0.5
    detail = []
    if support:
        if abs(ds) < 0.05:
            detail.append(f"sitting on support {support[0]:.2f} ({support[1]})")
        else:
            detail.append(f"{abs(ds):.1f}% {'above' if ds >= 0 else 'below'} support {support[0]:.2f} ({support[1]})")
    if resistance:
        detail.append(f"{abs(dr):.1f}% {'below' if dr >= 0 else 'above'} resistance {resistance[0]:.2f} ({resistance[1]})")
    if tested:
        detail.append(f"session low {a['low']:.2f} tested support")
    if not uptrend:
        detail.append("close is below both the 50 and 200 day averages")
    if at_res:
        detail.append("within 0.5% of resistance, the plan's scale-out area")
    if at_res and status != "TRIGGERED":
        cond = "At resistance (scale-out area)"
        level = resistance
    return status, cond, level, "; ".join(detail), support, resistance, at_res


def eval_range(sym, a):
    """Metals: buy near confirmed range lows, sell near range highs."""
    price = a["close"]
    lo, lod = recent_swing_low(a, 15)
    support, resistance = levels_for(sym, a)
    d = pct(price, lo)
    bounced = price > a["prevClose"]
    if d <= 1.5 and bounced and a["low"] <= lo * 1.01:
        status = "TRIGGERED"
    elif d <= 3.0:
        status = "NEAR"
    else:
        status = "WATCH"
    cond = "Confirmed range low"
    detail = [f"{d:.1f}% above the 15 session low {lo:.2f} ({fmt_day(lod)})"]
    if resistance:
        detail.append(f"{pct(resistance[0], price):.1f}% below resistance {resistance[0]:.2f} ({resistance[1]})")
    if price < a["sma20"] and price < a["sma50"] and price < a["sma200"]:
        detail.append("below the 20, 50 and 200 day averages")
    return status, cond, (lo, f"15 session low ({fmt_day(lod)})"), "; ".join(detail), (lo, f"15 session low ({fmt_day(lod)})"), resistance, False


def eval_leveraged(sym, a, u):
    """Underlying reclaiming its 20 day average after daily RSI below 30 to 35."""
    rows = u["rows"]
    closes = u["closes"]
    rsi = u["rsiSeries"]
    n = len(rows)
    look = 15
    oversold_idx = [i for i in range(n - look, n) if rsi[i] is not None and rsi[i] <= 35]
    reclaim_idx = None
    if oversold_idx:
        first = oversold_idx[0]
        for i in range(first + 1, n):
            s_prev = sma_at(closes, 20, i)
            s_now = sma_at(closes, 20, i + 1)
            if s_prev and s_now and closes[i - 1] <= s_prev and closes[i] > s_now:
                reclaim_idx = i
    above = u["close"] > u["sma20"]
    min_rsi = min((rsi[i] for i in range(n - look, n) if rsi[i] is not None), default=None)
    uname = u["ticker"]
    detail = []
    status = "WATCH"
    if oversold_idx and reclaim_idx is not None and above:
        ago = n - 1 - reclaim_idx
        detail.append(f"{uname} daily RSI reached {min(rsi[i] for i in oversold_idx):.1f} on {fmt_day(rows[min(oversold_idx, key=lambda i: rsi[i])]['d'])}, then closed back above its 20 day average on {fmt_day(rows[reclaim_idx]['d'])} ({ago} sessions ago)")
        status = "TRIGGERED" if ago <= 3 else "WATCH"
        if ago > 3:
            detail.append("reclaim is more than 3 sessions old")
    elif oversold_idx and not above:
        gap = pct(u["sma20"], u["close"])
        detail.append(f"{uname} daily RSI low {min_rsi:.1f} in the last {look} sessions, close {gap:.1f}% below its 20 day average {u['sma20']:.2f}")
        status = "NEAR" if gap <= 1.5 else "WATCH"
    else:
        detail.append(f"{uname} daily RSI low {min_rsi:.1f} over the last {look} sessions (oversold line 35), close {'above' if above else 'below'} its 20 day average")
    support, resistance = levels_for(sym, a)
    return status, "Underlying reclaims 20 day average after RSI 35 or lower", (u["sma20"], f"{uname} 20 day average"), "; ".join(detail), support, resistance, False


def eval_inverse(sym, a, u):
    """Underlying stretched or testing resistance, then a confirmed rejection."""
    price = u["close"]
    support, resistance = levels_for(u["ticker"], u)
    uname = u["ticker"]
    dr = pct(resistance[0], price) if resistance else None
    stretched = u["rsi"] is not None and u["rsi"] >= 70
    rows = u["rows"]
    rejected = False
    rej_note = ""
    if resistance:
        lvl = resistance[0]
        last, prev = rows[-1], rows[-2]
        # Rejection: traded at or above the level intraday and closed back below it, or a lower high after tagging it.
        if last["h"] >= lvl and last["c"] < lvl:
            rejected = True
            rej_note = f"{uname} traded up to {last['h']:.2f} and closed at {last['c']:.2f}, back below {lvl:.2f}"
        elif prev["c"] > lvl and last["c"] < lvl:
            rejected = True
            rej_note = f"{uname} closed above {lvl:.2f} on {fmt_day(prev['d'])} and back below it on {fmt_day(last['d'])}"
    if rejected:
        status = "TRIGGERED"
    elif (dr is not None and dr <= 1.5) or stretched:
        status = "NEAR"
    else:
        status = "WATCH"
    detail = []
    if resistance:
        detail.append(f"{uname} close {price:.2f} is {dr:.1f}% below resistance {resistance[0]:.2f} ({resistance[1]})")
    detail.append(f"{uname} daily RSI {u['rsi']:.1f}")
    if rejected:
        detail.append("rejection: " + rej_note)
    elif status == "NEAR":
        detail.append("no confirmed rejection yet")
    s2, r2_ = levels_for(sym, a)
    lvl = (resistance[0], f"{uname} {resistance[1]}") if resistance else None
    return status, "Rejection at underlying resistance", lvl, "; ".join(detail), s2, r2_, False


def eval_stock(sym, a):
    price = a["close"]
    support, resistance = levels_for(sym, a)
    ds = pct(price, support[0]) if support else None
    dr = pct(resistance[0], price) if resistance else None
    held = support and a["low"] <= support[0] * 1.005 and price >= support[0] * 0.998
    if support and ds is not None and ds <= 0.5 and price >= support[0] * 0.998:
        status = "TRIGGERED"
    elif (ds is not None and ds <= 1.5) or (held and ds <= 1.0):
        status = "NEAR"
    else:
        status = "WATCH"
    detail = []
    if support:
        if abs(ds) < 0.05:
            detail.append(f"sitting on support {support[0]:.2f} ({support[1]})")
        else:
            detail.append(f"{abs(ds):.1f}% {'above' if ds >= 0 else 'below'} support {support[0]:.2f} ({support[1]})")
    if resistance:
        detail.append(f"{abs(dr):.1f}% {'below' if dr >= 0 else 'above'} resistance {resistance[0]:.2f} ({resistance[1]})")
    return status, "Pullback into the stock's own support", support, "; ".join(detail), support, resistance, False


def build_roth(now):
    symbols = [t for _, ts in SLEEVES for t in ts]
    data = {}
    errors = {}
    for s in symbols:
        try:
            rows, meta = load_daily(s)
            data[s] = analyze(s, rows)
        except Exception as e:
            errors[s] = str(e)
    out = []
    for s in symbols:
        if s not in data:
            continue
        a = data[s]
        sleeve = SLEEVE_OF[s]
        base = UNDERLYING.get(s, s)
        if sleeve == "Inverse":
            u = data.get(INVERSE_UNDERLYING[s])
            status, cond, level, detail, support, resistance, at_res = eval_inverse(s, a, u) if u else ("WATCH", "Rejection at underlying resistance", None, "underlying data unavailable", None, None, False)
        elif sleeve == "Leveraged Long":
            u = data.get(LEV_UNDERLYING[s])
            status, cond, level, detail, support, resistance, at_res = eval_leveraged(s, a, u) if u else ("WATCH", "", None, "underlying data unavailable", None, None, False)
        elif s in RANGE_NAMES:
            status, cond, level, detail, support, resistance, at_res = eval_range(s, a)
        elif sleeve == "Single Stock":
            status, cond, level, detail, support, resistance, at_res = eval_stock(s, a)
        else:
            status, cond, level, detail, support, resistance, at_res = eval_core_index(s, a)
        lvl_price = level[0] if level else None
        out.append({
            "ticker": s,
            "sleeve": sleeve,
            "underlying": base if base != s else None,
            "date": a["date"],
            "close": r2(a["close"]),
            "changePct": r2(a["changePct"]),
            "sma20": r2(a["sma20"]),
            "sma50": r2(a["sma50"]),
            "sma200": r2(a["sma200"]),
            "rsi": r2(a["rsi"], 1),
            "atrPct": r2(a["atrPct"]),
            "support": r2(support[0]) if support else None,
            "supportLabel": support[1] if support else None,
            "resistance": r2(resistance[0]) if resistance else None,
            "resistanceLabel": resistance[1] if resistance else None,
            "status": status,
            "condition": cond,
            "triggerLevel": r2(lvl_price),
            "triggerLevelLabel": level[1] if level else None,
            "distToTriggerPct": r2(abs(pct(a["close"], lvl_price))) if lvl_price and sleeve != "Leveraged Long" else (r2(abs(pct(data[LEV_UNDERLYING[s]]["close"], lvl_price))) if lvl_price else None),
            "atResistance": at_res,
            "detail": detail,
        })
    out.sort(key=lambda r: (status_rank(r["status"]), r["distToTriggerPct"] if r["distToTriggerPct"] is not None else 99))
    last_date = max((r["date"] for r in out), default=None)
    return {
        "source": "Yahoo Finance daily bars",
        "lastSession": last_date,
        "market": stocks_status(now),
        "tickers": out,
        "errors": errors,
        "rules": [
            {"sleeve": "Core index and metals swing (SPY, QQQ, GLD, SLV, SPYM, QQQM, GLDM, IAU)", "rule": "Buy pullbacks into support in uptrends, or confirmed range lows; scale out at resistance."},
            {"sleeve": "Leveraged-long swing (SSO, UPRO, QLD, TQQQ, UGL, AGQ)", "rule": "Short directional or oversold-bounce swings only, confirmed on the underlying, for example the underlying reclaiming its 20 day average after daily RSI below 30 to 35."},
            {"sleeve": "Tactical inverse (SH, PSQ, SDS, QID, SQQQ, GLL, ZSL)", "rule": "Only after a rejection at resistance on the underlying, such as a daily close back below the level or a lower high, rather than RSI alone."},
            {"sleeve": "Single stocks (NVDA, AAPL, MSFT, TSLA, AMD)", "rule": "Only when the stock's own trend and levels line up."},
        ],
        "statusLegend": {
            "TRIGGERED": "The plan condition is met on the latest daily bar.",
            "NEAR": "Price is within about 1.5% of the trigger level (3% of the range low for metals), or the underlying is testing resistance without a confirmed rejection.",
            "WATCH": "Neither met nor near.",
        },
    }


def main():
    now = datetime.now(timezone.utc)
    result = {
        "generatedAt": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "generatedAtCt": ct_label(now),
    }
    old = None
    if os.path.exists(OUT):
        try:
            with open(OUT) as f:
                old = json.load(f)
        except Exception:
            old = None
    try:
        result["mnq"] = build_mnq(now)
    except Exception as e:
        print("MNQ error:", e, file=sys.stderr)
        if old and old.get("mnq"):
            result["mnq"] = old["mnq"]
            result["mnq"]["stale"] = True
        else:
            result["mnq"] = None
    try:
        result["roth"] = build_roth(now)
    except Exception as e:
        print("Roth error:", e, file=sys.stderr)
        result["roth"] = old.get("roth") if old else None
    if result["mnq"] is None and not result.get("roth"):
        sys.exit(1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(result, f, separators=(",", ":"))
    os.replace(tmp, OUT)
    m = result["mnq"] or {}
    print("Wrote", OUT)
    print("MNQ", m.get("symbol"), "price", m.get("price"), "sma20", m.get("sma20"), "sma200", m.get("sma200"), "bars", m.get("validBars"), m.get("position"))
    for r in (result.get("roth") or {}).get("tickers", []):
        print(f"{r['ticker']:5} {r['sleeve']:14} {r['status']:9} close {r['close']} chg {r['changePct']}% rsi {r['rsi']} | {r['detail']}")


if __name__ == "__main__":
    main()
