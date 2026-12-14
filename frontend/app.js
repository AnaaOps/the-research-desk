const { useState, useEffect, useRef } = React;
const html = htm.bind(React.createElement);

const STATUS_TEXT = { idle: "Ready", pending: "Waiting", running: "Working", done: "Complete", partial: "Partial", failed: "Failed" };
const STEPS = [
  { key: "market", title: "Market", detail: "Yahoo Finance" },
  { key: "news", title: "News", detail: "Company headlines" },
  { key: "macro", title: "Macro", detail: "Economic indicators" },
  { key: "fundamentals", title: "Fundamentals", detail: "Company ratios" },
  { key: "synthesis", title: "Memo", detail: "Research synthesis" },
  { key: "verify", title: "Fact check", detail: "Claim review" },
];
const EXAMPLES = [["AAPL", "Apple"], ["MSFT", "Microsoft"], ["GOOGL", "Alphabet"], ["TSLA", "Tesla"],
                  ["RELIANCE.NS", "Reliance"], ["TCS.NS", "TCS"]];
const RANGES = [["1M", 22], ["3M", 66], ["6M", Infinity]];
const NAV_ITEMS = [["research", "Research", "search"], ["watchlist", "Watchlist", "star"], ["history", "History", "history"], ["about", "About", "info"]];
const FUND_ROWS = [
  ["market_cap", "Market cap", "cap"], ["revenue", "Revenue (last 12 months)", "cap"], ["trailing_pe", "P/E ratio", "num"],
  ["forward_pe", "Forward P/E", "num"], ["price_to_book", "Price to book", "num"], ["eps_trailing", "Earnings per share", "num"],
  ["profit_margin_pct", "Profit margin", "pct"], ["beta", "Beta", "num"], ["week52_high", "52-week high", "num"],
  ["week52_low", "52-week low", "num"], ["sector", "Sector", "text"], ["industry", "Industry", "text"]];
const FUND_WHY = {
  timeout: "Yahoo Finance was too slow to answer.", no_data: "Yahoo Finance has no fundamentals for this ticker.",
  malformed: "Yahoo Finance sent something unreadable.", upstream_error: "Yahoo Finance could not be reached.",
  busy: "Several lookups are already waiting on Yahoo Finance." };

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    credentials: "same-origin",
    headers: { Accept: "application/json", ...(options.headers || {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof body.detail === "string" ? body.detail
      : Array.isArray(body.detail) ? body.detail.map((item) => item.msg).join(" ") : "";
    const error = new Error(detail || `Request failed (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return body;
}

const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
const date = (s) => {
  const d = new Date(s);
  return s && !isNaN(d) ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
};
const money = (n) => (n == null || !Number.isFinite(Number(n)) ? "–" : Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const compact = (n) => (n == null || !Number.isFinite(Number(n)) ? "–" : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(Number(n)));
const signed = (n) => (n == null || !Number.isFinite(Number(n)) ? "–" : (n > 0 ? "+" : "") + Number(n).toFixed(2));

const chartDateTime = (s) => {
  const d = new Date(s);
  if (!s || isNaN(d)) return "";
  const label = date(s);
  return typeof s === "string" && /[T ]\d{2}:\d{2}/.test(s)
    ? `${label} · ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`
    : label;
};

function Link({ url, children }) {
  return safeUrl(url) ? html`<a href=${url} target="_blank" rel="noreferrer">${children}</a>` : html`<span>${children}</span>`;
}

function verificationLabel(job, busy) {
  if (job?.verification?.status) {
    return { passed: "Passed", revised: "Revised", flagged: "Flagged", skipped: "Skipped" }[job.verification.status]
      || job.verification.status;
  }
  return STATUS_TEXT[job?.agents?.verify || (busy ? "running" : "idle")];
}

function NavIcon({ name }) {
  const icon = {
    search: html`<circle cx="10.5" cy="10.5" r="6.25" /><path d="m15 15 4.25 4.25" />`,
    history: html`<path d="M3.75 12a8.25 8.25 0 1 0 2.4-5.84L3.75 8.5" /><path d="M3.75 4.5v4h4" /><path d="M12 7.5v5l3.1 1.8" />`,
    star: html`<path d="m12 3.8 2.5 5.1 5.6.8-4 4 .9 5.6L12 16.6l-5 2.7.9-5.6-4-4 5.6-.8L12 3.8Z" />`,
    info: html`<circle cx="12" cy="12" r="8.25" /><path d="M12 11v5" /><path d="M12 7.5h.01" />`,
    admin: html`<path d="M12 3.2 19 6v5.1c0 4.4-2.9 7.7-7 9.7-4.1-2-7-5.3-7-9.7V6l7-2.8Z" /><path d="m9 11.8 2 2 4-4.2" />`,
  }[name];
  return html`<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">${icon}</svg>`;
}

function AgentStatusCards({ job, busy }) {
  return html`<section class="agent-grid" aria-label="Research progress">
    <p class="eyebrow progress-label">RESEARCH PROGRESS</p>
    ${STEPS.map((step) => {
      const status = job ? (job.agents[step.key] || "pending") : (busy ? "running" : "idle");
      const verification = step.key === "verify" ? job?.verification?.status : null;
      const marketStatus = step.key === "market" ? job?.market_status : null;
      const tone = verification || status;
      const label = step.key === "verify" ? verificationLabel(job, busy)
        : step.key === "market" && marketStatus === "timeout" ? "Timeout"
          : step.key === "market" && marketStatus === "partial" ? "Partial"
            : STATUS_TEXT[status];
      return html`<article key=${step.key} class=${"agent-card status-" + status}>
        <div class="agent-card-heading">
          <div class="agent-card-name"><h2>${step.title}</h2><p>${step.detail}</p></div>
          <span class=${"status-pill status-pill-" + tone}>${label}</span>
        </div>
      </article>`;
    })}
  </section>`;
}

function Sidebar({ page, setPage, historyCount, home, user, onLogout, loggingOut }) {
  const initials = (user.name || user.email).split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
  const navItems = user.role === "admin" ? [...NAV_ITEMS, ["admin", "Admin", "admin"]] : NAV_ITEMS;
  return html`<aside class="sidebar">
    <a class="brand" href="/" onClick=${home} aria-label="The Research Desk home">
      <span class="brand-mark" aria-hidden="true">RD</span>
      <span class="brand-name">The Research Desk<small>EQUITY RESEARCH</small></span>
    </a>
    <p class="sidebar-label">WORKSPACE</p>
    <nav class="sidebar-nav" aria-label="Main navigation">
      ${navItems.map(([key, label, icon]) => html`<button key=${key} type="button"
        class=${"nav-link " + (page === key ? "active" : "")}
        aria-current=${page === key ? "page" : undefined}
        onClick=${() => setPage(key)}>
        <${NavIcon} name=${icon} /><span>${label}</span>
        ${key === "history" && historyCount > 0 && html`<span class="nav-count">${historyCount}</span>`}
      </button>`)}
    </nav>
    <div class="sidebar-footer">
      <div class="sidebar-account">
        <span class="sidebar-avatar" aria-hidden="true">${initials}</span>
        <div class="sidebar-account-copy"><b>${user.name}</b><small>${user.email}</small></div>
        <button class="sidebar-logout" type="button" onClick=${onLogout} disabled=${loggingOut}
          aria-label=${loggingOut ? "Signing out" : "Sign out"} title=${loggingOut ? "Signing out" : "Sign out"}>
          ${loggingOut ? "…" : "Sign out"}
        </button>
      </div>
      <div class="sidebar-note"><span class="sidebar-dot" aria-hidden="true"></span>
        <div><b>Independent research</b><small>Evidence, clearly presented</small></div></div>
    </div>
  </aside>`;
}

function WorkspaceHeader({ page, ticker, setTicker, busy, research, devTimeoutSimulationEnabled,
                           simulateTimeout, setSimulateTimeout }) {
  const headings = {
    research: ["Equity research", "Follow price action, company reporting and macro context."],
    watchlist: ["Watchlist", "Prices for the tickers you follow."],
    history: ["Research archive", "Return to reports saved from previous company research."],
    about: ["About The Research Desk", "A transparent view of market data and supporting evidence."],
    admin: ["Administration", "Manage visibility into registered accounts and research activity."],
  };
  const [title, description] = headings[page] || headings.research;
  return html`<header class="workspace-header">
    <div class="workspace-heading">
      <p class="eyebrow">THE RESEARCH DESK <span> / </span>${page.toUpperCase()}</p>
      <h1>${title}</h1>
      <p>${description}</p>
    </div>
    ${page !== "admin" && html`<form class="search-form" onSubmit=${(e) => { e.preventDefault(); research(ticker, simulateTimeout); }}>
      <label for="ticker">Ticker symbol</label>
      <div class="search-control">
        <input id="ticker" aria-label="Stock ticker" value=${ticker} maxlength="20" autocomplete="off"
          placeholder="AAPL, MSFT or TCS.NS" onInput=${(e) => setTicker(e.target.value.toUpperCase())} />
        <button class="button" disabled=${busy} type="submit">${busy ? "Working…" : "Research"}</button>
      </div>
      ${devTimeoutSimulationEnabled && html`<label class="dev-simulation-toggle">
        <input type="checkbox" checked=${simulateTimeout} onChange=${(e) => setSimulateTimeout(e.target.checked)} />
        <span>Simulate Yahoo Finance timeout for this request</span>
        <small>Development only · bypasses cached reports</small>
      </label>`}
    </form>`}
  </header>`;
}

function PriceChart({ points }) {
  const [range, setRange] = useState("6M");
  const [hover, setHover] = useState(null);
  const [size, setSize] = useState({ width: 1000, height: 320 });
  const svgRef = useRef(null);
  useEffect(() => {
    const node = svgRef.current;
    if (!node) return;
    const updateSize = () => {
      const box = svgRef.current?.getBoundingClientRect();
      if (!box) return;
      const width = Math.max(1, Math.round(box.width));
      const height = Math.max(1, Math.round(box.height));
      setSize((current) => current.width === width && current.height === height
        ? current : { width, height });
    };
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(updateSize);
    if (observer) observer.observe(node);
    else window.addEventListener("resize", updateSize);
    updateSize();
    return () => {
      if (observer) observer.disconnect();
      else window.removeEventListener("resize", updateSize);
    };
  }, [Boolean(points && points.length >= 2)]);
  if (!points || points.length < 2) return html`<p class="muted">No price history.</p>`;
  const data = points.slice(-Math.min(points.length, RANGES.find((r) => r[0] === range)[1]));
  const W = size.width, H = size.height, L = 8, R = 70, T = 12, B = 26;
  const values = data.map((p) => p.close);
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const x = (i) => L + (i / (data.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / span) * (H - T - B);
  const coords = data.map((p, i) => [x(i), y(p.close)]);
  const line = coords.reduce((path, p1, i) => {
    if (i === 0) return `M${p1[0].toFixed(1)},${p1[1].toFixed(1)}`;
    const p0 = coords[i - 1], before = coords[Math.max(0, i - 2)], after = coords[Math.min(coords.length - 1, i + 1)];
    const c1x = p0[0] + (p1[0] - before[0]) / 6;
    const c1y = p0[1] + (p1[1] - before[1]) / 6;
    const c2x = p1[0] - (after[0] - p0[0]) / 6;
    const c2y = p1[1] - (after[1] - p0[1]) / 6;
    return `${path}C${c1x.toFixed(1)},${c1y.toFixed(1)} ${c2x.toFixed(1)},${c2y.toFixed(1)} ${p1[0].toFixed(1)},${p1[1].toFixed(1)}`;
  }, "");
  const change = ((data[data.length - 1].close - data[0].close) / data[0].close) * 100;
  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const svgX = ((e.clientX - box.left) / box.width) * W;
    const plotX = Math.max(L, Math.min(W - R, svgX));
    const i = Math.round(((plotX - L) / (W - L - R)) * (data.length - 1));
    setHover(Math.max(0, Math.min(data.length - 1, i)));
  };
  const point = hover === null ? null : data[hover];
  return html`<figure class="chart">
    <figcaption>
      <span class="ranges">${RANGES.map(([r]) => html`<button type="button" key=${r} class=${r === range ? "on" : ""}
        onClick=${() => { setRange(r); setHover(null); }}>${r}</button>`)}</span>
      <span>${point ? `${date(point.date)}  ·  ${money(point.close)}`
                    : html`<b class=${change < 0 ? "down" : "up"}>${signed(change)}%</b> over this period`}</span>
    </figcaption>
    <svg ref=${svgRef} viewBox=${`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Closing price chart" class=${change < 0 ? "fall" : "rise"}
         onPointerMove=${onMove} onPointerLeave=${() => setHover(null)}
         onPointerCancel=${() => setHover(null)}>
      <defs><linearGradient id="price-area-gradient" x1="0" y1=${T} x2="0" y2=${H - B} gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#089B7B" stop-opacity="0.18" />
        <stop offset="100%" stop-color="#56C9B0" stop-opacity="0" />
      </linearGradient></defs>
      ${[0, 0.25, 0.5, 0.75, 1].map((f) => html`<g key=${f}>
        <line class="grid" x1=${L} x2=${W - R} y1=${y(lo + f * span)} y2=${y(lo + f * span)} />
        <text x=${W - R + 8} y=${y(lo + f * span) + 4}>${(lo + f * span).toFixed(span < 10 ? 2 : 0)}</text></g>`)}
      <text x=${L} y=${H - 6}>${date(data[0].date)}</text>
      <text x=${W - R} y=${H - 6} text-anchor="end">${date(data[data.length - 1].date)}</text>
      <path class="area" d=${`${line}L${x(data.length - 1)},${H - B}L${L},${H - B}Z`} />
      <path class="line" d=${line} />
      ${point && html`<g class="chart-tracking" aria-hidden="true">
        <line class="crosshair-vertical" x1=${x(hover)} x2=${x(hover)} y1=${T} y2=${H - B} />
        <line class="crosshair-horizontal" x1=${L} x2=${W - R} y1=${y(point.close)} y2=${y(point.close)} />
        <circle class="tracking-marker" cx=${x(hover)} cy=${y(point.close)} r="5" />
        <rect class="tracking-axis-label" x=${W - R + 3} y=${y(point.close) - 9} width=${R - 6} height="18" rx="2" />
        <text class="tracking-axis-text" x=${W - R + 6} y=${y(point.close) + 4}>${money(point.close)}</text>
        <g class="tracking-tooltip" transform=${`translate(${Math.max(L, Math.min(W - 184, x(hover) + 12))},${Math.max(T, Math.min(H - B - 50, y(point.close) - 52))})`}>
          <rect width="174" height="46" rx="3" />
          <text class="tracking-tooltip-price" x="10" y="18">${money(point.close)}</text>
          <text class="tracking-tooltip-date" x="10" y="35">${chartDateTime(point.date)}</text>
        </g>
      </g>`}
    </svg>
  </figure>`;
}

function ReliabilityTab({ job }) {
  const reliability = job.reliability;
  if (!reliability) return html`<section class="dashboard-panel empty-state"><h2>Reliability score unavailable</h2>
    <p>This report did not return a reliability breakdown.</p></section>`;
  const level = reliability.score >= 75 ? "good" : reliability.score >= 50 ? "fair" : "weak";
  const scoreValue = Math.max(0, Math.min(100, Number(reliability.score) || 0));
  const components = [
    ["Completeness", reliability.completeness], ["Freshness", reliability.freshness],
    ["Source quality", reliability.source_quality], ["Consistency", reliability.consistency],
  ];
  const missing = ["market", "news", "macro", "fundamentals"].filter((key) => job.agents[key] === "failed" || (key !== "fundamentals" && !Object.keys(job.data[key] || {}).length));
  const warnings = [...new Set([...(reliability.notes || []), ...(job.errors || [])])];
  return html`<div class="reliability-tab">
    <section class="reliability-summary dashboard-panel">
      <div class=${"score-ring score-" + level} style=${{ "--score": `${scoreValue}%` }}>
        <div><strong>${reliability.score}</strong><span>/ 100</span></div>
      </div>
      <div><p class="eyebrow">EVIDENCE QUALITY</p><h2>${level.charAt(0).toUpperCase() + level.slice(1)} confidence in the collected evidence</h2>
        <p>This score describes the completeness, freshness, source quality and consistency of the evidence. It does not predict where a stock price will go.</p></div>
    </section>
    <section class="dashboard-panel score-breakdown">
      <div class="section-heading"><div><p class="eyebrow">SCORE BREAKDOWN</p><h2>Evidence dimensions</h2></div></div>
      <div class="score-components">${components.map(([label, value]) => {
        const amount = Math.max(0, Math.min(100, Number(value) || 0));
        return html`<div key=${label} class="score-component">
          <div class="score-component-label"><span>${label}</span><b>${value}</b></div>
          <div class="score-track" role="progressbar" aria-label=${label} aria-valuemin="0" aria-valuemax="100" aria-valuenow=${amount}>
            <span style=${{ width: `${amount}%` }}></span>
          </div>
        </div>`;
      })}</div>
    </section>
    <div class="reliability-notices">
      <section class="dashboard-panel notice-panel"><h2>Missing data</h2>
        ${missing.length ? html`<ul>${missing.map((key) => html`<li key=${key}>${key.charAt(0).toUpperCase() + key.slice(1)} evidence is unavailable.</li>`)}</ul>`
          : html`<p class="empty-inline">Every research agent returned evidence.</p>`}
      </section>
      <section class="dashboard-panel notice-panel"><h2>Warnings and notes</h2>
        ${warnings.length ? html`<ul>${warnings.map((item, i) => html`<li key=${i}>${item}</li>`)}</ul>`
          : html`<p class="empty-inline">No additional reliability warnings.</p>`}
      </section>
    </div>
    <${Trace} events=${job.events} />
  </div>`;
}

function FactCheck({ check, stage }) {
  let tone = "unavailable", title = "Fact check unavailable", message = "No fact-check result was returned for this memo. Check its figures against the listed sources.";
  let details = [];
  if (check?.status === "passed") {
    tone = "passed";
    title = "Fact check passed";
    message = "The review found no unresolved factual issues against the collected evidence.";
  } else if (check?.status === "revised") {
    tone = "revised";
    title = "Memo revised after fact check";
    message = "The first draft had issues and was rewritten once. The points identified in the first draft are shown below.";
    details = check.fixed || [];
  } else if (check?.status === "flagged") {
    tone = "flagged";
    title = "Points need review";
    message = "The check found unresolved claims. Verify these points against the sources before relying on the memo.";
    details = check.issues || [];
  } else if (check?.status === "skipped") {
    tone = "skipped";
    title = "Fact check skipped";
    message = "This memo has no completed fact-check result. Verify figures and claims against the listed sources.";
  } else if (!check && stage !== "memo_ready" && stage !== "failed") {
    tone = "pending";
    title = "Fact check pending";
    message = "The memo review has not reported a result yet.";
  }
  return html`<section id="factcheck" class=${"check check-" + tone} aria-live="polite">
    <div class="check-heading"><strong>${title}</strong><span class=${"check-badge badge-" + tone}>${tone === "unavailable" ? "Unavailable" : tone}</span></div>
    <p>${message}</p>
    ${details.length > 0 && html`<ul>${details.map((item, i) => html`<li key=${i}>${item}</li>`)}</ul>`}
  </section>`;
}

function NewsItem({ headline, sources }) {
  const source = headline.url ? sources.find((item) => item.url === headline.url) : null;
  return html`<li class="news-item">
    <p><${Link} url=${headline.url}>${headline.title}<//></p>
    <div class="news-meta"><span>${date(headline.published) || "Date unavailable"}</span>
      ${source && html`<span>${source.name}</span>`}
      ${headline.sentiment && headline.sentiment !== "neutral" && html`<span class=${"sentiment sentiment-" + headline.sentiment}>${headline.sentiment}</span>`}
    </div>
  </li>`;
}

function NewsPreview({ news, sources }) {
  const headlines = news?.headlines || [];
  const preview = headlines.slice(0, 4);
  const remaining = headlines.slice(4);
  if (!headlines.length) return html`<p class="empty-inline">No recent news was returned for this report.</p>`;
  return html`<div class="news-preview">
    ${news.sentiment_method && html`<p class="muted small">Tone judged by ${news.sentiment_method === "AI model" ? "an AI model" : "a keyword count"}.
      ${news.unrelated_removed ? `${news.unrelated_removed} unrelated article(s) removed.` : ""}</p>`}
    <ul class="headlines">${preview.map((headline, i) => html`<${NewsItem} key=${headline.url || i} headline=${headline} sources=${sources} />`)}</ul>
    ${remaining.length > 0 && html`<details class="more-news">
      <summary>Show ${remaining.length} more headline(s)</summary>
      <ul class="headlines">${remaining.map((headline, i) => html`<${NewsItem} key=${headline.url || i} headline=${headline} sources=${sources} />`)}</ul>
    </details>`}
  </div>`;
}

function NewsTab({ news, sources }) {
  const headlines = news?.headlines || [];
  return html`<div class="news-tab">
    <div class="section-heading"><div><p class="eyebrow">COMPANY HEADLINES</p><h2>Full news coverage</h2></div>
      <span class="muted small">${headlines.length} headlines</span></div>
    ${news.sentiment_method && html`<p class="muted small">Tone judged by ${news.sentiment_method === "AI model" ? "an AI model" : "a keyword count"}.
      ${news.unrelated_removed ? `${news.unrelated_removed} unrelated article(s) removed.` : ""}</p>`}
    ${headlines.length
      ? html`<ul class="headlines">${headlines.map((headline, i) => html`<${NewsItem} key=${headline.url || i} headline=${headline} sources=${sources} />`)}</ul>`
      : html`<p class="empty-inline">No recent news was returned for this report.</p>`}
  </div>`;
}

function MacroPanel({ indicators }) {
  const entries = Object.entries(indicators || {});
  return html`<section class="dashboard-panel macro-panel">
    <div class="section-heading"><div><p class="eyebrow">UNITED STATES</p><h2>Macroeconomic indicators</h2></div></div>
    ${entries.length ? html`<div class="macro-list">${entries.map(([id, value]) => {
      const inflation = id === "CPIAUCSL" && value.yoy_inflation_pct !== undefined;
      const label = inflation ? "Inflation (year over year)" : value.label.replace(" (%)", "");
      const reading = inflation ? value.yoy_inflation_pct : value.latest;
      const unit = inflation || id !== "CPIAUCSL" ? "%" : "";
      return html`<div key=${id} class="macro-row">
        <div><span>${label}</span><small>${value.date ? `As of ${date(value.date)}` : "Latest available reading"}</small></div>
        <b>${reading}${unit}</b>
      </div>`;
    })}</div>` : html`<p class="empty-inline">Macroeconomic indicators are unavailable.</p>`}
  </section>`;
}

function OverviewTab({ job, market, news, macro }) {
  const priced = market.last_close != null;
  const marketStatus = job.market_status || (priced ? (market.unavailable_fields?.length ? "partial" : "success") : "error");
  const marketMessage = {
    success: "Validated Yahoo Finance market data.",
    partial: `Partial market data. Unavailable: ${(market.unavailable_fields || []).join(", ") || "some fields"}.`,
    timeout: "Yahoo Finance did not respond in time. Other research evidence may still be available.",
    error: "Market data could not be retrieved. Other research evidence may still be available.",
  }[marketStatus];
  return html`<div class="overview-tab">
    <section class="dashboard-panel market-panel">
      <div class="section-heading market-heading">
        <div><p class="eyebrow">MARKET SNAPSHOT</p><h2>Price and performance</h2></div>
        ${market.as_of && html`<span class="muted small">At close, ${date(market.as_of)}</span>`}
      </div>
      <p class=${"market-data-status market-data-" + marketStatus} role="status">${marketMessage}</p>
      ${priced ? html`<div class="market-summary">
        <div class="quote"><strong>${money(market.last_close)}</strong>
          ${market.change_1d !== undefined && html`<span class=${market.change_1d < 0 ? "down" : "up"}>
            ${signed(market.change_1d)} (${signed(market.change_1d_pct)}%) today</span>`}
        </div>
        <div class="metrics-grid">
          ${[["6-month change", market.change_6m_pct == null ? money(undefined)
              : html`<span class=${market.change_6m_pct < 0 ? "down" : "up"}>${signed(market.change_6m_pct)}%</span>`],
             ["6-month high", money(market.high_6m)], ["6-month low", money(market.low_6m)],
             ["20-day average", money(market.sma_20)], ["50-day average", money(market.sma_50)],
             ["Annualized volatility", market.volatility_annual_pct === undefined ? "—" : `${market.volatility_annual_pct}%`],
             ["Latest volume", compact(market.last_volume)], ["Average volume", compact(market.avg_volume)]]
            .map(([label, value]) => html`<div key=${label} class="metric-cell"><span>${label}</span><b>${value}</b></div>`)}
        </div>
      </div>` : html`<p class="empty-inline">Market data is unavailable for this report.</p>`}
      <div class="chart-wrap"><${PriceChart} points=${market.history} /></div>
    </section>

    <div class="overview-panels">
      <section class="dashboard-panel news-panel">
        <div class="section-heading"><div><p class="eyebrow">COMPANY HEADLINES</p><h2>Recent news</h2></div>
          <span class="muted small">${(news.headlines || []).length} headlines</span></div>
        <${NewsPreview} news=${news} sources=${job.sources || []} />
      </section>
      <${MacroPanel} indicators=${macro} />
    </div>
  </div>`;
}

function MemoTab({ job, memo }) {
  return html`<div class="memo-tab">
    <div class="memo-toolbar">
      <div><p class="eyebrow">RESEARCH MEMO</p>
        <p class="muted small">Generated ${date(job.created_at)} · ${memo.written_by === "template"
          ? "Filled in from a fixed template" : `Written by ${memo.written_by}`}</p></div>
      <a class="button plain" href=${`/api/research/${job.job_id}/memo.md`}>Download memo</a>
    </div>
    <${FactCheck} check=${job.verification} stage=${job.stage} />
    <div class="memo-layout">
      <section class="memo-copy dashboard-panel">
        <p class="memo-lead">${memo.final_summary}</p>
        <h3>Price analysis</h3><p>${memo.market_overview}</p>
        <h3>News analysis</h3><p>${memo.news_summary}</p>
        <h3>Economic context</h3><p>${memo.economic_context}</p>
      </section>
      <aside class="memo-aside dashboard-panel">
        <h2>Risks to keep in mind</h2>
        ${memo.risks.filter((r) => r && r.trim()).length ? html`<ul>${memo.risks.filter((r) => r && r.trim()).map((item, i) => html`<li key=${i}>${item}</li>`)}</ul>` : html`<p class="empty-inline">No risks were listed in this memo.</p>`}
        ${memo.disagreements.length > 0 && html`<div class="memo-disagreements"><h3>Where evidence disagrees</h3>
          <ul>${memo.disagreements.map((item, i) => html`<li key=${i}>${item}</li>`)}</ul></div>`}
      </aside>
    </div>
    <p class="memo-disclaimer">${memo.disclaimer}</p>
  </div>`;
}

function sourceCategory(source, newsUrls) {
  const name = (source.name || "").toLowerCase();
  const url = (source.url || "").toLowerCase();
  if (name.startsWith("fred:") || url.includes("fred.stlouisfed.org")) return "macro";
  if (name.includes("yahoo finance (yfinance)") || url.includes("finance.yahoo.com/quote/")) return "market";
  if ((source.url && newsUrls.has(source.url)) || name.includes("finnhub") || url.includes("/news")) return "news";
  return "news";
}

function SourcesTab({ job }) {
  const sources = job.sources || [];
  const newsUrls = new Set((job.data.news?.headlines || []).map((headline) => headline.url).filter(Boolean));
  const groups = [
    ["market", "Market sources", "Price and volume evidence"],
    ["news", "News sources", "Company headlines and publisher records"],
    ["macro", "Macro sources", "Economic indicator records"],
  ];
  return html`<div class="sources-tab">
    <div class="sources-intro"><div><p class="eyebrow">EVIDENCE TRAIL</p><h2>Sources used in this report</h2>
      <p>Each source is listed with its available date and a validated link.</p></div>
      <span class="source-total">${sources.length} sources</span></div>
    ${groups.map(([key, title, description]) => {
      const items = sources.filter((source) => sourceCategory(source, newsUrls) === key);
      return html`<section key=${key} class="source-group">
        <div class="source-group-heading"><div><h3>${title}</h3><p>${description}</p></div><span>${items.length}</span></div>
        ${items.length ? html`<ul class="source-list">${items.map((source, i) => html`<li key=${source.url || `${source.name}-${i}`} class="source-row">
          <div class="source-main"><b>${source.name}</b><span>${date(source.data_as_of || source.fetched_at) || "Date unavailable"}</span></div>
          <div class="source-url">${safeUrl(source.url)
            ? html`<${Link} url=${source.url}>${source.url}<//>`
            : html`<span class="muted">URL unavailable</span>`}</div>
        </li>`)}</ul>` : html`<p class="source-empty">No ${key} sources were returned for this report.</p>`}
      </section>`;
    })}
  </div>`;
}

function Report({ job, retry, watched, toggleWatch }) {
  const [activeTab, setActiveTab] = useState("overview");
  const { memo, data } = job;
  const market = data.market || {}, news = data.news || {}, macro = data.macro || {};
  const company = market.name && market.name !== job.ticker ? `${market.name} (${job.ticker})` : job.ticker;
  const tabs = [["overview", "Overview"], ["fundamentals", "Fundamentals"], ["memo", "Research Memo"], ["news", "News"],
                ["sources", "Sources"], ["reliability", "Reliability"]];
  return html`<article class="report">
    <header class="report-heading">
      <div><p class="eyebrow">RESEARCH REPORT</p><h1>${company}</h1>
        <p class="report-subtitle">${[market.exchange, market.currency].filter(Boolean).join(" · ") || `Ticker ${job.ticker}`}</p></div>
      <div class="report-heading-actions">
        <span class="report-date">Generated ${date(job.created_at)}</span>
        <button type="button" class=${"button secondary-button" + (watched ? " on" : "")} aria-pressed=${watched}
          onClick=${toggleWatch}>${watched ? "★ In watchlist" : "☆ Add to watchlist"}</button>
      </div>
    </header>
    ${(job.warnings || []).length > 0 && html`<div class="alert note" role="status">${job.warnings.map((w) => html`<p key=${w}>${w}</p>`)}</div>`}
    ${job.stage === "memo_ready" && html`<div class=${"report-completion" + (job.market_status === "timeout" ? " report-completion-partial" : "")} role="status">
      <strong>Research report complete</strong>
      <span>${job.market_status === "timeout"
        ? "Market Timeout · News and Macro evidence included · No market prices available"
        : "Synthesis and evidence review finished"}</span>
    </div>`}
    <nav class="report-tabs" role="tablist" aria-label="Report sections">
      ${tabs.map(([key, label]) => html`<button key=${key} type="button" role="tab"
        id=${`tab-${key}`} aria-controls=${`panel-${key}`} aria-selected=${activeTab === key}
        class=${activeTab === key ? "active" : ""} onClick=${() => setActiveTab(key)}>${label}</button>`)}
    </nav>
    <div class="report-panels">
      <section id="panel-overview" class="report-panel" role="tabpanel" aria-labelledby="tab-overview" hidden=${activeTab !== "overview"}>
        <${OverviewTab} job=${job} market=${market} news=${news} macro=${macro} />
      </section>
      <section id="panel-fundamentals" class="report-panel" role="tabpanel" aria-labelledby="tab-fundamentals" hidden=${activeTab !== "fundamentals"}>
        <${Fundamentals} job=${job} retry=${retry} />
      </section>
      <section id="panel-memo" class="report-panel" role="tabpanel" aria-labelledby="tab-memo" hidden=${activeTab !== "memo"}>
        <${MemoTab} job=${job} memo=${memo} />
      </section>
      <section id="panel-news" class="report-panel" role="tabpanel" aria-labelledby="tab-news" hidden=${activeTab !== "news"}>
        <${NewsTab} news=${news} sources=${job.sources || []} />
      </section>
      <section id="panel-sources" class="report-panel" role="tabpanel" aria-labelledby="tab-sources" hidden=${activeTab !== "sources"}>
        <${SourcesTab} job=${job} />
      </section>
      <section id="panel-reliability" class="report-panel" role="tabpanel" aria-labelledby="tab-reliability" hidden=${activeTab !== "reliability"}>
        <${ReliabilityTab} job=${job} />
      </section>
    </div>
  </article>`;
}

const when = (s) => new Date(s).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const pctClass = (n) => (n == null ? "" : n < 0 ? "down" : "up");

function fmtFund(kind, v, currency) {
  if (kind === "text") return v;
  if (kind === "cap") return `${currency ? currency + " " : ""}${compact(v)}`;
  if (kind === "pct") return v.toFixed(2) + "%";
  return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function Fundamentals({ job, retry }) {
  const f = job.data.fundamentals;
  const state = job.agents.fundamentals;
  if (!f || !state || state === "pending") return html`<section class="dashboard-panel empty-state"><h2>Fundamentals unavailable</h2><p>This report has no fundamentals section.</p></section>`;
  const currency = (job.data.market || {}).currency;
  const labels = Object.fromEntries(FUND_ROWS.map(([k, l]) => [k, l]));
  if (state === "failed") {
    return html`<section id="fundamentals" class="dashboard-panel">
      <h2>Fundamentals</h2>
      <div class="alert note" role="status">
        <b>Fundamentals could not be loaded.</b> ${FUND_WHY[f.reason] || ""}
        ${f.attempts ? ` We tried ${f.attempts} time${f.attempts === 1 ? "" : "s"}.` : ""}
        <p class="small">The price chart, news, economy and memo on this page do not depend on these figures, and the memo does not quote any.</p>
        <button type="button" class="button plain" onClick=${retry}>Try again</button>
      </div>
    </section>`;
  }
  const partial = state === "partial";
  return html`<section id="fundamentals" class="dashboard-panel">
    <h2>Fundamentals ${partial && html`<span class="badge warn">Partial</span>`}</h2>
    ${partial && html`<p class="muted small">Yahoo Finance did not provide every figure. Missing ones are marked, not estimated.</p>`}
    <table class="facts fund"><tbody>${FUND_ROWS.map(([key, label, kind]) => {
      const v = f.fields[key];
      return html`<tr key=${key}><th scope="row">${label}</th>
        <td class=${v === undefined ? "na" : ""}>${v === undefined ? "Not available" : fmtFund(kind, v, currency)}</td></tr>`;
    })}</tbody></table>
    ${f.rejected.length > 0 && html`<ul class="small muted">${f.rejected.map((r) => html`<li key=${r.field}>
      ${labels[r.field]}: Yahoo sent an invalid value (${r.reason}), so it is left out.</li>`)}</ul>`}
  </section>`;
}

function Trace({ events }) {
  if (!events || events.length === 0) return null;
  const t0 = new Date(events[0].at).getTime();
  return html`<details class="trace"><summary>How this report was built (${events.length} steps)</summary>
    <table class="list"><thead><tr><th>Step</th><th>Status</th><th class="num">Seconds in</th></tr></thead>
      <tbody>${events.map((e) => html`<tr key=${e.seq}><td>${e.node}</td><td>${e.status}${e.detail ? ` (${e.detail})` : ""}</td>
        <td class="num">${((new Date(e.at).getTime() - t0) / 1000).toFixed(2)}</td></tr>`)}</tbody></table>
  </details>`;
}

function Watchlist({ items, open, remove, add, loading }) {
  const [value, setValue] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    if (!value.trim()) return;
    try { await add(value.trim().toUpperCase()); setValue(""); setErr(""); } catch (x) { setErr(x.message); }
  };
  return html`<div>
    <form class="inline" onSubmit=${submit}>
      <input aria-label="Add ticker to watchlist" placeholder="Add a ticker, e.g. INFY.NS" maxlength="20" value=${value}
             onInput=${(e) => setValue(e.target.value.toUpperCase())} />
      <button class="button">Add</button>
    </form>
    ${err && html`<p class="alert" role="alert">${err}</p>`}
    ${loading ? html`<p class="muted empty">Loading prices…</p>` : items.length === 0
      ? html`<p class="muted empty">Nothing here yet. Add a ticker above, or use ☆ on any report.</p>`
      : html`<table class="list"><thead><tr><th>Ticker</th><th class="num">Price</th><th class="num">Change</th><th></th></tr></thead>
        <tbody>${items.map((w) => html`<tr key=${w.ticker}>
          <td><button type="button" class="text" onClick=${() => open(w.ticker)}>${w.ticker}</button></td>
          <td class="num">${w.price === null ? html`<span class="muted" title=${w.error}>n/a</span>` : `${w.currency ? w.currency + " " : ""}${money(w.price)}`}</td>
          <td class=${"num " + pctClass(w.change_pct)}>${w.change_pct == null ? "" : signed(w.change_pct) + "%"}</td>
          <td class="num"><button type="button" class="text subtle" aria-label=${"Remove " + w.ticker} onClick=${() => remove(w.ticker)}>Remove</button></td>
        </tr>`)}</tbody></table>`}
  </div>`;
}

function Indices({ items }) {
  if (!items) return html`<div class="indices"><p class="muted">Loading markets…</p></div>`;
  return html`<div class="indices">${items.map((x) => html`<div class="idx" key=${x.symbol}>
    <span class="muted small">${x.name}</span>
    <b>${x.price === null ? "n/a" : x.price.toLocaleString("en-US", { maximumFractionDigits: 2 })}</b>
    <span class=${"small " + pctClass(x.change_pct)}>${x.price === null ? "Unavailable" : signed(x.change_pct) + "%"}</span>
  </div>`)}</div>`;
}


function History({ items, open }) {
  if (!items.length) return html`<section class="history-empty">
    <div class="empty-mark" aria-hidden="true">H</div>
    <h2>No saved research yet</h2>
    <p>Reports you generate will appear here so you can return to them later.</p>
  </section>`;
  return html`<section class="history">
    <div class="section-heading"><div><p class="eyebrow">SAVED REPORTS</p><h2>Recently researched</h2></div>
      <span class="muted small">${items.length} reports</span></div>
    <div class="history-table-wrap"><table class="list"><thead><tr><th>Ticker</th><th>When</th><th class="num">Evidence score</th></tr></thead>
      <tbody>${items.map((h) => html`<tr key=${h.job_id}>
        <td><button type="button" class="text history-ticker" onClick=${() => open(h)}>${h.ticker}</button></td>
        <td>${new Date(h.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
        <td class="num">${h.score == null ? "—" : h.score}</td>
      </tr>`)}</tbody></table></div>
  </section>`;
}

function AdminDashboard({ request }) {
  const requestRef = useRef(request);
  requestRef.current = request;
  const [stats, setStats] = useState(null);
  const [statsLoading, setStatsLoading] = useState(true);
  const [statsError, setStatsError] = useState("");
  const [statsRetry, setStatsRetry] = useState(0);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [usersData, setUsersData] = useState(null);
  const [usersLoading, setUsersLoading] = useState(true);
  const [usersError, setUsersError] = useState("");
  const [usersRetry, setUsersRetry] = useState(0);
  const pageSize = 10;

  useEffect(() => {
    let active = true;
    setStatsLoading(true);
    setStatsError("");
    requestRef.current("/api/admin/stats").then((data) => {
      if (active) setStats(data);
    }).catch((err) => {
      if (active) setStatsError(err.message || "Could not load admin statistics.");
    }).finally(() => {
      if (active) setStatsLoading(false);
    });
    return () => { active = false; };
  }, [statsRetry]);

  useEffect(() => {
    let active = true;
    setUsersLoading(true);
    setUsersError("");
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
      if (search.trim()) params.set("search", search.trim());
      requestRef.current(`/api/admin/users?${params.toString()}`).then((data) => {
        if (active) setUsersData(data);
      }).catch((err) => {
        if (active) setUsersError(err.message || "Could not load the user directory.");
      }).finally(() => {
        if (active) setUsersLoading(false);
      });
    }, 180);
    return () => { active = false; clearTimeout(timer); };
  }, [page, pageSize, search, usersRetry]);

  const totalPages = Math.max(1, usersData?.total_pages || 0);
  return html`<section class="admin-dashboard" aria-label="Admin dashboard">
    <div class="admin-stats">
      <article class="admin-stat content-panel">
        <p class="eyebrow">REGISTERED USERS</p>
        ${statsLoading && !stats ? html`<p class="admin-stat-value" role="status">Loading…</p>`
          : statsError ? html`<p class="admin-stat-error" role="alert">${statsError}</p>`
          : html`<p class="admin-stat-value">${stats?.total_users ?? "—"}</p>`}
      </article>
      <article class="admin-stat content-panel">
        <p class="eyebrow">RESEARCH REPORTS</p>
        ${statsLoading && !stats ? html`<p class="admin-stat-value" role="status">Loading…</p>`
          : statsError ? html`<p class="admin-stat-error" role="alert">Statistics unavailable</p>`
          : html`<p class="admin-stat-value">${stats?.total_reports ?? "—"}</p>`}
      </article>
      ${statsError && html`<button class="button plain admin-retry" type="button" onClick=${() => setStatsRetry((value) => value + 1)}>Retry statistics</button>`}
    </div>

    <section class="admin-users content-panel">
      <div class="admin-users-heading">
        <div><p class="eyebrow">ACCOUNT DIRECTORY</p><h2>Registered users</h2></div>
        <label class="admin-search"><span>Search name or email</span>
          <input type="search" value=${search} maxlength="100" placeholder="Search accounts"
            onInput=${(event) => { setSearch(event.currentTarget.value); setPage(1); }} />
        </label>
      </div>
      ${usersError && html`<div class="alert" role="alert">${usersError}
        <button class="text admin-retry-link" type="button" onClick=${() => setUsersRetry((value) => value + 1)}>Try again</button>
      </div>`}
      <div class="admin-table-wrap">
        <table class="list admin-table">
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Signup date</th><th class="num">Reports</th></tr></thead>
          <tbody>
            ${usersLoading && html`<tr><td class="admin-table-state" colspan="5" role="status">Loading users…</td></tr>`}
            ${!usersLoading && !usersError && usersData?.users.length === 0 && html`<tr><td class="admin-table-state" colspan="5">${search.trim() ? "No users match that search." : "No registered users yet."}</td></tr>`}
            ${!usersLoading && usersData?.users.map((item) => html`<tr key=${item.id}>
              <td class="admin-user-name">${item.name}</td><td>${item.email}</td>
              <td><span class=${"admin-role " + (item.role === "admin" ? "is-admin" : "")}>${item.role}</span></td>
              <td>${date(item.created_at)}</td><td class="num">${item.report_count}</td>
            </tr>`)}
          </tbody>
        </table>
      </div>
      <footer class="admin-pagination">
        <span>${usersData ? `${usersData.total} accounts` : " "}</span>
        <div><span>Page ${usersData?.page || page} of ${totalPages}</span>
          <button class="button plain" type="button" disabled=${page <= 1 || usersLoading}
            onClick=${() => setPage((value) => Math.max(1, value - 1))} aria-label="Previous page">Previous</button>
          <button class="button plain" type="button" disabled=${!usersData || page >= totalPages || usersLoading}
            onClick=${() => setPage((value) => value + 1)} aria-label="Next page">Next</button>
        </div>
      </footer>
    </section>
  </section>`;
}

function About() {
  return html`<section class="about-grid">
    <article class="content-panel about-main">
      <p class="eyebrow">PURPOSE</p>
      <h2>Research, with its evidence in view.</h2>
      <p>The Research Desk brings together market prices, recent company news and US economic indicators in one research workspace. A memo summarizes the collected evidence, while a separate reliability score describes the evidence quality.</p>
      <p>Use the report as a starting point. Data may be delayed, incomplete or incorrectly classified, and the fact check only compares claims with the evidence collected for that report.</p>
      <p class="disclaimer">For research purposes only. This is not financial advice and does not make buy or sell recommendations.</p>
    </article>
    <article class="content-panel about-details">
      <p class="eyebrow">SOURCES</p>
      <h2>What the report uses</h2>
      <ul>
        <li><b>Market:</b> six months of price and volume history.</li>
        <li><b>News:</b> recent company headlines and sentiment labels.</li>
        <li><b>Macro:</b> US rates, inflation and unemployment indicators.</li>
        <li><b>Memo:</b> generated from the evidence available for the ticker.</li>
      </ul>
    </article>
  </section>`;
}

function Indices({ items }) {
  if (!items) return html`<div class="indices"><p class="muted">Loading markets…</p></div>`;
  return html`<div class="indices">${items.map((x) => html`<div class="idx" key=${x.symbol}>
    <span class="muted small">${x.name}</span>
    <b>${x.price === null ? "n/a" : x.price.toLocaleString("en-US", { maximumFractionDigits: 2 })}</b>
    <span class=${"small " + pctClass(x.change_pct)}>${x.price === null ? "Unavailable" : signed(x.change_pct) + "%"}</span>
  </div>`)}</div>`;
}


const Logo = () => html`<a class="brand" href="#/"><span class="brand-mark">RD</span>
  <span class="brand-name">The Research Desk<small>EQUITY RESEARCH</small></span></a>`;


function SiteNav() {
  const jumpTo = (e) => { const a = e.target.closest("a[data-to]"); if (a) { e.preventDefault(); scrollTo(a.dataset.to); } };
  return html`<header class="site" onClick=${jumpTo}><div class="inner">
    <${Logo} />
    <nav>
      <a class="plainlink hide-sm" href="#/" data-to="how">How it works</a>
      <a class="plainlink hide-sm" href="#/" data-to="features">Features</a>
      <a class="plainlink" href="#/login">Log in</a><a class="button" href="#/signup">Sign up</a>
    </nav>
  </div></header>`;
}

function Footer() {
  return html`<footer class="site"><div class="inner cols">
    <div><${Logo} /><p class="small muted">Multi-agent investment research. For study and research only. Not financial advice.</p></div>
    <div><b>Product</b><a href="#/signup">Create account</a><a href="#/login">Log in</a></div>
    <div><b>Project</b><a href="https://github.com/AnaaOps/the-research-desk" target="_blank" rel="noreferrer">Source on GitHub</a>
      <span class="small muted">An ESE project by Anushka Rajput, Alok Kharwar, Arpit and Angelina, CSE (AI), KIET.</span></div>
  </div></footer>`;
}

function scrollTo(id) { const el = document.getElementById(id); if (el) el.scrollIntoView({ behavior: "smooth" }); }

const FEATURES = [
  ["Four agents, one report", "Prices, news, the US economy and company fundamentals are collected at the same time, so a report takes seconds, not an afternoon."],
  ["Checked before you see it", "A fact checker compares every figure in the memo with the collected data and sends it back for a rewrite if something is off."],
  ["Honest about gaps", "If Yahoo Finance is slow or a field is missing, that part says so. Nothing is estimated or shown as zero."],
  ["An evidence score", "A 0 to 100 score rates how complete, fresh and well sourced the data is. It rates the evidence, never the stock."],
  ["Live watchlist", "Keep the tickers you follow in one place with current prices, and open a full report on any of them."],
  ["Every source listed", "Each report links the pages the data came from, with the time it was fetched, and the memo downloads as Markdown."],
];

function Home({ markets }) {
  const start = "#/signup";
  return html`<div class="home" onClick=${(e) => { const a = e.target.closest("a[data-to]"); if (a) { e.preventDefault(); scrollTo(a.dataset.to); } }}>
    <section class="hero">
      <h1>Research any stock<br />in seconds</h1>
      <p>Prices, news, the economy and company fundamentals in one place, with a written memo that is fact-checked
        against the data. US and Indian shares.</p>
      <p class="cta"><a class="button big" href=${start}>Sign up for free</a>
        <a class="button plain big" href="#/login">Log in</a></p>
      <div class="strip"><${Indices} items=${markets} /><p class="small muted">Live market indices, delayed.</p></div>
    </section>

    <section id="how" class="band">
      <h2>From ticker to memo in four steps</h2>
      <ol class="steps">
        <li><b>1. Collect</b><span>Four agents fetch prices, headlines, FRED economic data and fundamentals in parallel.</span></li>
        <li><b>2. Write</b><span>A language model drafts a short memo using only those figures.</span></li>
        <li><b>3. Check</b><span>A second pass checks each number and claim, with one rewrite if needed.</span></li>
        <li><b>4. Score</b><span>You get the memo, the sources and an evidence score.</span></li>
      </ol>
    </section>

    <section id="features" class="band alt">
      <h2>Built to be trusted, not just fast</h2>
      <div class="grid3">${FEATURES.map(([t, d]) => html`<div class="card" key=${t}><h3>${t}</h3><p>${d}</p></div>`)}</div>
    </section>

    <section class="band final">
      <h2>Start your first report</h2>
      <p>Free account. No card. Your research is saved for next time.</p>
      <a class="button big" href=${start}>Create your account</a>
    </section>
  </div>`;
}


function AuthPage({ onAuthenticate, initialMode }) {
  const [mode, setMode] = useState(initialMode === "signup" ? "signup" : "signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const signupMode = mode === "signup";

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    const cleanEmail = email.trim();
    if (signupMode && !name.trim()) return setError("Enter your name to create an account.");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) return setError("Enter a valid email address.");
    if (signupMode && password.length < 12) return setError("Use at least 12 characters for your password.");
    if (!password) return setError("Enter your password.");

    setBusy(true);
    try {
      await onAuthenticate(mode, signupMode
        ? { name: name.trim(), email: cleanEmail, password }
        : { email: cleanEmail, password });
    } catch (err) {
      setError(err.message || "We couldn't sign you in. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return html`<main class="auth-page">
    <div class="auth-shell">
      <header class="auth-header">
        <a class="auth-brand" href="#/" aria-label="The Research Desk">
          <span class="brand-mark" aria-hidden="true">RD</span>
          <span class="brand-name">The Research Desk<small>EQUITY RESEARCH</small></span>
        </a>
        <span class="auth-header-note">A considered view of the market</span>
      </header>

      <section class="auth-frame" aria-label=${signupMode ? "Create your account" : "Sign in to your account"}>
        <aside class="auth-story">
          <p class="eyebrow">RESEARCH, WITH ITS EVIDENCE IN VIEW</p>
          <h1>Read the company.<br />Follow the evidence.</h1>
          <p class="auth-story-copy">Market prices, company reporting and economic context, brought together in one thoughtful research workspace.</p>
          <div class="auth-story-rule"></div>
          <div class="auth-story-points">
            <div><span>01</span><p><b>See what moved</b><small>Price action and the context around it.</small></p></div>
            <div><span>02</span><p><b>Trace every claim</b><small>Sources stay close to the research.</small></p></div>
            <div><span>03</span><p><b>Keep your work</b><small>Your reports, in your own workspace.</small></p></div>
          </div>
          <span class="auth-story-mark" aria-hidden="true">RD</span>
        </aside>

        <section class="auth-form-panel">
          <div class="auth-mode-switch" role="group" aria-label="Account access">
            <button type="button" class=${"auth-mode " + (!signupMode ? "active" : "")}
              aria-pressed=${!signupMode} onClick=${() => { setMode("signin"); setError(""); }}>Sign in</button>
            <button type="button" class=${"auth-mode " + (signupMode ? "active" : "")}
              aria-pressed=${signupMode} onClick=${() => { setMode("signup"); setError(""); }}>Create account</button>
          </div>
          <p class="eyebrow auth-form-eyebrow">${signupMode ? "YOUR RESEARCH DESK" : "WELCOME BACK"}</p>
          <h2 id="auth-title">${signupMode ? "Make this space yours." : "Continue your research."}</h2>
          <p class="auth-intro">${signupMode
            ? "Create an account to save and return to your research."
            : "Sign in to pick up where your evidence left off."}</p>

          <form class="auth-form" onSubmit=${submit} noValidate>
            ${signupMode && html`<div class="auth-field">
              <label for="auth-name">Name</label>
              <input id="auth-name" class="auth-input" type="text" name="name" value=${name} maxlength="100"
                autocomplete="name" required onInput=${(event) => setName(event.currentTarget.value)} />
            </div>`}
            <div class="auth-field">
              <label for="auth-email">Email address</label>
              <input id="auth-email" class="auth-input" type="email" name="email" value=${email} maxlength="254"
                autocomplete="email" required onInput=${(event) => setEmail(event.currentTarget.value)} />
            </div>
            <div class="auth-field">
              <div class="auth-label-row"><label for="auth-password">Password</label>
                ${signupMode && html`<span>12 characters or more</span>`}</div>
              <input id="auth-password" class="auth-input" type="password" name="password" value=${password}
                minlength=${signupMode ? 12 : 1} maxlength="128"
                autocomplete=${signupMode ? "new-password" : "current-password"} required
                onInput=${(event) => setPassword(event.currentTarget.value)} />
            </div>
            ${error && html`<div class="auth-error" role="alert">${error}
              ${signupMode && error.toLowerCase().includes("already exists") && html`<button type="button"
                onClick=${() => { setMode("signin"); setError(""); }}>Go to sign in</button>`}
            </div>`}
            <button class="button auth-submit" type="submit" disabled=${busy}>
              ${busy ? (signupMode ? "Creating your account…" : "Signing you in…")
                : (signupMode ? "Create account" : "Sign in to your desk")}
              ${!busy && html`<span aria-hidden="true">→</span>`}
            </button>
          </form>
          <p class="auth-note">For research purposes only. Not financial advice.</p>
        </section>
      </section>
      <footer class="auth-footer"><span>THE RESEARCH DESK</span><span>Evidence, clearly presented.</span></footer>
    </div>
  </main>`;
}

function AuthLoading({ error, onRetry }) {
  return html`<main class="auth-page auth-loading-page">
    <div class="auth-loading-card">
      <a class="auth-brand" href="/" aria-label="The Research Desk">
        <span class="brand-mark" aria-hidden="true">RD</span>
        <span class="brand-name">The Research Desk<small>EQUITY RESEARCH</small></span>
      </a>
      ${error ? html`<p class="auth-error" role="alert">${error}</p>
        <button class="button auth-submit" type="button" onClick=${onRetry}>Try again</button>`
        : html`<div class="auth-loading-state" role="status"><span class="auth-spinner"></span>
          <p>Checking your research desk…</p></div>`}
    </div>
  </main>`;
}

function ChatAssistant({ job, request }) {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  const jobId = job.job_id;
  const endpoint = `/api/research/${encodeURIComponent(jobId)}/assistant`;

  // Load the saved conversation when the chat opens.
  useEffect(() => {
    if (!isOpen) return;

    let cancelled = false;

    async function loadMessages() {
      setLoadingHistory(true);
      setError("");

      try {
        const history = await request(endpoint);

        if (!cancelled) {
          setMessages(history);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Could not load conversation history.");
        }
      } finally {
        if (!cancelled) setLoadingHistory(false);
      }
    }

    loadMessages();

    return () => {
      cancelled = true;
    };
  }, [isOpen, jobId]);

  // Keep the latest message visible.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function sendMessage(event) {
    event.preventDefault();

    const text = question.trim();
    if (!text || loading) return;

    setQuestion("");
    setError("");
    setLoading(true);

    try {
      const result = await request(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text })
      });

      setMessages((previous) => [
        ...previous,
        { role: "user", content: text },
        {
          role: "assistant",
          content: result.answer,
          available: result.available,
          warning: result.warning
        }
      ]);
    } catch (err) {
      setQuestion(text);
      setError(err.message || "Unable to get an answer. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return html`
    <div class="assistant-widget">
      ${isOpen && html`
        <section class="assistant-panel" aria-label="Research Assistant">
          <header class="assistant-header">
            <div class="assistant-brand">
              <span class="assistant-avatar">AI</span>
              <div>
                <h2>Research Assistant</h2>
                <p>${job.ticker} · Report assistant</p>
              </div>
            </div>
            <button type="button" class="assistant-close"
              onClick=${() => setIsOpen(false)}
              aria-label="Close assistant">×</button>
          </header>

          <div class="assistant-messages" aria-live="polite">
            ${loadingHistory && html`
              <p class="assistant-empty">Loading conversation...</p>
            `}

            ${!loadingHistory && messages.length === 0 && html`
              <div class="assistant-empty">
                <span class="assistant-empty-icon">✦</span>
                <h3>Let's explore your research.</h3>
                <p>Ask questions about the figures, findings and evidence in this report.</p>
              </div>
            `}

            ${messages.map((message, index) => html`
              <article key=${index}
                class=${"assistant-message " +
                  (message.role === "user" ? "assistant-user" : "assistant-reply")}>
                <div class="assistant-bubble">${message.content}</div>
                ${message.warning && html`
                  <small class="assistant-warning">${message.warning}</small>
                `}
                ${message.available === false && html`
                  <small class="assistant-warning">Answer unavailable. This exchange may not be saved.</small>
                `}
              </article>
            `)}

            ${loading && html`
              <div class="assistant-message assistant-reply">
                <div class="assistant-bubble assistant-typing">
                  <span></span><span></span><span></span>
                </div>
              </div>
            `}

            <div ref=${bottomRef}></div>
          </div>

          ${error && html`
            <p class="assistant-error" role="alert">${error}</p>
          `}

          <form class="assistant-compose" onSubmit=${sendMessage}>
            <textarea
              value=${question}
              onInput=${(event) => setQuestion(event.target.value)}
              placeholder="Ask about this report..."
              aria-label="Your question"
              rows="2"
              maxlength="2000"
              disabled=${loading || loadingHistory}
            ></textarea>
            <button type="submit"
              disabled=${!question.trim() || loading || loadingHistory}
              aria-label="Send question">
              ↑
            </button>
          </form>

          <p class="assistant-disclaimer">
            Answers are based on report evidence, not investment advice.
          </p>
        </section>
      `}

      <button type="button" class="assistant-launcher"
        onClick=${() => setIsOpen((value) => !value)}
        aria-expanded=${isOpen}
        aria-label=${isOpen ? "Close Research Assistant" : "Open Research Assistant"}>
        <span aria-hidden="true">${isOpen ? "×" : "✦"}</span>
        ${!isOpen && html`<span>AI Assistant</span>`}
      </button>
    </div>
  `;
}


function App() {
  const [ticker, setTicker] = useState("");
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState([]);
  const [health, setHealth] = useState(null);
  const [simulateMarketTimeout, setSimulateMarketTimeout] = useState(false);
  const [page, setPage] = useState("research");
  const [authState, setAuthState] = useState("checking");
  const [authError, setAuthError] = useState("");
  const [user, setUser] = useState(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [markets, setMarkets] = useState(null);
  const [watchlist, setWatchlist] = useState([]);
  const [watchLoading, setWatchLoading] = useState(false);
  const [route, setRoute] = useState(location.hash);
  const csrfToken = useRef("");
  const run = useRef(0);   // a newer request makes older polling loops stop

  async function refreshCsrf() {
    const result = await api("/api/auth/csrf");
    csrfToken.current = result.csrf_token;
    return result.csrf_token;
  }

  async function authPost(path, payload, retry = true) {
    const token = csrfToken.current || await refreshCsrf();
    try {
      return await api(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify(payload),
      });
    } catch (err) {
      if (err.status === 403 && retry) {
        await refreshCsrf();
        return authPost(path, payload, false);
      }
      throw err;
    }
  }

  function clearPrivateState() {
    run.current++;
    setTicker(""); setJob(null); setHistory([]); setWatchlist([]); setHealth(null); setError(""); setBusy(false); setPage("research");
    setSimulateMarketTimeout(false);
  }

  async function expireSession() {
    clearPrivateState();
    csrfToken.current = "";
    setUser(null);
    setAuthState("anonymous");
    setAuthError("");
    refreshCsrf().catch(() => {});
  }

  async function privateApi(path, options = {}, retryCsrf = true) {
    const method = (options.method || "GET").toUpperCase();
    const stateChanging = !["GET", "HEAD", "OPTIONS"].includes(method);
    let requestOptions = options;
    if (stateChanging) {
      const token = csrfToken.current || await refreshCsrf();
      requestOptions = { ...options, headers: { ...(options.headers || {}), "X-CSRF-Token": token } };
    }
    try {
      return await api(path, requestOptions);
    } catch (err) {
      if (err.status === 403 && stateChanging && retryCsrf) {
        await refreshCsrf();
        return privateApi(path, options, false);
      }
      if (err.status === 401) await expireSession();
      throw err;
    }
  }

  async function loadHistory() {
    try { setHistory(await privateApi("/api/history")); } catch (_) {}
  }

  async function loadWatchlist() {
    setWatchLoading(true);
    try { setWatchlist(await privateApi("/api/watchlist")); } catch (_) {}
    setWatchLoading(false);
  }

  async function addWatch(symbol) {
    await privateApi("/api/watchlist", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify({ ticker: symbol }) });
    await loadWatchlist();
  }

  async function removeWatch(symbol) {
    await privateApi(`/api/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE" });
    await loadWatchlist();
  }

  const toggleWatch = async (symbol) => {
    try {
      if (watchlist.some((w) => w.ticker === symbol)) await removeWatch(symbol);
      else await addWatch(symbol);
    } catch (e) { setError(e.message); }
  };

  async function openRequestedReport() {
    const query = new URLSearchParams(location.search);
    if (query.get("job")) {
      const jobId = encodeURIComponent(query.get("job"));
      follow(() => privateApi(`/api/research/${jobId}`));
    } else if (query.get("ticker")) {
      research(query.get("ticker"));
    }
  }

  function initializeWorkspace() {
    loadHistory();
    loadWatchlist();
    api("/api/market/overview").then(setMarkets).catch(() => setMarkets([]));
    api("/api/health").then(setHealth).catch(() => {});
    openRequestedReport();
  }

  async function restoreSession() {
    setAuthState("checking");
    setAuthError("");
    try {
      const currentUser = await api("/api/auth/me");
      await refreshCsrf();
      setUser(currentUser);
      setAuthState("authenticated");
      initializeWorkspace();
    } catch (err) {
      clearPrivateState();
      setUser(null);
      csrfToken.current = "";
      if (err.status === 401) {
        try {
          await refreshCsrf();
          setAuthState("anonymous");
        } catch (_) {
          setAuthError("We couldn't prepare a secure sign-in. Please try again.");
          setAuthState("error");
        }
      } else {
        setAuthError(err.message === "Failed to fetch"
          ? "Cannot reach the Research Desk. Check your connection and try again."
          : "We couldn't restore your session. Please try again.");
        setAuthState("error");
      }
    }
  }

  async function authenticate(mode, payload) {
    const endpoint = mode === "signin" ? "login" : "signup";
    const currentUser = await authPost(`/api/auth/${endpoint}`, payload);
    csrfToken.current = ""; // login/signup changes the session; replace the anonymous CSRF token
    await refreshCsrf();
    setUser(currentUser);
    setAuthError("");
    setAuthState("authenticated");
    window.history.replaceState(null, "", location.pathname + location.search);   // leave #/login or #/signup behind
    initializeWorkspace();
  }

  async function logout() {
    setLoggingOut(true);
    setError("");
    try {
      await privateApi("/api/auth/logout", { method: "POST" });
      clearPrivateState();
      setUser(null);
      setAuthState("anonymous");
      location.hash = "#/";
      csrfToken.current = "";
      try { await refreshCsrf(); }
      catch (_) { setAuthError("You are signed out. Refresh the page to sign in again."); }
    } catch (err) {
      setError(err.message || "We couldn't sign you out. Please try again.");
    } finally {
      setLoggingOut(false);
    }
  }

  async function follow(start) {
    const mine = ++run.current;
    setBusy(true); setError(""); setJob(null);
    try {
      let current = await start();
      while (mine === run.current) {
        setJob(current);
        if (current.stage === "memo_ready" || current.stage === "failed") break;
        await new Promise((r) => setTimeout(r, 1000));
        current = await privateApi(`/api/research/${current.job_id}`);
      }
    } catch (e) {
      if (mine === run.current) setError(e.message === "Failed to fetch" ? "Cannot reach the server. Is it running?" : e.message);
    }
    if (mine === run.current) { setBusy(false); loadHistory(); }
  }

  const research = (symbol, simulateTimeout = false) => {
    const value = symbol.trim().toUpperCase();
    if (!value) return setError("Type a ticker first, for example AAPL.");
    setTicker(value);
    setPage("research");
    follow(() => privateApi("/api/research", { method: "POST", headers: { "Content-Type": "application/json" },
                                                 body: JSON.stringify({ ticker: value,
                                                   simulate_market_timeout: Boolean(simulateTimeout) }) }));
  };

  const open = (h) => { setTicker(h.ticker); setPage("research"); follow(() => privateApi(`/api/research/${h.job_id}`)); window.scrollTo(0, 0); };
  const home = (e) => { e.preventDefault(); run.current++; setJob(null); setError(""); setBusy(false); setTicker(""); setPage("research"); };

  useEffect(() => {
    restoreSession();
    api("/api/market/overview").then(setMarkets).catch(() => setMarkets([]));
    const onHash = () => setRoute(location.hash);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (authState === "checking" || authState === "error") {
    return html`<${AuthLoading} error=${authState === "error" ? authError : ""} onRetry=${restoreSession} />`;
  }
  if (authState === "anonymous") {
    if (route === "#/login" || route === "#/signup") {
      return html`<${AuthPage} key=${route} initialMode=${route === "#/signup" ? "signup" : "signin"} onAuthenticate=${authenticate} />`;
    }
    return html`<div class="page"><${SiteNav} /><${Home} markets=${markets} /><${Footer} /></div>`;
  }

  return html`<div class="app-shell">
    <${Sidebar} page=${page} setPage=${setPage} historyCount=${history.length} home=${home}
      user=${user} onLogout=${logout} loggingOut=${loggingOut} />
    <div class="workspace">
      <${WorkspaceHeader} page=${page} ticker=${ticker} setTicker=${setTicker} busy=${busy} research=${research}
        devTimeoutSimulationEnabled=${Boolean(health?.dev_timeout_simulation_enabled)}
        simulateTimeout=${simulateMarketTimeout} setSimulateTimeout=${setSimulateMarketTimeout} />
      <main class="workspace-main">
        ${error && html`<p class="alert" role="alert">${error}</p>`}

        ${page === "research" && html`<div class="research-page">
          <${AgentStatusCards} job=${job} busy=${busy} />
          ${!job && !busy && html`<${Indices} items=${markets} />`}
          ${!job && !busy && html`<section class="intro content-panel">
            <div><p class="eyebrow">PUBLIC MARKETS / RESEARCH BRIEF</p>
              <h2>Read the company. Follow the evidence.</h2>
              <p>Read price action alongside recent company reporting and economic context. Each brief keeps its sources and evidence review in view. For Indian listings, add .NS to the ticker.</p>
            </div>
            <div class="example-list"><span class="muted small">Explore</span>
              ${EXAMPLES.map(([t, name]) => html`<button key=${t} type="button" class="example-chip" onClick=${() => research(t)}>
                <b>${t}</b><span>${name}</span></button>`)}
            </div>
            ${health && !health.llm && html`<p class="muted small template-note">No language model key is set, so memos use a fixed template.</p>`}
          </section>`}
          ${job && job.errors.length > 0 && html`<div class="alert note"><b>Some data was missing</b>
            <ul>${job.errors.map((x) => html`<li key=${x}>${x}</li>`)}</ul></div>`}
          ${job && (job.warnings || []).length > 0 && !job.memo && html`<div class="alert note">${job.warnings.map((w) => html`<p key=${w}>${w}</p>`)}</div>`}
          ${job && job.stage === "failed" && !job.memo && html`<section class="empty-state content-panel">
            <h2>Research could not be completed.</h2><p>Review the error above and try the ticker again.</p>
            <button type="button" class="button secondary-button" onClick=${() => research(ticker)}>Try again</button>
          </section>`}
          
${job && job.memo && html`
  <${Report} job=${job} retry=${() => research(job.ticker)}
    watched=${watchlist.some((w) => w.ticker === job.ticker)} toggleWatch=${() => toggleWatch(job.ticker)} />
  <${ChatAssistant}
    key=${job.job_id}
    job=${job}
    request=${privateApi}
  />
`}

        </div>`}

        ${page === "watchlist" && html`<div class="page-content"><section class="dashboard-panel watchlist-panel">
          <div class="section-heading"><div><p class="eyebrow">WATCHLIST</p><h2>Your tickers</h2></div></div>
          <${Watchlist} items=${watchlist} loading=${watchLoading} open=${(t) => research(t)}
            add=${addWatch} remove=${(t) => removeWatch(t).catch((e) => setError(e.message))} />
        </section></div>`}

        ${page === "history" && html`<div class="page-content">
          <${History} items=${history} open=${open} />
        </div>`}

        ${page === "about" && html`<div class="page-content"><${About} /></div>`}
        ${page === "admin" && user?.role === "admin" && html`<div class="page-content"><${AdminDashboard} request=${privateApi} /></div>`}
      </main>
      <footer class="workspace-footer">
        <span>An ESE project by Anushka Rajput, Alok Kharwar, Arpit and Angelina · CSE (Artificial Intelligence), KIET.</span>
        <span>For research purposes only. Not financial advice.</span>
      </footer>
    
      </div>
    </div>`;
}

ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
