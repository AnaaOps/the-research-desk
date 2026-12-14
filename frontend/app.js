const { useState, useEffect, useRef } = React;
const html = htm.bind(React.createElement);

const STEPS = [["market", "Prices"], ["news", "News"], ["macro", "Economy"], ["fundamentals", "Fundamentals"],
               ["synthesis", "Memo"], ["verify", "Fact check"]];
const STEP_TEXT = { pending: "waiting", running: "working", done: "done", partial: "partial", failed: "failed" };
const FUND_ROWS = [
  ["market_cap", "Market cap", "cap"], ["revenue", "Revenue (last 12 months)", "cap"], ["trailing_pe", "P/E ratio", "num"],
  ["forward_pe", "Forward P/E", "num"], ["price_to_book", "Price to book", "num"], ["eps_trailing", "Earnings per share", "num"],
  ["profit_margin_pct", "Profit margin", "pct"], ["beta", "Beta", "num"], ["week52_high", "52-week high", "num"],
  ["week52_low", "52-week low", "num"], ["sector", "Sector", "text"], ["industry", "Industry", "text"]];
const FUND_WHY = {
  timeout: "Yahoo Finance was too slow to answer.", no_data: "Yahoo Finance has no fundamentals for this ticker.",
  malformed: "Yahoo Finance sent something unreadable.", upstream_error: "Yahoo Finance could not be reached.",
  busy: "Several lookups are already waiting on Yahoo Finance." };
const EXAMPLES = [["AAPL", "Apple"], ["MSFT", "Microsoft"], ["GOOGL", "Alphabet"], ["TSLA", "Tesla"],
                  ["RELIANCE.NS", "Reliance"], ["TCS.NS", "TCS"]];
const RANGES = [["1M", 22], ["3M", 66], ["6M", Infinity]];

class ApiError extends Error { constructor(message, status) { super(message); this.status = status; } }

async function api(path, options) {
  const res = await fetch(path, options);
  const body = res.status === 204 ? {} : await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(body.detail) ? "Please check the form and try again." : body.detail;
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return body;
}
const post = (path, data) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

function useRoute() {
  const read = () => (location.hash.replace(/^#/, "") || "/").split("?")[0];
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const on = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
const go = (path) => { location.hash = path; };

const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
const date = (s) => {
  const d = new Date(s);
  return s && !isNaN(d) ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
};
const money = (n) => (n === undefined ? "–" : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const compact = (n) => (n === undefined ? "–" : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(n));
const signed = (n) => (n > 0 ? "+" : "") + n.toFixed(2);

function Link({ url, children }) {
  return safeUrl(url) ? html`<a href=${url} target="_blank" rel="noreferrer">${children}</a>` : html`<span>${children}</span>`;
}

function Progress({ job }) {
  return html`<p class="progress">
    ${STEPS.map(([key, label]) => {
      const status = job.agents[key] || "pending";
      return html`<span key=${key} class=${"agent " + status}>${label}: <b>${STEP_TEXT[status]}</b></span>`;
    })}
  </p>`;
}

function PriceChart({ points }) {
  const [range, setRange] = useState("6M");
  const [hover, setHover] = useState(null);
  if (!points || points.length < 2) return html`<p class="muted">No price history.</p>`;
  const data = points.slice(-Math.min(points.length, RANGES.find((r) => r[0] === range)[1]));
  const W = 640, H = 270, L = 6, R = 58, T = 10, B = 24;
  const values = data.map((p) => p.close);
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const x = (i) => L + (i / (data.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / span) * (H - T - B);
  const line = data.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.close).toFixed(1)}`).join("");
  const change = ((data[data.length - 1].close - data[0].close) / data[0].close) * 100;
  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((((e.clientX - box.left) / box.width) * W - L) / (W - L - R)) * (data.length - 1));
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
    <svg viewBox=${`0 0 ${W} ${H}`} role="img" aria-label="Closing price chart" class=${change < 0 ? "fall" : "rise"}
         onMouseMove=${onMove} onMouseLeave=${() => setHover(null)}>
      ${[0, 0.25, 0.5, 0.75, 1].map((f) => html`<g key=${f}>
        <line class="grid" x1=${L} x2=${W - R} y1=${y(lo + f * span)} y2=${y(lo + f * span)} />
        <text x=${W - R + 8} y=${y(lo + f * span) + 4}>${(lo + f * span).toFixed(span < 10 ? 2 : 0)}</text></g>`)}
      <text x=${L} y=${H - 6}>${date(data[0].date)}</text>
      <text x=${W - R} y=${H - 6} text-anchor="end">${date(data[data.length - 1].date)}</text>
      <path class="area" d=${`${line}L${x(data.length - 1)},${H - B}L${L},${H - B}Z`} />
      <path class="line" d=${line} />
      ${point && html`<g><line class="cross" x1=${x(hover)} x2=${x(hover)} y1=${T} y2=${H - B} />
        <circle cx=${x(hover)} cy=${y(point.close)} r="3.5" /></g>`}
    </svg>
  </figure>`;
}

function Rows({ rows }) {
  return html`<table class="facts"><tbody>${rows.map(([k, v]) => html`<tr key=${k}><th scope="row">${k}</th><td>${v}</td></tr>`)}</tbody></table>`;
}

function Evidence({ job }) {
  const r = job.reliability;
  const level = r.score >= 75 ? "good" : r.score >= 50 ? "fair" : "weak";
  return html`<section id="evidence">
    <h2>How reliable is this?</h2>
    <p>Evidence score <b class=${"score " + level}>${r.score} out of 100</b> (${level}). It rates the data behind
      this page. It says nothing about where the price will go.</p>
    <div class="split">
      <div>
        <${Rows} rows=${[["Completeness", r.completeness], ["Freshness", r.freshness],
                          ["Source quality", r.source_quality], ["Consistency", r.consistency]]} />
        ${r.notes.length > 0 && html`<ul class="small">${r.notes.map((n) => html`<li key=${n}>${n}</li>`)}</ul>`}
      </div>
      <div>
        <h3>Sources used (${job.sources.length})</h3>
        <ol class="sources">${job.sources.map((s, i) => html`<li key=${i}>
          <${Link} url=${s.url}>${s.name}<//> <span class="muted">${date(s.data_as_of)}</span></li>`)}</ol>
      </div>
    </div>
  </section>`;
}

function FactCheck({ check }) {
  if (!check || check.status === "skipped") return null;
  const text = {
    passed: "Fact check passed: the figures and claims match the collected data.",
    revised: `Fact check: the first draft had ${check.fixed.length} problem(s), so the memo was rewritten and now passes.`,
    flagged: "Fact check: please verify these points against the sources.",
  }[check.status];
  const list = check.status === "revised" ? check.fixed : check.issues;
  return html`<div id="factcheck" class=${"check " + check.status}>
    <p>${text}</p>
    ${list.length > 0 && (check.status === "flagged"
      ? html`<ul>${list.map((x) => html`<li key=${x}>${x}</li>`)}</ul>`
      : html`<details><summary>What was fixed</summary><ul>${list.map((x) => html`<li key=${x}>${x}</li>`)}</ul></details>`)}
  </div>`;
}

function fmtFund(kind, v, currency) {
  if (kind === "text") return v;
  if (kind === "cap") return `${currency ? currency + " " : ""}${compact(v)}`;
  if (kind === "pct") return v.toFixed(2) + "%";
  return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function Fundamentals({ job, retry }) {
  const f = job.data.fundamentals;
  const state = job.agents.fundamentals;
  if (!f || !state || state === "pending") return null;
  const currency = (job.data.market || {}).currency;
  const labels = Object.fromEntries(FUND_ROWS.map(([k, l]) => [k, l]));
  if (state === "failed") {
    return html`<section id="fundamentals">
      <h2>Fundamentals</h2>
      <div class="alert note" role="status">
        <b>Fundamentals could not be loaded.</b> ${FUND_WHY[f.reason] || ""}
        ${f.attempts ? ` We tried ${f.attempts} time${f.attempts === 1 ? "" : "s"}.` : ""}
        <p class="small">The price chart, news, economy and memo on this page do not depend on these figures, and the memo does not quote any.</p>
        <button type="button" class="btn ghost" onClick=${retry}>Try again</button>
      </div>
    </section>`;
  }
  const partial = state === "partial";
  return html`<section id="fundamentals">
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

function jump(e) {
  const a = e.target.closest("a[data-to]");
  if (!a) return;
  e.preventDefault();
  const el = document.getElementById(a.dataset.to);
  if (el) el.scrollIntoView({ behavior: "smooth" });
}

function Report({ job, retry, watched, toggleWatch }) {
  const { memo, data } = job;
  const m = data.market || {}, n = data.news || {}, e = data.macro || {};
  const priced = m.last_close !== undefined;
  return html`<article class="report">
    <div class="title">
      <div>
        <h1>${m.name && m.name !== job.ticker ? `${m.name} (${job.ticker})` : job.ticker}</h1>
        <p class="muted">${[m.exchange, m.currency].filter(Boolean).join(" · ")}</p>
      </div>
      <div class="actions">
        <button type="button" class=${"btn " + (watched ? "ghost on" : "ghost")} onClick=${toggleWatch}>${watched ? "★ In watchlist" : "☆ Add to watchlist"}</button>
        <a class="btn ghost" href=${`/api/research/${job.job_id}/memo.md`}>Download memo</a>
      </div>
    </div>

    ${priced && html`<div class="quote">
      <strong>${money(m.last_close)}</strong>
      ${m.change_1d !== undefined && html`<span class=${m.change_1d < 0 ? "down" : "up"}>
        ${signed(m.change_1d)} (${signed(m.change_1d_pct)}%)</span>`}
      <small>${m.as_of ? `At close, ${date(m.as_of)}` : ""}</small>
    </div>`}

    <nav class="tabs" onClick=${jump}>${priced && html`<a href="#/dashboard" data-to="overview">Overview</a>`}${job.data.fundamentals && job.agents.fundamentals !== "pending" && html`<a href="#/dashboard" data-to="fundamentals">Fundamentals</a>`}<a href="#/dashboard" data-to="memo">Memo</a>
      ${n.headlines && html`<a href="#/dashboard" data-to="news">News</a>`}<a href="#/dashboard" data-to="evidence">Reliability</a></nav>

    <section id="overview" class=${priced ? "overview" : ""}>
      ${priced && html`<${Rows} rows=${[
        ["6-month change", html`<span class=${m.change_6m_pct < 0 ? "down" : "up"}>${signed(m.change_6m_pct)}%</span>`],
        ["6-month high", money(m.high_6m)], ["6-month low", money(m.low_6m)],
        ["20-day average", money(m.sma_20)], ["50-day average", money(m.sma_50)],
        ["Volatility (yearly)", m.volatility_annual_pct + "%"],
        ["Volume", compact(m.last_volume)], ["Average volume", compact(m.avg_volume)]]} />`}
      ${priced && html`<${PriceChart} points=${m.history} />`}
    </section>

    <${Fundamentals} job=${job} retry=${retry} />

    <section id="memo">
      <h2>Research memo</h2>
      <p class="muted small">${date(job.created_at)} · ${memo.written_by === "template"
        ? "Filled in from a fixed template" : `Written by ${memo.written_by} from the data on this page`}</p>
      <${FactCheck} check=${job.verification} />
      <div class="split wide">
        <div class="prose">
          <p class="lead">${memo.final_summary}</p>
          <h3>Price</h3><p>${memo.market_overview}</p>
          <h3>News</h3><p>${memo.news_summary}</p>
          <h3>Economy</h3><p>${memo.economic_context}</p>
        </div>
        <aside>
          <h3>Risks to keep in mind</h3><ul>${memo.risks.map((x) => html`<li key=${x}>${x}</li>`)}</ul>
          ${memo.disagreements.length > 0 && html`<h3>Where the evidence disagrees</h3>
            <ul>${memo.disagreements.map((x) => html`<li key=${x}>${x}</li>`)}</ul>`}
          ${Object.keys(e).length > 0 && html`<h3>US economy</h3>
            <${Rows} rows=${Object.entries(e).map(([id, v]) => id === "CPIAUCSL"
              ? ["Inflation, year on year", v.yoy_inflation_pct + "%"]
              : [v.label.replace(" (%)", ""), v.latest + "%"])} />`}
        </aside>
      </div>
    </section>

    ${n.headlines && html`<section id="news">
      <h2>News</h2>
      ${n.sentiment_method && html`<p class="muted small">Tone judged by ${n.sentiment_method === "AI model" ? "an AI model" : "a keyword count"}.${
        n.unrelated_removed ? ` ${n.unrelated_removed} unrelated article(s) removed.` : ""}</p>`}
      <ul class="headlines">${n.headlines.map((h, i) => {
        const source = job.sources.find((s) => s.url === h.url);
        return html`<li key=${i}>
          <p><${Link} url=${h.url}>${h.title}<//></p>
          <small>${date(h.published)}${source ? ` · ${source.name}` : ""}${h.sentiment !== "neutral"
            ? html` · <span class=${h.sentiment === "positive" ? "up" : "down"}>${h.sentiment}</span>` : ""}</small>
        </li>`;
      })}</ul>
    </section>`}

    <${Evidence} job=${job} />
    <${Trace} events=${job.events} />
    <p class="muted small">${memo.disclaimer}</p>
  </article>`;
}



const when = (s) => new Date(s).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const pctClass = (n) => (n === undefined ? "" : n < 0 ? "down" : "up");

function History({ items, open }) {
  if (items.length === 0) return html`<p class="muted empty">Reports you run will be listed here.</p>`;
  return html`<table class="list"><thead><tr><th>Ticker</th><th>When</th><th class="num">Evidence score</th></tr></thead>
    <tbody>${items.map((h) => html`<tr key=${h.job_id}>
      <td><button type="button" class="text" onClick=${() => open(h)}>${h.ticker}</button></td>
      <td>${when(h.created_at)}</td><td class="num">${h.score}</td></tr>`)}</tbody></table>`;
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
      <button class="btn solid">Add</button>
    </form>
    ${err && html`<p class="alert" role="alert">${err}</p>`}
    ${loading ? html`<p class="muted empty">Loading prices…</p>` : items.length === 0
      ? html`<p class="muted empty">Nothing here yet. Add a ticker above, or use ☆ on any report.</p>`
      : html`<table class="list"><thead><tr><th>Ticker</th><th class="num">Price</th><th class="num">Change</th><th></th></tr></thead>
        <tbody>${items.map((w) => html`<tr key=${w.ticker}>
          <td><button type="button" class="text" onClick=${() => open(w.ticker)}>${w.ticker}</button></td>
          <td class="num">${w.price === null ? html`<span class="muted" title=${w.error}>n/a</span>` : `${w.currency ? w.currency + " " : ""}${money(w.price)}`}</td>
          <td class=${"num " + pctClass(w.change_pct)}>${w.change_pct === undefined ? "" : signed(w.change_pct) + "%"}</td>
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

// ---- live progress: WebSocket first, plain polling if the socket is unavailable ------------------------------
function watch(job, onUpdate) {
  return new Promise((resolve) => {
    let finished = false, ws;
    const agents = { ...job.agents };
    try {
      ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/ws/research/${job.job_id}`);
    } catch (e) { return resolve(null); }
    ws.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.type === "event") {
        if (d.node in agents) agents[d.node] = d.status;
        onUpdate({ ...job, agents: { ...agents } });
      } else if (d.type === "complete") { finished = true; resolve(d.job); }
    };
    ws.onclose = () => { if (!finished) resolve(null); };
    ws.onerror = () => { try { ws.close(); } catch (e) { /* already closed */ } };
  });
}

// ---- shared layout ------------------------------------------------------------------------------------------------
const Logo = () => html`<a class="logo" href="#/"><span class="mark">R</span>Research Desk</a>`;

function SiteNav({ user, onLogout }) {
  const jumpTo = (e) => { const a = e.target.closest("a[data-to]"); if (a) { e.preventDefault(); scrollTo(a.dataset.to); } };
  return html`<header class="site" onClick=${jumpTo}><div class="inner">
    <${Logo} />
    <nav>
      <a class="plainlink hide-sm" href="#/" data-to="how">How it works</a>
      <a class="plainlink hide-sm" href="#/" data-to="features">Features</a>
      ${user ? html`<a class="plainlink" href="#/dashboard">Dashboard</a><button type="button" class="btn ghost" onClick=${onLogout}>Log out</button>`
             : html`<a class="plainlink" href="#/login">Log in</a><a class="btn solid" href="#/signup">Sign up</a>`}
    </nav>
  </div></header>`;
}

function Footer() {
  return html`<footer class="site"><div class="inner cols">
    <div><${Logo} /><p class="small muted">Multi-agent investment research. For study and research only. Not financial advice.</p></div>
    <div><b>Product</b><a href="#/signup">Create account</a><a href="#/login">Log in</a><a href="#/dashboard">Dashboard</a></div>
    <div><b>Project</b><a href="https://github.com/AnaaOps/the-research-desk" target="_blank" rel="noreferrer">Source on GitHub</a>
      <span class="small muted">An ESE project by Anushka Rajput, Alok Kharwar, Arpit and Angelina, CSE (AI), KIET.</span></div>
  </div></footer>`;
}

function scrollTo(id) { const el = document.getElementById(id); if (el) el.scrollIntoView({ behavior: "smooth" }); }

// ---- home ---------------------------------------------------------------------------------------------------------
const FEATURES = [
  ["Four agents, one report", "Prices, news, the US economy and company fundamentals are collected at the same time, so a report takes seconds, not an afternoon."],
  ["Checked before you see it", "A fact checker compares every figure in the memo with the collected data and sends it back for a rewrite if something is off."],
  ["Honest about gaps", "If Yahoo Finance is slow or a field is missing, that part says so. Nothing is estimated or shown as zero."],
  ["An evidence score", "A 0 to 100 score rates how complete, fresh and well sourced the data is. It rates the evidence, never the stock."],
  ["Live watchlist", "Keep the tickers you follow in one place with current prices, and open a full report on any of them."],
  ["Every source listed", "Each report links the pages the data came from, with the time it was fetched, and the memo downloads as Markdown."],
];

function Home({ user, markets }) {
  const start = user ? "#/dashboard" : "#/signup";
  return html`<div class="home" onClick=${(e) => { const a = e.target.closest("a[data-to]"); if (a) { e.preventDefault(); scrollTo(a.dataset.to); } }}>
    <section class="hero">
      <h1>Research any stock<br />in seconds</h1>
      <p>Prices, news, the economy and company fundamentals in one place, with a written memo that is fact-checked
        against the data. US and Indian shares.</p>
      <p class="cta"><a class="btn solid big" href=${start}>${user ? "Open dashboard" : "Sign up for free"}</a>
        ${!user && html`<a class="btn ghost big" href="#/login">Log in</a>`}</p>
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
      <a class="btn solid big" href=${start}>${user ? "Open dashboard" : "Create your account"}</a>
    </section>
  </div>`;
}

// ---- sign up / log in -----------------------------------------------------------------------------------------------
function AuthPage({ mode, onDone }) {
  const signup = mode === "signup";
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (signup && !form.name.trim()) return setError("Please enter your name.");
    if (!form.email.trim()) return setError("Please enter your email.");
    if (signup && form.password.length < 8) return setError("Password must be at least 8 characters.");
    if (!form.password) return setError("Please enter your password.");
    setBusy(true);
    try {
      onDone(await post(signup ? "/api/auth/signup" : "/api/auth/login", signup ? form : { email: form.email, password: form.password }));
    } catch (err) {
      setError(err.message === "Failed to fetch" ? "Cannot reach the server. Is it running?" : err.message);
      setBusy(false);
    }
  }

  return html`<div class="authwrap">
    <aside class="brandpanel">
      <${Logo} />
      <h2>${signup ? "Research with evidence, not hunches." : "Good to see you again."}</h2>
      <ul>
        <li>Prices, news, economy and fundamentals in one report</li>
        <li>Every number checked against its source</li>
        <li>Your watchlist and past reports, saved</li>
      </ul>
    </aside>
    <div class="formside">
      <form onSubmit=${submit} noValidate>
        <h1>${signup ? "Create your account" : "Log in to your account"}</h1>
        <p class="muted">${signup ? "It takes less than a minute." : "Enter your email and password."}</p>
        ${signup && html`<label>Full name<input value=${form.name} onInput=${set("name")} autocomplete="name" maxlength="60" /></label>`}
        <label>Email address<input type="email" value=${form.email} onInput=${set("email")} autocomplete="email" maxlength="254" /></label>
        <label>Password<span class="pw">
          <input type=${show ? "text" : "password"} value=${form.password} onInput=${set("password")} maxlength="128"
                 autocomplete=${signup ? "new-password" : "current-password"} />
          <button type="button" class="text" onClick=${() => setShow(!show)}>${show ? "Hide" : "Show"}</button></span>
          ${signup && html`<small>At least 8 characters.</small>`}</label>
        ${error && html`<p class="alert" role="alert">${error}</p>`}
        <button class="btn solid wide" disabled=${busy}>${busy ? "Please wait…" : signup ? "Create account" : "Log in"}</button>
        <p class="switch">${signup ? html`Already have an account? <a href="#/login">Log in</a>`
                                    : html`New to Research Desk? <a href="#/signup">Sign up</a>`}</p>
        <p class="small muted">For study and research only. Not financial advice.</p>
      </form>
    </div>
  </div>`;
}

// ---- dashboard ----------------------------------------------------------------------------------------------------
const NAV = [["overview", "Overview", "◧"], ["watchlist", "Watchlist", "★"], ["history", "My reports", "☰"]];

function Dashboard({ user, health, markets, onLogout }) {
  const [view, setView] = useState("overview");
  const [ticker, setTicker] = useState("");
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState([]);
  const [watchItems, setWatchItems] = useState([]);
  const [watchLoading, setWatchLoading] = useState(true);
  const run = useRef(0);

  const loadHistory = () => api("/api/history").then(setHistory).catch(() => {});
  const loadWatch = () => api("/api/watchlist").then((w) => { setWatchItems(w); setWatchLoading(false); }).catch(() => setWatchLoading(false));
  const addWatch = async (t) => { await post("/api/watchlist", { ticker: t }); await loadWatch(); };
  const removeWatch = async (t) => { await api(`/api/watchlist/${encodeURIComponent(t)}`, { method: "DELETE" }); loadWatch(); };

  async function follow(start) {
    const mine = ++run.current;
    setBusy(true); setError(""); setJob(null);
    try {
      let current = await start();
      setJob(current);
      if (current.stage !== "memo_ready" && current.stage !== "failed") {
        const final = await watch(current, (j) => mine === run.current && setJob(j));
        if (final) current = final;
      }
      while (mine === run.current) {
        setJob(current);
        if (current.stage === "memo_ready" || current.stage === "failed") break;
        await new Promise((r) => setTimeout(r, 1000));
        current = await api(`/api/research/${current.job_id}`);
      }
    } catch (e) {
      if (mine === run.current) setError(e.message === "Failed to fetch" ? "Cannot reach the server. Is it running?" : e.message);
    }
    if (mine === run.current) { setBusy(false); loadHistory(); }
  }

  const reporting = busy || job || error;
  const research = (symbol) => {
    const value = symbol.trim().toUpperCase();
    if (!value) return setError("Type a ticker first, for example AAPL.");
    setTicker(value);
    follow(() => post("/api/research", { ticker: value }));
    window.scrollTo(0, 0);
  };
  const open = (h) => { setTicker(h.ticker); follow(() => api(`/api/research/${h.job_id}`)); window.scrollTo(0, 0); };
  const back = (v) => { run.current++; setJob(null); setError(""); setBusy(false); setView(v); };
  const watched = job && watchItems.some((w) => w.ticker === job.ticker);
  const toggleWatch = () => (watched ? removeWatch(job.ticker) : addWatch(job.ticker).catch((e) => setError(e.message)));

  useEffect(() => {
    loadHistory(); loadWatch();
    const q = new URLSearchParams(location.search);
    if (q.get("job")) follow(() => api(`/api/research/${encodeURIComponent(q.get("job"))}`));
    else if (q.get("ticker")) research(q.get("ticker"));
    const timer = setInterval(loadWatch, 60000);          // keep watchlist prices fresh
    return () => { run.current++; clearInterval(timer); };
  }, []);

  const first = user.name.split(" ")[0];
  const pane = reporting ? html`<div>
      <button type="button" class="text back" onClick=${() => back("overview")}>← Back to overview</button>
      ${error && html`<p class="alert" role="alert">${error}</p>`}
      ${job && busy && html`<${Progress} job=${job} />`}
      ${job && job.warnings && job.warnings.length > 0 && html`<div class="alert note" role="status"><b>Partial data</b>
        <ul>${job.warnings.map((x) => html`<li key=${x}>${x}</li>`)}</ul></div>`}
      ${job && job.errors.length > 0 && html`<div class="alert note"><b>Some data was missing</b>
        <ul>${job.errors.map((x) => html`<li key=${x}>${x}</li>`)}</ul></div>`}
      ${job && job.memo && html`<${Report} job=${job} retry=${() => research(job.ticker)} watched=${watched} toggleWatch=${toggleWatch} />`}
    </div>`
    : view === "watchlist" ? html`<div><h1 class="ptitle">Watchlist</h1>
        <${Watchlist} items=${watchItems} loading=${watchLoading} open=${research} remove=${removeWatch} add=${addWatch} /></div>`
    : view === "history" ? html`<div><h1 class="ptitle">My reports</h1><${History} items=${history} open=${open} /></div>`
    : html`<div>
        <h1 class="ptitle">Hello, ${first}</h1>
        <p class="muted">Search a ticker above to run a full report. Indian shares end in .NS.</p>
        <${Indices} items=${markets} />
        <p class="chips">Try ${EXAMPLES.map(([t, name]) => html`<button type="button" class="chip" key=${t} onClick=${() => research(t)}>${name}</button>`)}</p>
        ${health && !health.llm && html`<p class="muted small">No language model key is set on this server, so memos use a fixed template.</p>`}
        <div class="duo">
          <section class="panel"><h2>Watchlist</h2>
            <${Watchlist} items=${watchItems} loading=${watchLoading} open=${research} remove=${removeWatch} add=${addWatch} /></section>
          <section class="panel"><h2>Recent reports</h2><${History} items=${history.slice(0, 6)} open=${open} /></section>
        </div>
      </div>`;

  return html`<div class="dash">
    <header class="dtop">
      <${Logo} />
      <form onSubmit=${(e) => { e.preventDefault(); research(ticker); }}>
        <input id="ticker" aria-label="Stock ticker" value=${ticker} maxlength="20" autocomplete="off"
               placeholder="Search a ticker, e.g. AAPL or TCS.NS" onInput=${(e) => setTicker(e.target.value.toUpperCase())} />
        <button class="btn solid" disabled=${busy}>${busy ? "Working…" : "Research"}</button>
      </form>
      <div class="me"><span class="avatar" title=${user.email}>${user.name.trim()[0].toUpperCase()}</span>
        <span class="hide-sm">${user.name}</span><button type="button" class="text" onClick=${onLogout}>Log out</button></div>
    </header>
    <div class="dbody">
      <nav class="side">${NAV.map(([key, label, icon]) => html`<button type="button" key=${key}
        class=${!reporting && view === key ? "on" : ""} onClick=${() => back(key)}><span aria-hidden="true">${icon}</span>${label}</button>`)}</nav>
      <main class="dmain">${pane}</main>
    </div>
  </div>`;
}

function App() {
  const route = useRoute();
  const [user, setUser] = useState(undefined);
  const [health, setHealth] = useState(null);
  const [markets, setMarkets] = useState(null);

  useEffect(() => {
    api("/api/auth/me").then(setUser).catch(() => setUser(null));
    api("/api/health").then(setHealth).catch(() => {});
    const load = () => api("/api/market/overview").then(setMarkets).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, []);

  const logout = async () => { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); setUser(null); go("/"); };
  const signedIn = (u) => { setUser(u); go("/dashboard"); };

  useEffect(() => {
    if (user === undefined) return;
    if (!user && route === "/dashboard") go("/login");
    if (user && (route === "/login" || route === "/signup")) go("/dashboard");
  }, [user, route]);

  if (user === undefined) return html`<p class="boot">Loading…</p>`;
  if (route === "/dashboard") return user ? html`<${Dashboard} user=${user} health=${health} markets=${markets} onLogout=${logout} />` : null;
  if (route === "/login" || route === "/signup") return user ? null : html`<${AuthPage} key=${route} mode=${route.slice(1)} onDone=${signedIn} />`;
  return html`<div class="page"><${SiteNav} user=${user} onLogout=${logout} /><${Home} user=${user} markets=${markets} /><${Footer} /></div>`;
}

ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
