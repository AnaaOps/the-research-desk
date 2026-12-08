const { useState, useEffect, useRef } = React;
const html = htm.bind(React.createElement);

const STEPS = [["market", "Prices"], ["news", "News"], ["macro", "Economy"], ["synthesis", "Memo"], ["verify", "Fact check"]];
const STEP_TEXT = { pending: "waiting", running: "working", done: "done", failed: "failed" };
const EXAMPLES = [["AAPL", "Apple"], ["MSFT", "Microsoft"], ["GOOGL", "Alphabet"], ["TSLA", "Tesla"],
                  ["RELIANCE.NS", "Reliance"], ["TCS.NS", "TCS"]];
const RANGES = [["1M", 22], ["3M", 66], ["6M", Infinity]];

async function api(path, options) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  return body;
}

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

function Report({ job }) {
  const { memo, data } = job;
  const m = data.market || {}, n = data.news || {}, e = data.macro || {};
  const priced = m.last_close !== undefined;
  return html`<article class="report">
    <div class="title">
      <div>
        <h1>${m.name && m.name !== job.ticker ? `${m.name} (${job.ticker})` : job.ticker}</h1>
        <p class="muted">${[m.exchange, m.currency].filter(Boolean).join(" · ")}</p>
      </div>
      <a class="button plain" href=${`/api/research/${job.job_id}/memo.md`}>Download memo</a>
    </div>

    ${priced && html`<div class="quote">
      <strong>${money(m.last_close)}</strong>
      ${m.change_1d !== undefined && html`<span class=${m.change_1d < 0 ? "down" : "up"}>
        ${signed(m.change_1d)} (${signed(m.change_1d_pct)}%)</span>`}
      <small>${m.as_of ? `At close, ${date(m.as_of)}` : ""}</small>
    </div>`}

    <nav class="tabs">${priced && html`<a href="#overview">Overview</a>`}<a href="#memo">Memo</a>
      ${n.headlines && html`<a href="#news">News</a>`}<a href="#evidence">Reliability</a></nav>

    <section id="overview" class=${priced ? "overview" : ""}>
      ${priced && html`<${Rows} rows=${[
        ["6-month change", html`<span class=${m.change_6m_pct < 0 ? "down" : "up"}>${signed(m.change_6m_pct)}%</span>`],
        ["6-month high", money(m.high_6m)], ["6-month low", money(m.low_6m)],
        ["20-day average", money(m.sma_20)], ["50-day average", money(m.sma_50)],
        ["Volatility (yearly)", m.volatility_annual_pct + "%"],
        ["Volume", compact(m.last_volume)], ["Average volume", compact(m.avg_volume)]]} />`}
      ${priced && html`<${PriceChart} points=${m.history} />`}
    </section>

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
    <p class="muted small">${memo.disclaimer}</p>
  </article>`;
}

function History({ items, open }) {
  return html`<section class="history">
    <h2>Recently researched</h2>
    <table class="list"><thead><tr><th>Ticker</th><th>When</th><th class="num">Evidence score</th></tr></thead>
      <tbody>${items.map((h) => html`<tr key=${h.job_id}>
        <td><button type="button" class="text" onClick=${() => open(h)}>${h.ticker}</button></td>
        <td>${new Date(h.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
        <td class="num">${h.score}</td>
      </tr>`)}</tbody></table>
  </section>`;
}

function App() {
  const [ticker, setTicker] = useState("");
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState([]);
  const [health, setHealth] = useState(null);
  const run = useRef(0);   // a newer request makes older polling loops stop

  const loadHistory = () => api("/api/history").then(setHistory).catch(() => {});

  async function follow(start) {
    const mine = ++run.current;
    setBusy(true); setError(""); setJob(null);
    try {
      let current = await start();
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

  const research = (symbol) => {
    const value = symbol.trim().toUpperCase();
    if (!value) return setError("Type a ticker first, for example AAPL.");
    setTicker(value);
    follow(() => api("/api/research", { method: "POST", headers: { "Content-Type": "application/json" },
                                        body: JSON.stringify({ ticker: value }) }));
  };

  const open = (h) => { setTicker(h.ticker); follow(() => api(`/api/research/${h.job_id}`)); window.scrollTo(0, 0); };
  const home = (e) => { e.preventDefault(); run.current++; setJob(null); setError(""); setBusy(false); setTicker(""); };

  useEffect(() => {
    loadHistory();
    api("/api/health").then(setHealth).catch(() => {});
    const q = new URLSearchParams(location.search);
    if (q.get("job")) follow(() => api(`/api/research/${encodeURIComponent(q.get("job"))}`));
    else if (q.get("ticker")) research(q.get("ticker"));
  }, []);

  return html`<div>
    <header class="top"><div class="wrap">
      <a class="brand" href="/" onClick=${home}>The Research Desk</a>
      <form onSubmit=${(e) => { e.preventDefault(); research(ticker); }}>
        <input id="ticker" aria-label="Stock ticker" value=${ticker} maxlength="20" autocomplete="off"
               placeholder="Ticker, e.g. AAPL or TCS.NS" onInput=${(e) => setTicker(e.target.value.toUpperCase())} />
        <button class="button" disabled=${busy}>${busy ? "Working…" : "Search"}</button>
      </form>
    </div></header>

    <main class="wrap">
      ${!job && !busy && html`<section class="intro">
        <h1>Look up a company before you form an opinion</h1>
        <p>Type a ticker above. You get six months of prices, recent headlines, the US economic picture and a short
          written memo, with every source listed. Indian shares end in .NS.</p>
        <p>Try ${EXAMPLES.map(([t, name], i) => html`<span key=${t}>${i ? ", " : ""}
          <button type="button" class="text" onClick=${() => research(t)}>${name}</button></span>`)}.</p>
        ${health && !health.llm && html`<p class="muted small">No language model key is set, so memos use a fixed template.</p>`}
      </section>`}

      ${error && html`<p class="alert" role="alert">${error}</p>`}
      ${job && busy && html`<${Progress} job=${job} />`}
      ${job && job.errors.length > 0 && html`<div class="alert note"><b>Some data was missing</b>
        <ul>${job.errors.map((x) => html`<li key=${x}>${x}</li>`)}</ul></div>`}
      ${job && job.memo && html`<${Report} job=${job} />`}
      ${history.length > 0 && html`<${History} items=${history} open=${open} />`}
    </main>

    <footer><div class="wrap">
      <p>A CA-2 project by Anushka Rajput, Alok Kharwar, Arpit and Angelina · CSE (Artificial Intelligence), KIET.</p>
      <p>For study and research only. Not financial advice.</p>
    </div></footer>
  </div>`;
}

ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
