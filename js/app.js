/* Trade Mojo dashboard.
   Gold and silver: live in the browser from Gold API and Standard Bullion (same feeds as Stack Mojo).
   MNQ 2-minute chart and Roth IRA triggers: from data/market.json, rebuilt by GitHub Actions. */
(function () {
  "use strict";
  const TZ = "America/Chicago";
  const GOLD = "https://api.gold-api.com/price/";
  const SB = "https://standardbullion.com/spot-prices.json";
  const THEME_KEY = "trademojo.theme";

  const $ = (id) => document.getElementById(id);

  function money(n, d) {
    if (n == null || Number.isNaN(Number(n))) return "n/a";
    const x = Number(n);
    const digits = d != null ? d : 2;
    return x.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function num(n, d = 2) {
    if (n == null || Number.isNaN(Number(n))) return "n/a";
    return Number(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function pct(n, d = 2) {
    if (n == null || Number.isNaN(Number(n))) return "n/a";
    const x = Number(n);
    return (x > 0 ? "+" : "") + x.toFixed(d) + "%";
  }
  function cls(n) {
    if (n == null || Number.isNaN(Number(n))) return "flat";
    return Number(n) > 0 ? "up" : Number(n) < 0 ? "down" : "flat";
  }
  function ctTime(date, withDate = true) {
    const opts = { timeZone: TZ, hour: "numeric", minute: "2-digit", second: "2-digit", hour12: true };
    if (withDate) Object.assign(opts, { weekday: "short", month: "short", day: "numeric" });
    return new Intl.DateTimeFormat("en-US", opts).format(date) + " CT";
  }
  function ctShort(ts) {
    return new Intl.DateTimeFormat("en-US", { timeZone: TZ, hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(ts * 1000));
  }
  function ctDay(ts) {
    return new Intl.DateTimeFormat("en-US", { timeZone: TZ, weekday: "short" }).format(new Date(ts * 1000));
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  async function fetchJson(url, timeout = 12000) {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), timeout);
    try {
      const res = await fetch(url, { signal: ctrl.signal, cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      return await res.json();
    } finally {
      clearTimeout(t);
    }
  }

  /* ---------- theme ---------- */
  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (e) {}
    const preferLight = false; // dark by default
    document.documentElement.setAttribute("data-theme", saved || (preferLight ? "light" : "dark"));
  }
  initTheme();
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
    if (lastMarket) drawChart(lastMarket.mnq);
  });

  /* ---------- clock ---------- */
  function tickClock() {
    $("clock").textContent = ctTime(new Date());
  }
  tickClock();
  setInterval(tickClock, 1000);

  /* ---------- metals market hours (CME Globex, CT) ---------- */
  function metalsMarketStatus() {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: TZ, weekday: "short", hour: "numeric", minute: "numeric", hour12: false }).formatToParts(new Date());
    const get = (t) => parts.find((p) => p.type === t).value;
    const wd = get("weekday");
    const mins = (Number(get("hour")) % 24) * 60 + Number(get("minute"));
    const halt = mins >= 16 * 60 && mins < 17 * 60;
    let open = false;
    if (wd === "Sat") open = false;
    else if (wd === "Sun") open = mins >= 17 * 60;
    else if (wd === "Fri") open = mins < 16 * 60;
    else open = !halt;
    return open ? "Open" : "Closed";
  }

  /* ---------- gold and silver ---------- */
  const metals = { timer: null, delay: 60000, sb: null };

  function renderMetal(id, name, sym, price, sbRow) {
    const el = $("metal-" + id);
    let chg = "";
    if (sbRow && sbRow.changeToday) {
      const c = sbRow.changeToday;
      chg = '<div class="metal-chg ' + cls(c.percent) + '">' + (c.amount > 0 ? "+" : "") + num(c.amount, id === "xag" ? 3 : 2) + " (" + pct(c.percent) + ") today</div>";
    }
    const ba = sbRow
      ? '<div class="metal-ba"><div>Bid<b>' + money(sbRow.bid, id === "xag" ? 3 : 2) + '</b></div><div>Ask<b>' + money(sbRow.ask, id === "xag" ? 3 : 2) + "</b></div></div>"
      : '<div class="metal-ba"><div>Bid<b>n/a</b></div><div>Ask<b>n/a</b></div></div>';
    el.innerHTML = '<div class="metal-name">' + name + " <span>" + sym + '</span></div><div class="metal-price">' + money(price, 2) + "</div>" + chg + ba;
  }

  async function refreshMetals() {
    clearTimeout(metals.timer);
    const btn = $("metals-refresh");
    btn.disabled = true;
    try {
      const [xau, xag, sb] = await Promise.allSettled([
        fetchJson(GOLD + "XAU"),
        fetchJson(GOLD + "XAG"),
        fetchJson(SB),
      ]);
      if (sb.status === "fulfilled") metals.sb = sb.value;
      const rows = {};
      if (metals.sb && Array.isArray(metals.sb.metals)) {
        for (const m of metals.sb.metals) rows[(m.symbol || "").toLowerCase()] = m;
      }
      const gp = xau.status === "fulfilled" ? Number(xau.value.price) : null;
      const sp = xag.status === "fulfilled" ? Number(xag.value.price) : null;
      renderMetal("xau", "Gold", "XAU", gp, rows.xau);
      renderMetal("xag", "Silver", "XAG", sp, rows.xag);
      $("gs-ratio").textContent = gp && sp ? num(gp / sp, 2) : "n/a";
      $("metals-market").textContent = metalsMarketStatus();
      const err = $("metals-error");
      if (gp == null && sp == null) {
        err.hidden = false;
        err.textContent = "Live spot feed did not respond. Showing the last loaded values; retrying shortly.";
        metals.delay = Math.min(metals.delay * 2, 600000);
      } else {
        err.hidden = true;
        metals.delay = 60000;
        let stamp = "Updated " + ctTime(new Date());
        if (xau.status === "fulfilled" && xau.value.updatedAt) stamp += " · Gold API quote " + ctTime(new Date(xau.value.updatedAt), false);
        $("metals-updated").textContent = stamp;
      }
    } finally {
      btn.disabled = false;
      metals.timer = setTimeout(refreshMetals, metals.delay);
    }
  }
  $("metals-refresh").addEventListener("click", refreshMetals);

  /* ---------- market.json ---------- */
  let lastMarket = null;

  function ageMinutes(iso) {
    return (Date.now() - new Date(iso).getTime()) / 60000;
  }

  function setPill(el, open, label) {
    el.className = "pill " + (open ? "open" : "closed");
    el.innerHTML = '<span class="dot"></span> ' + esc(label);
  }

  async function refreshMarket() {
    try {
      const data = await fetchJson("data/market.json?t=" + Date.now());
      lastMarket = data;
      renderMnq(data);
      renderRoth(data);
    } catch (e) {
      $("mnq-note").hidden = false;
      $("mnq-note").textContent = "Could not load data/market.json (" + (e && e.message ? e.message : e) + ").";
    }
  }

  /* ---------- MNQ ---------- */
  function renderMnq(data) {
    const m = data.mnq;
    if (!m) {
      $("mnq-note").hidden = false;
      $("mnq-note").textContent = "MNQ data is not available yet.";
      return;
    }
    $("mnq-price").textContent = num(m.price);
    const chg = $("mnq-chg");
    chg.textContent = m.changePct != null ? pct(m.changePct) + " vs prior settle" : "";
    chg.className = "s " + cls(m.changePct);
    $("mnq-sma20").textContent = num(m.sma20);
    $("mnq-sma200").textContent = num(m.sma200);
    $("mnq-d20").textContent = pct(m.pctFromSma20) + " vs 20 SMA";
    $("mnq-d200").textContent = pct(m.pctFromSma200) + " vs 200 SMA";
    $("mnq-pos").textContent = m.position;
    $("mnq-cross").textContent = "20 SMA " + (m.sma20AboveSma200 ? "above" : "below") + " 200 SMA";
    $("mnq-updated").textContent = "Data updated " + data.generatedAtCt + " · last trade " + m.lastTradeCt;
    setPill($("mnq-market"), m.market && m.market.open, m.market ? m.market.label : "");
    $("mnq-bars").textContent = m.validBars + " valid 2-minute bars in the SMA window";
    const note = $("mnq-note");
    const notes = [];
    if (m.market && !m.market.open) notes.push(m.market.label + ". Showing the last traded prices.");
    if (m.market && m.market.open && ageMinutes(data.generatedAt) > 20) notes.push("Data file is " + Math.round(ageMinutes(data.generatedAt)) + " minutes old. The scheduled refresh may be delayed.");
    if (m.fallbackUsed) notes.push("MNQ=F was unavailable, so NQ=F bars are shown.");
    if (m.stale) notes.push("The latest MNQ pull failed; showing the previous data.");
    note.hidden = notes.length === 0;
    note.textContent = notes.join(" ");
    drawChart(m);
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function drawChart(m) {
    const canvas = $("mnq-chart");
    if (!canvas || !m || !m.chart || !m.chart.length) return;
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth;
    const H = canvas.clientHeight;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const bars = m.chart;
    const padL = 6, padR = 62, padT = 10, padB = 22;
    const pw = W - padL - padR;
    const ph = H - padT - padB;
    let lo = Infinity, hi = -Infinity;
    for (const b of bars) {
      lo = Math.min(lo, b.l, b.s20 == null ? Infinity : b.s20, b.s200 == null ? Infinity : b.s200);
      hi = Math.max(hi, b.h, b.s20 == null ? -Infinity : b.s20, b.s200 == null ? -Infinity : b.s200);
    }
    const span = hi - lo || 1;
    lo -= span * 0.06;
    hi += span * 0.06;
    const y = (v) => padT + (hi - v) / (hi - lo) * ph;
    const step = pw / bars.length;
    const x = (i) => padL + step * i + step / 2;

    const line = cssVar("--line") || "#32382c";
    const muted = cssVar("--muted") || "#a39a82";
    const up = cssVar("--up") || "#7dcea0";
    const down = cssVar("--down") || "#e07a6a";
    const text = cssVar("--text") || "#f3ebd4";

    ctx.font = "10px 'IBM Plex Mono', ui-monospace, monospace";
    ctx.lineWidth = 1;
    const ticks = 4;
    for (let i = 0; i <= ticks; i++) {
      const v = lo + (hi - lo) * i / ticks;
      const yy = Math.round(y(v)) + 0.5;
      ctx.strokeStyle = line;
      ctx.beginPath();
      ctx.moveTo(padL, yy);
      ctx.lineTo(W - padR, yy);
      ctx.stroke();
      ctx.fillStyle = muted;
      ctx.textAlign = "left";
      ctx.fillText(num(v, 0), W - padR + 6, yy + 3);
    }
    // time labels, and day breaks
    let lastDay = null;
    const labelEvery = Math.max(1, Math.round(bars.length / (W < 480 ? 4 : 6)));
    bars.forEach((b, i) => {
      const day = ctDay(b.t);
      if (lastDay && day !== lastDay) {
        ctx.strokeStyle = line;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(x(i) - step / 2, padT);
        ctx.lineTo(x(i) - step / 2, padT + ph);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      lastDay = day;
      if (i % labelEvery === 0) {
        ctx.fillStyle = muted;
        ctx.textAlign = "center";
        ctx.fillText(ctShort(b.t), x(i), H - 7);
      }
    });

    const bw = Math.max(1.5, step * 0.66);
    bars.forEach((b, i) => {
      const color = b.c >= b.o ? up : down;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(Math.round(x(i)) + 0.5, y(b.h));
      ctx.lineTo(Math.round(x(i)) + 0.5, y(b.l));
      ctx.stroke();
      const top = y(Math.max(b.o, b.c));
      const bot = y(Math.min(b.o, b.c));
      ctx.fillRect(x(i) - bw / 2, top, bw, Math.max(1, bot - top));
    });

    function lineSeries(key, color) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      let started = false;
      bars.forEach((b, i) => {
        if (b[key] == null) return;
        if (!started) { ctx.moveTo(x(i), y(b[key])); started = true; }
        else ctx.lineTo(x(i), y(b[key]));
      });
      ctx.stroke();
    }
    lineSeries("s200", "#c792ea");
    lineSeries("s20", "#6fb3e0");

    // last price marker
    const lp = m.price;
    if (lp != null) {
      const yy = Math.round(y(lp)) + 0.5;
      ctx.strokeStyle = text;
      ctx.setLineDash([2, 3]);
      ctx.beginPath();
      ctx.moveTo(padL, yy);
      ctx.lineTo(W - padR, yy);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = text;
      const label = num(lp);
      ctx.font = "bold 10px 'IBM Plex Mono', ui-monospace, monospace";
      const tw = ctx.measureText(label).width + 8;
      ctx.fillRect(W - padR + 2, yy - 7, Math.min(tw, padR - 3), 14);
      ctx.fillStyle = cssVar("--bg") || "#10120e";
      ctx.textAlign = "left";
      ctx.fillText(label, W - padR + 6, yy + 3);
    }
  }
  window.addEventListener("resize", () => { if (lastMarket) drawChart(lastMarket.mnq); });

  /* ---------- Roth ---------- */
  function fmtLevel(p, label) {
    if (p == null) return "n/a";
    return num(p) + (label ? " (" + label + ")" : "");
  }

  function trigCard(r) {
    return '<article class="trig ' + r.status + '">' +
      '<div class="trig-top"><span class="trig-ticker">' + esc(r.ticker) + '</span><span class="badge ' + r.status + '">' + r.status + "</span>" +
      (r.atResistance ? '<span class="badge RES">AT RESISTANCE</span>' : "") +
      '<span class="trig-sleeve">' + esc(r.sleeve) + '</span><span class="trig-price">' + money(r.close) + ' <span class="' + cls(r.changePct) + '">' + pct(r.changePct) + "</span></span></div>" +
      '<div class="trig-cond">' + esc(r.condition) + (r.triggerLevel != null ? ": " + esc(fmtLevel(r.triggerLevel, r.triggerLevelLabel)) : "") + "</div>" +
      '<div class="trig-detail">' + esc(r.detail) + " · RSI " + num(r.rsi, 1) + "</div></article>";
  }

  function renderRoth(data) {
    const R = data.roth;
    if (!R) return;
    const rows = R.tickers || [];
    const sess = R.lastSession ? new Date(R.lastSession + "T12:00:00Z") : null;
    const sessLabel = sess ? new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric", year: "numeric" }).format(sess) : "";
    $("roth-updated").textContent = "Daily closes through " + sessLabel + " · data updated " + data.generatedAtCt;
    setPill($("roth-market"), R.market && R.market.open, R.market ? R.market.label : "");
    const note = $("roth-note");
    if (R.market && !R.market.open) {
      note.hidden = false;
      note.textContent = "US stock market closed. Statuses use the " + sessLabel + " daily close.";
    } else {
      note.hidden = false;
      note.textContent = "US stock market open. Daily bars include today's session so far, so statuses can change before the close.";
    }
    const trig = rows.filter((r) => r.status === "TRIGGERED");
    const near = rows.filter((r) => r.status === "NEAR");
    $("roth-active").innerHTML = trig.length ? trig.map(trigCard).join("") : '<p class="empty">No ticker meets its plan trigger on the latest daily bar.</p>';
    $("roth-near").innerHTML = near.length ? near.map(trigCard).join("") : '<p class="empty">No ticker is near its trigger level.</p>';
    $("roth-count").textContent = rows.length;

    const order = { TRIGGERED: 0, NEAR: 1, WATCH: 2 };
    const sorted = rows.slice().sort((a, b) => order[a.status] - order[b.status] || (a.distToTriggerPct ?? 99) - (b.distToTriggerPct ?? 99));
    const tb = $("roth-table").querySelector("tbody");
    tb.innerHTML = sorted.map((r) =>
      '<tr><td class="tk">' + esc(r.ticker) + '<div class="muted tiny" style="margin:0">' + esc(r.sleeve) + '</div></td>' +
      '<td><span class="badge ' + r.status + '">' + r.status + "</span></td>" +
      '<td class="num">' + num(r.close) + "</td>" +
      '<td class="num ' + cls(r.changePct) + '">' + pct(r.changePct) + "</td>" +
      '<td class="num">' + num(r.rsi, 1) + "</td>" +
      '<td class="num">' + num(r.sma20) + "</td>" +
      '<td class="num">' + num(r.sma50) + "</td>" +
      '<td class="num">' + num(r.sma200) + "</td>" +
      '<td class="lvl">' + esc(fmtLevel(r.triggerLevel, r.triggerLevelLabel)) + "</td>" +
      '<td class="num">' + (r.distToTriggerPct != null ? num(r.distToTriggerPct, 1) + "%" : "n/a") + "</td></tr>"
    ).join("");
    $("roth-cards").innerHTML = sorted.map((r) =>
      '<div class="wc"><div class="wc-top"><span class="tk">' + esc(r.ticker) + '</span><span class="badge ' + r.status + '">' + r.status + '</span><span class="muted tiny" style="margin:0">' + esc(r.sleeve) + '</span><span class="px">' + num(r.close) + ' <span class="' + cls(r.changePct) + '">' + pct(r.changePct) + "</span></span></div>" +
      '<div class="wc-grid"><div><span class="k">RSI</span><span>' + num(r.rsi, 1) + '</span></div><div><span class="k">20 DMA</span><span>' + num(r.sma20) + '</span></div><div><span class="k">50 DMA</span><span>' + num(r.sma50) + '</span></div><div><span class="k">200 DMA</span><span>' + num(r.sma200) + "</span></div></div>" +
      '<div class="wc-lvl">' + esc(r.condition) + ": " + esc(fmtLevel(r.triggerLevel, r.triggerLevelLabel)) + (r.distToTriggerPct != null ? " · " + num(r.distToTriggerPct, 1) + "% away" : "") + "</div>" +
      '<div class="wc-lvl">' + esc(r.detail) + "</div></div>"
    ).join("");

    $("roth-rules").innerHTML = (R.rules || []).map((x) => "<li><b>" + esc(x.sleeve) + ":</b> " + esc(x.rule) + "</li>").join("");
    const lg = R.statusLegend || {};
    $("roth-legend").textContent = ["TRIGGERED", "NEAR", "WATCH"].map((k) => k + ": " + (lg[k] || "")).join(" ");
  }

  /* ---------- refresh all ---------- */
  $("refresh-all").addEventListener("click", () => {
    refreshMetals();
    refreshMarket();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      refreshMetals();
      refreshMarket();
    }
  });

  refreshMetals();
  refreshMarket();
  setInterval(refreshMarket, 60000);

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
  }
})();
