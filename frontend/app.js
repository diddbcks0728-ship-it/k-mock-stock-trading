const state = {
  symbol: "005930.KS",
  range: "1D",
  chartType: "area",
  side: "BUY",
  orderType: "MARKET",
  quote: null,
  portfolio: null,
  watchlist: [],
  chart: null,
  series: null,
  lastChartPoint: null,
  prevPrices: {},
  ws: null,
  darkMode: localStorage.getItem("kmock_dark") !== "false",
  lang: localStorage.getItem("kmock_lang") || "ko",
  font: localStorage.getItem("kmock_font") || "pretendard",
};

const FONT_MAP = {
  pretendard: '"Pretendard", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
  malgun: '"Malgun Gothic", "Apple SD Gothic Neo", sans-serif',
  system: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  mono: '"JetBrains Mono", "Consolas", "D2Coding", monospace',
};

const I18N = {
  ko: {
    brandSub: "실시간 시세 연동 모의주식",
    totalAssets: "총 자산",
    cashBalance: "예수금",
    stockValue: "주식 평가금",
    totalPnl: "총 손익",
    liveStream: "실시간 스트림",
    resetAccount: "계좌 초기화",
    settingsBtn: "⚙ 설정",
    settingsTitle: "설정",
    darkModeLabel: "다크 모드",
    darkModeDesc: "어두운 화면 테마를 사용합니다",
    englishLabel: "영어 (English)",
    englishDesc: "인터페이스를 영어로 표시합니다",
    fontLabel: "폰트 설정",
    fontDesc: "화면에 사용할 글꼴을 선택합니다",
    resetConfirmTitle: "계좌 초기화 확인",
    resetConfirmBody: "정말 계좌를 초기화하시겠습니까? 보유 종목과 거래 내역이 모두 삭제되며 초기 자본금 100,000,000원으로 복구됩니다.",
    cancel: "취소",
    confirmReset: "초기화 실행",
    watchlistHeader: "종목 검색 / 관심종목",
    searchPlaceholder: "티커 또는 종목명 (예: 005930, NVDA, PLTR)",
    refresh: "새로고침",
    buy: "매수",
    sell: "매도",
    market: "시장가",
    limit: "지정가",
    buySubmit: "매수 주문하기",
    sellSubmit: "매도 주문하기",
    tabHoldings: "보유 종목",
    tabOrders: "미체결 주문",
    tabTransactions: "거래 내역",
    resetDone: "계좌가 100,000,000원으로 초기화되었습니다.",
    marketOpen: "정규장 운영중",
    marketClosed: "장 마감 (직전 종가)",
  },
  en: {
    brandSub: "Real-Time Mock Stock Trading",
    totalAssets: "Total Assets",
    cashBalance: "Cash",
    stockValue: "Stock Value",
    totalPnl: "Total P&L",
    liveStream: "Live Stream",
    resetAccount: "Reset Account",
    settingsBtn: "⚙ Settings",
    settingsTitle: "Settings",
    darkModeLabel: "Dark Mode",
    darkModeDesc: "Use dark color theme",
    englishLabel: "English",
    englishDesc: "Display interface in English",
    fontLabel: "Font Family",
    fontDesc: "Choose the display font",
    resetConfirmTitle: "Confirm Account Reset",
    resetConfirmBody: "Are you sure you want to reset your account? All holdings and history will be cleared and cash will be restored to 100,000,000 KRW.",
    cancel: "Cancel",
    confirmReset: "Reset Now",
    watchlistHeader: "Search / Watchlist",
    searchPlaceholder: "Ticker or name (e.g. 005930, NVDA, PLTR)",
    refresh: "Refresh",
    buy: "Buy",
    sell: "Sell",
    market: "Market",
    limit: "Limit",
    buySubmit: "Place Buy Order",
    sellSubmit: "Place Sell Order",
    tabHoldings: "Holdings",
    tabOrders: "Open Orders",
    tabTransactions: "History",
    resetDone: "Account has been reset to 100,000,000 KRW.",
    marketOpen: "Market Open",
    marketClosed: "Market Closed (Last Close)",
  },
};

function t(key) {
  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.ko[key] || key;
}

const $ = (id) => document.getElementById(id);

function fmtNum(n, decimals = 0) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "-";
  return Number(n).toLocaleString("ko-KR", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function fmtPrice(val, currency) {
  if (val === null || val === undefined) return "-";
  if (currency === "KRW") return `${fmtNum(val, 0)}원`;
  return `$${fmtNum(val, 2)}`;
}

function fmtKrw(val) {
  if (val === null || val === undefined) return "-";
  return `${fmtNum(Math.round(val), 0)}원`;
}

function signPrefix(val) {
  return val > 0 ? "+" : "";
}

function colorClass(val) {
  if (val > 0) return "up";
  if (val < 0) return "down";
  return "muted";
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || "요청 처리 중 오류가 발생했습니다.");
  }
  return data;
}

// --- Chart ---
function initChart() {
  const container = $("chartContainer");
  container.innerHTML = "";
  if (!window.LightweightCharts) {
    container.innerHTML = '<div class="loading-text">차트 라이브러리를 불러오지 못했습니다.</div>';
    return;
  }
  state.chart = LightweightCharts.createChart(container, {
    layout: {
      background: { color: state.darkMode ? "#0b0f17" : "#ffffff" },
      textColor: state.darkMode ? "#8b9bb4" : "#64748b",
    },
    grid: {
      vertLines: { color: state.darkMode ? "#171f2e" : "#eef2f7" },
      horzLines: { color: state.darkMode ? "#171f2e" : "#eef2f7" },
    },
    rightPriceScale: { borderColor: state.darkMode ? "#232d3f" : "#dfe5ef" },
    timeScale: { borderColor: state.darkMode ? "#232d3f" : "#dfe5ef", timeVisible: true, secondsVisible: true },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
  });

  new ResizeObserver(() => {
    if (state.chart) {
      state.chart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight,
      });
    }
  }).observe(container);
}

async function loadChart() {
  if (!state.chart) initChart();
  if (!state.chart) return;
  try {
    const data = await api(`/api/chart/${encodeURIComponent(state.symbol)}?range=${state.range}`);
    const pts = data.points || [];

    if (state.series) {
      state.chart.removeSeries(state.series);
      state.series = null;
    }
    if (pts.length === 0) return;
    state.lastChartPoint = pts[pts.length - 1];

    if (state.chartType === "candle") {
      state.series = state.chart.addCandlestickSeries({
        upColor: "#f04452",
        downColor: "#3182f6",
        borderVisible: false,
        wickUpColor: "#f04452",
        wickDownColor: "#3182f6",
      });
      state.series.setData(
        pts.map((p) => ({
          time: p.time,
          open: p.open,
          high: p.high,
          low: p.low,
          close: p.close,
        }))
      );
    } else {
      const isUp = pts[pts.length - 1].close >= pts[0].close;
      const lineColor = isUp ? "#ff6b78" : "#5ea8ff";
      state.series = state.chart.addAreaSeries({
        lineColor,
        topColor: isUp ? "rgba(255, 107, 120, 0.52)" : "rgba(94, 168, 255, 0.52)",
        bottomColor: isUp ? "rgba(255, 107, 120, 0.08)" : "rgba(94, 168, 255, 0.08)",
        lineWidth: 2,
      });
      state.series.setData(pts.map((p) => ({ time: p.time, value: p.close })));
    }
    state.chart.timeScale().fitContent();
  } catch (e) {
    console.error(e);
  }
}

// --- Quote ---
async function loadQuote(force = false) {
  try {
    const q = await api(`/api/quote/${encodeURIComponent(state.symbol)}?force=${force}`);
    state.quote = q;
    renderQuote(q);
    updateOrderEstimate();
  } catch (e) {
    showFeedback(e.message, false);
  }
}

function triggerFlash(el, dir) {
  if (!el || !dir) return;
  el.classList.remove("flash-up", "flash-down");
  void el.offsetWidth;
  el.classList.add(dir > 0 ? "flash-up" : "flash-down");
}

function updateChartLiveTick(q) {
  if (!state.series || !state.lastChartPoint || q.symbol !== state.symbol || !q.market_open) return;
  const p = Number(q.price);
  if (!p) return;
  const last = state.lastChartPoint;

  if (state.chartType === "candle") {
    const updated = {
      time: last.time,
      open: last.open,
      high: Math.max(last.high, p),
      low: Math.min(last.low, p),
      close: p,
    };
    state.lastChartPoint = updated;
    state.series.update(updated);
  } else {
    state.lastChartPoint = { ...last, close: p };
    state.series.update({ time: last.time, value: p });
  }
}

function renderQuote(q) {
  const prevP = state.prevPrices[q.symbol];
  const tickDir = prevP !== undefined && q.price !== prevP ? (q.price > prevP ? 1 : -1) : 0;
  state.prevPrices[q.symbol] = q.price;

  $("stockName").textContent = q.name;
  $("stockSymbol").textContent = q.symbol;
  $("stockMarket").textContent = q.currency === "KRW" ? "KRX" : "US";
  const mktBadge = $("marketStatusBadge");
  mktBadge.textContent = q.market_open ? t("marketOpen") : t("marketClosed");
  mktBadge.className = `badge market-status-badge ${q.market_open ? "open" : "closed"}`;
  $("stockPrice").textContent = fmtPrice(q.price, q.currency);
  if (tickDir !== 0) triggerFlash($("stockPrice"), tickDir);

  const chgEl = $("stockChange");
  const cls = q.change > 0 ? "bg-up" : q.change < 0 ? "bg-down" : "muted";
  chgEl.className = `price-change ${cls}`;
  chgEl.textContent = `${signPrefix(q.change)}${fmtPrice(q.change, q.currency)} (${signPrefix(q.change_pct)}${q.change_pct.toFixed(2)}%)`;

  $("stockPriceKrw").textContent =
    q.currency !== "KRW" ? `≈ ${fmtKrw(q.price_krw)}` : "";

  $("statPrevClose").textContent = fmtPrice(q.prev_close, q.currency);
  $("statOpen").textContent = fmtPrice(q.open, q.currency);
  $("statHigh").textContent = fmtPrice(q.high, q.currency);
  $("statLow").textContent = fmtPrice(q.low, q.currency);
  $("statVolume").textContent = fmtNum(q.volume);
  $("statYearRange").textContent =
    q.year_high && q.year_low
      ? `${fmtPrice(q.year_high, q.currency)} / ${fmtPrice(q.year_low, q.currency)}`
      : "-";

  const dt = new Date(q.updated_at * 1000);
  $("updatedTime").textContent = `${q.simulated_tick ? "모의틱" : "실시간"} ${dt.toLocaleTimeString("ko-KR")}`;
  $("limitCurrencyLabel").textContent = q.currency;
  if (!$("limitPriceInput").value) {
    $("limitPriceInput").value = q.price;
  }

  const inWatch = state.watchlist.some((w) => w.symbol === q.symbol);
  $("toggleWatchlistBtn").textContent = inWatch ? "★" : "☆";
  updateChartLiveTick(q);
}

// --- Watchlist ---
async function loadWatchlist() {
  try {
    const data = await api("/api/watchlist");
    state.watchlist = data.items || [];
    renderWatchlist();
    if (state.quote) {
      const inWatch = state.watchlist.some((w) => w.symbol === state.quote.symbol);
      $("toggleWatchlistBtn").textContent = inWatch ? "★" : "☆";
    }
  } catch (e) {
    console.error(e);
  }
}

function renderWatchlist() {
  const container = $("watchlistContainer");
  if (state.watchlist.length === 0) {
    container.innerHTML = '<div class="loading-text">관심종목이 비어 있습니다.</div>';
    return;
  }
  container.innerHTML = state.watchlist
    .map((w) => {
      const active = w.symbol === state.symbol ? "active" : "";
      const cls = colorClass(w.change_pct);
      return `
        <div class="watch-item ${active}" data-symbol="${w.symbol}">
          <div class="watch-left">
            <span class="watch-name">${w.name}</span>
            <span class="watch-sym">${w.symbol}</span>
          </div>
          <div class="watch-right">
            <div class="watch-price">${fmtPrice(w.price, w.currency)}</div>
            <div class="watch-pct ${cls}">${signPrefix(w.change_pct)}${Number(w.change_pct).toFixed(2)}%</div>
          </div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".watch-item").forEach((el) => {
    el.addEventListener("click", () => selectSymbol(el.dataset.symbol));
  });
}

// --- Portfolio, Orders, Transactions ---
async function loadPortfolio() {
  try {
    const p = await api("/api/portfolio");
    state.portfolio = p;
    $("totalAssets").textContent = fmtKrw(p.total_assets_krw);
    $("cashBalance").textContent = fmtKrw(p.cash_krw);
    $("stockValue").textContent = fmtKrw(p.stock_value_krw);

    const pnlEl = $("totalPnl");
    pnlEl.className = `metric-value ${colorClass(p.total_pnl_krw)}`;
    pnlEl.textContent = `${signPrefix(p.total_pnl_krw)}${fmtKrw(p.total_pnl_krw)} (${signPrefix(p.total_return_pct)}${p.total_return_pct.toFixed(2)}%)`;

    renderHoldings(p.holdings || []);
    updateOrderEstimate();
  } catch (e) {
    console.error(e);
  }
}

function renderHoldings(holdings) {
  const body = $("holdingsBody");
  if (!holdings.length) {
    body.innerHTML = '<tr><td colspan="8" class="empty-cell">보유 종목이 없습니다.</td></tr>';
    return;
  }
  body.innerHTML = holdings
    .map((h) => {
      const cls = colorClass(h.pnl_krw);
      return `
        <tr>
          <td>
            <strong style="cursor:pointer" class="select-link" data-sym="${h.symbol}">${h.name}</strong>
            <div class="muted" style="font-size:11px">${h.symbol}</div>
          </td>
          <td class="num">${fmtNum(h.quantity, 0)}주</td>
          <td class="num">${fmtPrice(h.avg_price_native, h.currency)}</td>
          <td class="num">${fmtPrice(h.current_price_native, h.currency)}</td>
          <td class="num">${fmtKrw(h.valuation_krw)}</td>
          <td class="num ${cls}">${signPrefix(h.pnl_krw)}${fmtKrw(h.pnl_krw)}</td>
          <td class="num ${cls}">${signPrefix(h.pnl_pct)}${h.pnl_pct.toFixed(2)}%</td>
          <td class="center">
            <button class="btn btn-sm quick-sell-btn" data-sym="${h.symbol}">매도</button>
          </td>
        </tr>
      `;
    })
    .join("");

  body.querySelectorAll(".select-link").forEach((el) => {
    el.addEventListener("click", () => selectSymbol(el.dataset.sym));
  });
  body.querySelectorAll(".quick-sell-btn").forEach((el) => {
    el.addEventListener("click", async () => {
      await selectSymbol(el.dataset.sym);
      setOrderSide("SELL");
    });
  });
}

async function loadOrders() {
  try {
    const data = await api("/api/orders");
    const orders = data.orders || [];
    const body = $("ordersBody");
    if (!orders.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty-cell">지정가 주문 내역이 없습니다.</td></tr>';
      return;
    }
    body.innerHTML = orders
      .map((o) => {
        const sideLabel = o.side === "BUY" ? '<span class="up">매수</span>' : '<span class="down">매도</span>';
        const cancelBtn =
          o.status === "OPEN"
            ? `<button class="btn btn-sm cancel-order-btn" data-id="${o.id}">취소</button>`
            : "-";
        return `
          <tr>
            <td>${o.created_at.replace("T", " ")}</td>
            <td><strong>${o.name}</strong> <span class="muted">(${o.symbol})</span></td>
            <td>${sideLabel}</td>
            <td class="num">${fmtNum(o.quantity)}주</td>
            <td class="num">${fmtPrice(o.target_price_native, o.currency)}</td>
            <td>${o.status}</td>
            <td class="center">${cancelBtn}</td>
          </tr>
        `;
      })
      .join("");

    body.querySelectorAll(".cancel-order-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api(`/api/orders/${btn.dataset.id}`, { method: "DELETE" });
        loadOrders();
      });
    });
  } catch (e) {
    console.error(e);
  }
}

async function loadTransactions() {
  try {
    const data = await api("/api/transactions");
    const txs = data.transactions || [];
    const body = $("transactionsBody");
    if (!txs.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty-cell">거래 내역이 없습니다.</td></tr>';
      return;
    }
    body.innerHTML = txs
      .map((t) => {
        const sideLabel = t.side === "BUY" ? '<span class="up">매수</span>' : '<span class="down">매도</span>';
        const pnlHtml =
          t.side === "SELL"
            ? `<span class="${colorClass(t.realized_pnl_krw)}">${signPrefix(t.realized_pnl_krw)}${fmtKrw(t.realized_pnl_krw)}</span>`
            : "-";
        return `
          <tr>
            <td>${t.created_at.replace("T", " ")}</td>
            <td><strong>${t.name}</strong> <span class="muted">(${t.symbol})</span></td>
            <td>${sideLabel}</td>
            <td>${t.order_type === "MARKET" ? "시장가" : "지정가"}</td>
            <td class="num">${fmtNum(t.quantity)}주</td>
            <td class="num">${fmtPrice(t.price_native, t.currency)}</td>
            <td class="num">${fmtKrw(t.total_krw)}</td>
            <td class="num">${pnlHtml}</td>
          </tr>
        `;
      })
      .join("");
  } catch (e) {
    console.error(e);
  }
}

// --- Order Form ---
function setOrderSide(side) {
  state.side = side;
  document.querySelectorAll(".order-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.side === side);
  });
  const btn = $("submitOrderBtn");
  btn.className = `btn-submit ${side === "BUY" ? "buy" : "sell"}`;
  btn.textContent = side === "BUY" ? "매수 주문하기" : "매도 주문하기";
  updateOrderEstimate();
}

function updateOrderEstimate() {
  const q = state.quote;
  const p = state.portfolio;
  if (!q) return;

  const qty = Number($("quantityInput").value) || 0;
  const unitPrice =
    state.orderType === "LIMIT" ? Number($("limitPriceInput").value) || q.price : q.price;
  const estKrw = Math.round(qty * unitPrice * q.fx_rate);

  $("estUnitPrice").textContent = fmtPrice(unitPrice, q.currency);
  $("estTotalKrw").textContent = fmtKrw(estKrw);

  if (p) {
    if (state.side === "BUY") {
      const maxQty = unitPrice > 0 ? Math.floor(p.cash_krw / (unitPrice * q.fx_rate)) : 0;
      $("availableHelper").textContent = `최대 매수: ${fmtNum(maxQty)}주`;
    } else {
      const held = (p.holdings || []).find((h) => h.symbol === q.symbol);
      const avail = held ? held.quantity : 0;
      $("availableHelper").textContent = `보유 수량: ${fmtNum(avail)}주`;
    }
  }
}

function showFeedback(msg, ok = true) {
  const el = $("orderFeedback");
  el.textContent = msg;
  el.className = `feedback ${ok ? "ok" : "err"}`;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 4500);
}

async function selectSymbol(sym) {
  state.symbol = sym;
  $("limitPriceInput").value = "";
  $("searchDropdown").classList.add("hidden");
  renderWatchlist();
  sendWsConfig();
  await Promise.all([loadQuote(false), loadChart()]);
}

// --- Event Listeners ---
function bindEvents() {
  // Search
  let searchTimer = null;
  $("searchInput").addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    const q = e.target.value.trim();
    searchTimer = setTimeout(async () => {
      const data = await api(`/api/search?q=${encodeURIComponent(q)}`);
      const dd = $("searchDropdown");
      dd.innerHTML = (data.results || [])
        .map(
          (r) => `
          <div class="search-item" data-sym="${r.symbol}">
            <span><strong>${r.name}</strong> <span class="muted">${r.symbol}</span></span>
            <span class="badge">${r.market}</span>
          </div>
        `
        )
        .join("");
      dd.classList.remove("hidden");
      dd.querySelectorAll(".search-item").forEach((item) => {
        item.addEventListener("click", () => {
          $("searchInput").value = "";
          selectSymbol(item.dataset.sym);
        });
      });
    }, 180);
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-box")) {
      $("searchDropdown").classList.add("hidden");
    }
  });

  // Watchlist toggle
  $("toggleWatchlistBtn").addEventListener("click", async () => {
    if (!state.quote) return;
    const sym = state.quote.symbol;
    const exists = state.watchlist.some((w) => w.symbol === sym);
    if (exists) {
      await api(`/api/watchlist/${encodeURIComponent(sym)}`, { method: "DELETE" });
    } else {
      await api("/api/watchlist", {
        method: "POST",
        body: JSON.stringify({ symbol: sym, name: state.quote.name }),
      });
    }
    await loadWatchlist();
  });

  // Chart controls
  $("rangeButtons").querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("rangeButtons").querySelectorAll(".chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.range = btn.dataset.range;
      loadChart();
    });
  });

  $("chartTypeButtons").querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("chartTypeButtons").querySelectorAll(".chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.chartType = btn.dataset.type;
      loadChart();
    });
  });

  $("refreshQuoteBtn").addEventListener("click", () => {
    loadQuote(true);
    loadChart();
    loadPortfolio();
  });

  // Order panel
  document.querySelectorAll(".order-tab").forEach((btn) => {
    btn.addEventListener("click", () => setOrderSide(btn.dataset.side));
  });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.orderType = btn.dataset.otype;
      $("limitPriceRow").style.display = state.orderType === "LIMIT" ? "flex" : "none";
      if (state.orderType === "LIMIT" && state.quote && !$("limitPriceInput").value) {
        $("limitPriceInput").value = state.quote.price;
      }
      updateOrderEstimate();
    });
  });

  $("quantityInput").addEventListener("input", updateOrderEstimate);
  $("limitPriceInput").addEventListener("input", updateOrderEstimate);

  document.querySelectorAll(".pct-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.quote || !state.portfolio) return;
      const pct = Number(btn.dataset.pct);
      const unitPrice =
        state.orderType === "LIMIT"
          ? Number($("limitPriceInput").value) || state.quote.price
          : state.quote.price;
      let maxQty = 0;
      if (state.side === "BUY") {
        maxQty = Math.floor(state.portfolio.cash_krw / (unitPrice * state.quote.fx_rate));
      } else {
        const held = (state.portfolio.holdings || []).find((h) => h.symbol === state.quote.symbol);
        maxQty = held ? Math.floor(held.quantity) : 0;
      }
      $("quantityInput").value = Math.max(1, Math.floor(maxQty * pct));
      updateOrderEstimate();
    });
  });

  $("orderForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const qty = Number($("quantityInput").value);
    const targetPrice = Number($("limitPriceInput").value) || 0;
    const submitBtn = $("submitOrderBtn");
    submitBtn.disabled = true;
    try {
      const res = await api("/api/order", {
        method: "POST",
        body: JSON.stringify({
          symbol: state.symbol,
          side: state.side,
          order_type: state.orderType,
          quantity: qty,
          target_price: targetPrice,
        }),
      });
      if (res.status === "FILLED") {
        showFeedback(
          `${res.name} ${res.quantity}주 ${res.side === "BUY" ? "매수" : "매도"} 체결 완료! (${fmtKrw(res.total_krw)})`,
          true
        );
      } else {
        showFeedback(`${res.name} ${res.quantity}주 지정가 주문이 접수되었습니다.`, true);
      }
      await Promise.all([loadPortfolio(), loadOrders(), loadTransactions()]);
    } catch (err) {
      showFeedback(err.message, false);
    } finally {
      submitBtn.disabled = false;
    }
  });

  // Bottom tabs
  document.querySelectorAll(".bottom-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".bottom-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      $("tabHoldings").classList.toggle("hidden", tab !== "holdings");
      $("tabOrders").classList.toggle("hidden", tab !== "orders");
      $("tabTransactions").classList.toggle("hidden", tab !== "transactions");
      if (tab === "orders") loadOrders();
      if (tab === "transactions") loadTransactions();
    });
  });

  // Reset account modal
  $("resetAccountBtn").addEventListener("click", () => {
    $("resetConfirmModal").classList.remove("hidden");
  });
  const closeResetModal = () => $("resetConfirmModal").classList.add("hidden");
  $("closeResetModalBtn").addEventListener("click", closeResetModal);
  $("cancelResetBtn").addEventListener("click", closeResetModal);
  $("confirmResetBtn").addEventListener("click", async () => {
    closeResetModal();
    await api("/api/account/reset", { method: "POST", body: JSON.stringify({ cash_krw: 100000000 }) });
    await Promise.all([loadPortfolio(), loadOrders(), loadTransactions()]);
    showFeedback(t("resetDone"), true);
  });

  // Settings modal
  $("settingsBtn").addEventListener("click", () => {
    $("settingsModal").classList.remove("hidden");
  });
  $("closeSettingsBtn").addEventListener("click", () => {
    $("settingsModal").classList.add("hidden");
  });
  $("settingsModal").addEventListener("click", (e) => {
    if (e.target === $("settingsModal")) $("settingsModal").classList.add("hidden");
  });
  $("resetConfirmModal").addEventListener("click", (e) => {
    if (e.target === $("resetConfirmModal")) closeResetModal();
  });

  $("darkModeToggle").addEventListener("change", (e) => {
    state.darkMode = e.target.checked;
    localStorage.setItem("kmock_dark", String(state.darkMode));
    applyTheme();
  });

  $("englishModeToggle").addEventListener("change", (e) => {
    state.lang = e.target.checked ? "en" : "ko";
    localStorage.setItem("kmock_lang", state.lang);
    applyLanguage();
  });

  $("fontFamilySelect").addEventListener("change", (e) => {
    state.font = e.target.value;
    localStorage.setItem("kmock_font", state.font);
    applyFont();
  });
}

function applyFont() {
  const family = FONT_MAP[state.font] || FONT_MAP.pretendard;
  document.body.style.fontFamily = family;
  $("fontFamilySelect").value = state.font;
  if (state.chart) {
    state.chart.applyOptions({ layout: { fontFamily: family } });
  }
}

function applyPortfolioData(p) {
  state.portfolio = p;
  $("totalAssets").textContent = fmtKrw(p.total_assets_krw);
  $("cashBalance").textContent = fmtKrw(p.cash_krw);
  $("stockValue").textContent = fmtKrw(p.stock_value_krw);

  const pnlEl = $("totalPnl");
  pnlEl.className = `metric-value ${colorClass(p.total_pnl_krw)}`;
  pnlEl.textContent = `${signPrefix(p.total_pnl_krw)}${fmtKrw(p.total_pnl_krw)} (${signPrefix(p.total_return_pct)}${p.total_return_pct.toFixed(2)}%)`;

  renderHoldings(p.holdings || []);
  updateOrderEstimate();
}

function applyTheme() {
  document.body.classList.toggle("light-mode", !state.darkMode);
  $("darkModeToggle").checked = state.darkMode;
  if (state.chart) {
    state.chart.applyOptions({
      layout: {
        background: { color: state.darkMode ? "#0b0f17" : "#ffffff" },
        textColor: state.darkMode ? "#8b9bb4" : "#64748b",
      },
      grid: {
        vertLines: { color: state.darkMode ? "#171f2e" : "#eef2f7" },
        horzLines: { color: state.darkMode ? "#171f2e" : "#eef2f7" },
      },
      rightPriceScale: { borderColor: state.darkMode ? "#232d3f" : "#dfe5ef" },
      timeScale: { borderColor: state.darkMode ? "#232d3f" : "#dfe5ef" },
    });
  }
}

function applyLanguage() {
  $("englishModeToggle").checked = state.lang === "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  const brandSub = document.querySelector(".brand-sub");
  if (brandSub) brandSub.textContent = t("brandSub");
  const sidebarTitle = document.querySelector(".sidebar .panel-header h2");
  if (sidebarTitle) sidebarTitle.textContent = t("watchlistHeader");
  $("searchInput").placeholder = t("searchPlaceholder");
  $("refreshQuoteBtn").textContent = t("refresh");

  document.querySelector('.order-tab[data-side="BUY"]').textContent = t("buy");
  document.querySelector('.order-tab[data-side="SELL"]').textContent = t("sell");
  document.querySelector('.seg-btn[data-otype="MARKET"]').textContent = t("market");
  document.querySelector('.seg-btn[data-otype="LIMIT"]').textContent = t("limit");
  $("submitOrderBtn").textContent = state.side === "BUY" ? t("buySubmit") : t("sellSubmit");

  document.querySelector('.bottom-tab[data-tab="holdings"]').textContent = t("tabHoldings");
  document.querySelector('.bottom-tab[data-tab="orders"]').textContent = t("tabOrders");
  document.querySelector('.bottom-tab[data-tab="transactions"]').textContent = t("tabTransactions");
  if (state.quote) {
    $("marketStatusBadge").textContent = state.quote.market_open ? t("marketOpen") : t("marketClosed");
  }
  updateLivePillUI(state.ws && state.ws.readyState === WebSocket.OPEN);
}

function updateLivePillUI(connected = true) {
  const pill = $("liveStatusPill");
  const txt = $("liveStatusText");
  const active = $("autoRefreshCheck").checked;
  if (!connected) {
    pill.classList.add("offline");
    txt.textContent = state.lang === "en" ? "Reconnecting" : "재연결중";
  } else if (!active) {
    pill.classList.add("offline");
    txt.textContent = state.lang === "en" ? "Paused" : "일시정지";
  } else {
    pill.classList.remove("offline");
    txt.textContent = state.lang === "en" ? "LIVE 1s" : "LIVE 1초";
  }
}

function sendWsConfig() {
  updateLivePillUI(state.ws && state.ws.readyState === WebSocket.OPEN);
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(
      JSON.stringify({
        symbol: state.symbol,
        sim: false,
        active: $("autoRefreshCheck").checked,
      })
    );
  }
}

function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/stream`);
  state.ws = ws;

  ws.onopen = () => {
    updateLivePillUI(true);
    sendWsConfig();
  };

  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.quote && msg.quote.symbol === state.symbol) {
        state.quote = msg.quote;
        renderQuote(msg.quote);
      }
      if (msg.watchlist) {
        state.watchlist = msg.watchlist;
        renderWatchlist();
      }
      if (msg.portfolio) {
        applyPortfolioData(msg.portfolio);
      }
    } catch (e) {
      console.error(e);
    }
  };

  ws.onclose = () => {
    updateLivePillUI(false);
    setTimeout(connectWebSocket, 2000);
  };
}

async function init() {
  applyTheme();
  applyLanguage();
  applyFont();
  initChart();
  bindEvents();
  $("autoRefreshCheck").addEventListener("change", sendWsConfig);

  await loadQuote(false);
  await Promise.all([loadWatchlist(), loadChart(), loadPortfolio(), loadOrders(), loadTransactions()]);
  connectWebSocket();
}

init();
