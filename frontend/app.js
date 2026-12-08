const { useState, useEffect, useRef } = React;
const html = htm.bind(React.createElement);

const AGENTS = [
  ["market", "Market agent", "Prices and trend"],
  ["news", "News agent", "Headlines and tone"],
  ["macro", "Macro agent", "Economic indicators"],
  ["synthesis", "Synthesis agent", "Writes the memo"],
];
const EXAMPLES = ["AAPL", "MSFT", "GOOGL", "TSLA", "RELIANCE.NS", "TCS.NS"];

async function api(path, options) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  return body;
}

const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
const day = (s) => (s && /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : "");
const compact = (n) => new Intl.NumberFormat("en", { notation: "compact" }).format(n);

function Link({ url, children }) {
  return safeUrl(url) ? html`<a href=${url} target="_blank" rel="noreferrer">${children}</a>` : html`<span>${children}</span>`;
}

function Pipeline({ job }) {
  return html`<ol class="pipeline" aria-label="Agent progress">
    ${AGENTS.map(([key, name, what]) => {
      const status = job.agents[key] || "pending";
      return html`<li key=${key} class=${"agent " + status}>
        <span class="dot" aria-hidden="true"></span>
        <div><strong>${name}</strong><small>${what}</small></div>
        <em>${status}</em>
      </li>`;
    })}
  </ol>`;
}

function PriceChart({ points, currency }) {
  const [hover, setHover] = useState(null);
  if (!points || points.length < 2) return null;
  const W = 760, H = 240, L = 56, R = 12, T = 12, B = 26;
  const values = points.map((p) => p.close);
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const x = (i) => L + (i / (points.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / span) * (H - T - B);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.close).toFixed(1)}`).join("");
  const onMove = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((px - L) / (W - L - R)) * (points.length - 1));
    setHover(Math.max(0, Math.min(points.length - 1, i)));
  };
  const shown = hover === null ? points.length - 1 : hover;
  return html`<figure class="chart">
    <figcaption><span>Closing price, last 6 months (${currency})</span>
      <b>${points[shown].date} · ${points[shown].close}</b></figcaption>
    <svg viewBox=${`0 0 ${W} ${H}`} role="img" aria-label="Closing price line chart"
         onMouseMove=${onMove} onMouseLeave=${() => setHover(null)}>
      ${[0, 0.5, 1].map((f) => html`<g key=${f}>
        <line class="grid" x1=${L} x2=${W - R} y1=${y(lo + f * span)} y2=${y(lo + f * span)} />
        <text x=${L - 8} y=${y(lo + f * span) + 4} text-anchor="end">${(lo + f * span).toFixed(0)}</text></g>`)}
      <text x=${L} y=${H - 6}>${points[0].date}</text>
      <text x=${W - R} y=${H - 6} text-anchor="end">${points[points.length - 1].date}</text>
      <path class="area" d=${`${line}L${x(points.length - 1)},${H - B}L${L},${H - B}Z`} />
      <path class="line" d=${line} />
      <circle cx=${x(shown)} cy=${y(points[shown].close)} r="4" />
    </svg>
  </figure>`;
}

function Reliability({ r }) {
  const level = r.score >= 75 ? "good" : r.score >= 50 ? "fair" : "poor";
  const parts = [["Completeness", r.completeness], ["Freshness", r.freshness],
                 ["Source quality", r.source_quality], ["Consistency", r.consistency]];
  return html`<section class="card reliability">
    <h2>Evidence reliability</h2>
    <div class=${"score " + level}><b>${r.score}</b><span>/ 100 · ${level}</span></div>
    ${parts.map(([label, v]) => html`<div class="bar" key=${label}>
      <span>${label}</span><div><i style=${{ width: v + "%" }}></i></div><b>${v}</b></div>`)}
    ${r.notes.length > 0 && html`<ul class="notes">${r.notes.map((n) => html`<li key=${n}>${n}</li>`)}</ul>`}
    <p class="hint">This scores the quality of the evidence. It does not predict the price.</p>
  </section>`;
}

function Report({ job }) {
  const { memo, data } = job;
  const m = data.market || {}, n = data.news || {}, e = data.macro || {};
  return html`<div class="report">
    <div class="report-head">
      <div><h2>${job.ticker}</h2>
        <small>Generated ${new Date(job.created_at).toLocaleString()} · memo written by ${memo.written_by}</small></div>
      <a class="button ghost" href=${`/api/research/${job.job_id}/memo.md`}>Download memo</a>
    </div>

    ${m.last_close !== undefined && html`<div class="stats">
      <div><span>Last close</span><b>${m.last_close} ${m.currency}</b></div>
      <div><span>6-month change</span><b class=${m.change_6m_pct < 0 ? "down" : "up"}>
        ${m.change_6m_pct > 0 ? "▲ +" : "▼ "}${m.change_6m_pct}%</b></div>
      <div><span>20 / 50-day average</span><b>${m.sma_20} / ${m.sma_50}</b></div>
      <div><span>Volatility (yearly)</span><b>${m.volatility_annual_pct}%</b></div>
      <div><span>Average volume</span><b>${compact(m.avg_volume)}</b></div>
    </div>`}

    <div class="columns">
      <div>
        <section class="card"><${PriceChart} points=${m.history} currency=${m.currency} />
          <h3>Market overview</h3><p>${memo.market_overview}</p>
          <h3>News summary</h3><p>${memo.news_summary}</p>
          <h3>Economic context</h3><p>${memo.economic_context}</p>
          <h3>Summary</h3><p>${memo.final_summary}</p>
        </section>
        ${n.headlines && html`<section class="card"><h2>Recent headlines</h2>
          <ul class="headlines">${n.headlines.map((h) => html`<li key=${h.title}>
            <span class=${"tag " + h.sentiment}>${h.sentiment}</span>
            <div><${Link} url=${h.url}>${h.title}<//><small>${day(h.published)}</small></div></li>`)}</ul>
        </section>`}
      </div>
      <aside>
        <${Reliability} r=${job.reliability} />
        <section class="card"><h2>Risks</h2><ul>${memo.risks.map((x) => html`<li key=${x}>${x}</li>`)}</ul>
          ${memo.disagreements.length > 0 && html`<h3>Disagreements</h3>
            <ul class="warn">${memo.disagreements.map((x) => html`<li key=${x}>${x}</li>`)}</ul>`}
        </section>
        ${Object.keys(e).length > 0 && html`<section class="card"><h2>US economy</h2>
          <dl>${Object.entries(e).map(([id, v]) => html`<div key=${id}>
            <dt>${id === "CPIAUCSL" ? "Inflation, year over year (%)" : v.label}</dt>
            <dd>${id === "CPIAUCSL" ? v.yoy_inflation_pct : v.latest}<small>${v.date.slice(0, 7)}</small></dd></div>`)}</dl>
        </section>`}
        <section class="card"><h2>Sources (${job.sources.length})</h2>
          <ul class="sources">${job.sources.map((s, i) => html`<li key=${i}>
            <${Link} url=${s.url}>${s.name}<//> <small>${day(s.data_as_of)}</small></li>`)}</ul>
        </section>
      </aside>
    </div>
    <p class="disclaimer">${memo.disclaimer}</p>
  </div>`;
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
    if (!value) return setError("Enter a stock ticker, for example AAPL.");
    setTicker(value);
    follow(() => api("/api/research", { method: "POST", headers: { "Content-Type": "application/json" },
                                        body: JSON.stringify({ ticker: value }) }));
  };

  useEffect(() => {
    loadHistory();
    api("/api/health").then(setHealth).catch(() => {});
    const q = new URLSearchParams(location.search);
    if (q.get("job")) follow(() => api(`/api/research/${encodeURIComponent(q.get("job"))}`));
    else if (q.get("ticker")) research(q.get("ticker"));
  }, []);

  return html`<main>
    <header>
      <h1>The Research Desk</h1>
      <p>Multi-agent investment research: three agents gather evidence in parallel, a fourth writes the memo.</p>
    </header>

    <form class="card search" onSubmit=${(e) => { e.preventDefault(); research(ticker); }}>
      <label for="ticker">Stock ticker</label>
      <div class="row">
        <input id="ticker" value=${ticker} maxlength="20" placeholder="e.g. AAPL or TCS.NS" autocomplete="off"
               onInput=${(e) => setTicker(e.target.value.toUpperCase())} />
        <button class="button" disabled=${busy}>${busy ? "Researching…" : "Research"}</button>
      </div>
      <div class="chips">${EXAMPLES.map((t) => html`<button type="button" key=${t} onClick=${() => research(t)}>${t}</button>`)}</div>
      ${health && !health.llm && html`<p class="hint">No LLM key set: memos use a fixed template. Add GROQ_API_KEY to backend/.env.</p>`}
    </form>

    ${error && html`<div class="alert" role="alert">${error}</div>`}
    ${job && html`<${Pipeline} job=${job} />`}
    ${job && job.errors.length > 0 && html`<div class="alert soft"><strong>Data notes</strong>
      <ul>${job.errors.map((x) => html`<li key=${x}>${x}</li>`)}</ul></div>`}
    ${job && job.memo && html`<${Report} job=${job} />`}

    ${history.length > 0 && html`<section class="card history"><h2>Recent reports</h2>
      <table><thead><tr><th>Ticker</th><th>Date</th><th>Reliability</th><th></th></tr></thead>
        <tbody>${history.map((h) => html`<tr key=${h.job_id}>
          <td><b>${h.ticker}</b></td><td>${new Date(h.created_at).toLocaleString()}</td><td>${h.score}</td>
          <td><button type="button" onClick=${() => { setTicker(h.ticker); follow(() => api(`/api/research/${h.job_id}`)); window.scrollTo(0, 0); }}>Open</button></td>
        </tr>`)}</tbody></table>
    </section>`}
    <footer>For research purposes only. Not financial advice.</footer>
  </main>`;
}

ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
