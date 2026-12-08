"""Builds docs/The_Research_Desk_Project_Report.docx.

Run docs/capture.py first (screenshots), then this file. Code listings are read from the real source.
Screenshots you take yourself (API key pages, ngrok) go in docs/manual_screenshots/ and are picked up.
"""
import ast
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "backend" / "app"
SHOTS = ROOT / "docs" / "screenshots"
MANUAL = ROOT / "docs" / "manual_screenshots"
OUT = ROOT / "docs" / "The_Research_Desk_Project_Report.docx"
INFO = json.loads((SHOTS / "info.json").read_text())

NAVY = RGBColor(0x14, 0x21, 0x3D)
doc = Document()


def setup():
    s = doc.sections[0]
    s.page_width, s.page_height = Inches(8.5), Inches(11)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(1)
    for name, size in (("Normal", 11), ("Title", 22), ("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12),
                       ("List Bullet", 11)):
        style = doc.styles[name]
        style.font.name, style.font.size = "Cambria", Pt(size)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            fonts.attrib.pop(qn(attr), None)
        if name != "Normal":
            style.font.color.rgb = NAVY if name != "List Bullet" else RGBColor(0, 0, 0)
    head = s.header.paragraphs[0]
    head.text = "The Research Desk  |  CA-2 Project  |  CSE (Artificial Intelligence), KIET Group of Institutions"
    head.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    head.runs[0].font.size = Pt(8.5)


h1 = lambda t: doc.add_heading(t, 1)
h2 = lambda t: doc.add_heading(t, 2)
h3 = lambda t: doc.add_heading(t, 3)


def para(text, bold_lead=None, italic=False):
    p = doc.add_paragraph()
    if bold_lead:
        p.add_run(bold_lead + " ").bold = True
    p.add_run(text).italic = italic
    return p


def bullets(items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        if isinstance(item, tuple):
            p.add_run(item[0] + ": ").bold = True
            item = item[1]
        p.add_run(item)


def code(text):
    p = doc.add_paragraph()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:fill"), "0D1117")
    p._p.get_or_add_pPr().append(shade)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text.rstrip())
    run.font.name, run.font.size = "Courier New", Pt(7.5)
    run.font.color.rgb = RGBColor(0xC9, 0xD1, 0xD9)


def source(path, name):
    """The exact code of one function or constant from a source file."""
    text = path.read_text()
    for node in ast.parse(text).body:
        names = [getattr(node, "name", None)] + [getattr(t, "id", None) for t in getattr(node, "targets", [])]
        if name in names:
            first = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
            return "\n".join(text.splitlines()[first - 1:node.end_lineno])
    raise KeyError(f"{name} not found in {path}")


def image(path, width=6.3, caption=None, max_height=7.6):
    from PIL import Image
    w, h = Image.open(path).size
    width = min(width, max_height * w / h)
    doc.add_picture(str(path), width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if caption:
        para(caption, italic=True).alignment = WD_ALIGN_PARAGRAPH.CENTER


def shot(name, caption, width=6.3):
    if (SHOTS / f"{name}.png").exists():
        image(SHOTS / f"{name}.png", width, caption)


def manual(name, what):
    path = MANUAL / f"{name}.png"
    if path.exists():
        image(path, caption=what)
    else:
        p = para(f"[ Add screenshot: {what}. Save it as docs/manual_screenshots/{name}.png and rebuild. ]",
                 italic=True)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.runs[0].font.color.rgb = RGBColor(0xB4, 0x23, 0x18)


def table(rows, widths):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style, t.alignment = "Light Grid Accent 1", WD_TABLE_ALIGNMENT.CENTER
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = t.cell(r, c)
            cell.text, cell.width = str(value), Inches(widths[c])
            cell.paragraphs[0].runs[0].font.size = Pt(9.5)
    doc.add_paragraph()


def front():
    doc.add_heading("The Research Desk: Multi-Agent Investment Research Assistant", 0)
    para("Anushka Rajput, Alok Kharwar, Arpit, Angelina", "Team:")
    para("https://github.com/AnaaOps/the-research-desk", "Repository:")

    h1("Project Description")
    para("The Research Desk is an agentic AI application that gathers and organises evidence about a listed "
         "company. A user enters a stock ticker. Three specialised agents then work in parallel: a Market agent "
         "studies six months of prices, a News agent collects recent headlines and uses a language model to judge their tone and "
         "relevance, and a Macro agent reads economic indicators. A Synthesis agent combines their findings into a "
         "short research memo, and a Fact-check agent tests that memo against the evidence and sends it back for a "
         "rewrite if it finds a problem. A Reliability module scores from 0 to 100 how good the evidence is.")
    para("The agents are orchestrated with LangGraph, the backend is built with FastAPI, and the interface is a "
         "React single-page application served by the same server. The memo is written by the openai/gpt-oss-120b "
         "model through Groq's API (the smaller openai/gpt-oss-20b labels headlines), with a rule-based template as a fallback so the application still works when no "
         "language model is available. Finished reports are stored in SQLite.")
    para("The application is a research aid. It does not predict prices and does not give buy or sell advice.")

    h1("Scenarios")
    para("A student researching Apple enters AAPL. The three agents run at the same time, and within seconds the "
         "page shows the last close, the six-month trend, a price chart, recent headlines labelled positive, neutral "
         "or negative, US economic indicators, a written memo, its risks and a reliability score with sources.",
         "Scenario 1:")
    para("An analyst checks an Indian company by entering TCS.NS. Prices are reported in INR. News coverage for "
         "non-US companies is thinner, and the economic indicators are American, so the report shows what was found "
         "and lowers its reliability score when an agent returns nothing.", "Scenario 2:")
    para("A user mistypes a ticker or a data source is down. Invalid input is rejected with a clear message. If an "
         "agent fails, the job still finishes: the failure is listed under Data notes, the memo says the section is "
         "unavailable, and the score is capped so that an incomplete report cannot look highly reliable.",
         "Scenario 3:")

    h1("Technical Architecture")
    image(SHOTS / "architecture.png", caption="Figure 1: System architecture")
    para("The application has three layers. The React interface sends a ticker to the FastAPI server and polls the "
         "job once a second to show each agent's status. The server validates the input, applies a rate limit and a "
         "five-minute cache, and runs the LangGraph workflow in the background. The agents read public data sources, "
         "the Synthesis and Fact-check agents call the language model, and the finished report is saved in SQLite.", "Description:")

    h2("ER Diagram")
    image(SHOTS / "er.png", 5.8, "Figure 2: Entity relationship diagram of the SQLite database")
    para("Each research run is one row in reports. It has many rows in agent_results (one per agent, with its status "
         "and structured findings) and many rows in sources (every data source used, with the time it was fetched and "
         "the date of the data). Both child tables reference reports.job_id and are deleted with their report. The "
         "payload column keeps the complete report as JSON so a past report can be reopened exactly.", "Description:")

    h1("Pre-requisites")
    bullets([("Python 3.9 or newer", "https://docs.python.org/3/"),
             ("FastAPI", "https://fastapi.tiangolo.com/"),
             ("LangGraph", "https://langchain-ai.github.io/langgraph/"),
             ("Groq API", "https://console.groq.com/docs"),
             ("Finnhub API", "https://finnhub.io/docs/api"),
             ("FRED API", "https://fred.stlouisfed.org/docs/api/fred/"),
             ("HTML, CSS, JavaScript and React", "https://react.dev/learn"),
             ("Git", "https://git-scm.com/doc"),
             ("Ngrok (public deployment)", "https://ngrok.com/docs")])

    h1("Project Workflow")
    for title, items in (
            ("Milestone 1: Model Selection and Architecture",
             ["1.1 Create API keys and store them securely", "1.2 Select the language model",
              "1.3 Define the architecture", "1.4 Set up the development environment"]),
            ("Milestone 2: Core Functionalities Development",
             ["2.1 Build the research agents", "2.2 Build the fact-check agent", "2.3 Build the reliability module"]),
            ("Milestone 3: Application Development",
             ["3.1 Orchestrate the agents", "3.2 Write the API", "3.3 Integrate the language model"]),
            ("Milestone 4: Frontend Development", ["4.1 Design the interface", "4.2 Render results dynamically"]),
            ("Milestone 5: Testing and Deployment",
             ["5.1 Run locally", "5.2 Test the application", "5.3 Deploy publicly with Ngrok"]),
            ("Milestone 6: Conclusion", [])):
        para("", title)
        bullets(items)


def milestone1():
    h1("Milestone 1: Model Selection and Architecture")
    para("This milestone chooses the language model, obtains the data and model keys, and fixes the design before "
         "any feature is written.")
    h2("Activity 1.1: Create API Keys")
    para("All keys have free tiers. The application runs without them: without a Groq key the memo comes from a "
         "template, without a FRED key the public CSV download is used, and without a Finnhub key news comes from "
         "Yahoo Finance.")
    table([["Key", "Used for", "Where to get it"],
           ["GROQ_API_KEY", "LLM-written memo", "console.groq.com/keys"],
           ["FINNHUB_API_KEY", "Company news", "finnhub.io"],
           ["FRED_API_KEY", "Economic indicators", "fred.stlouisfed.org"]], [1.9, 1.8, 2.6])
    bullets([("Step 1", "Sign up at https://console.groq.com with a Google account or email address.")])
    manual("groq_signup", "Groq console after signing in")
    bullets([("Step 2", "Open API Keys, choose Create API Key, name it (for example research-desk) and copy it. "
                        "It is shown only once.")])
    manual("groq_key", "Groq Create API Key dialog, with the key value hidden")
    bullets([("Step 3", "Register at finnhub.io and fred.stlouisfed.org and copy those keys.")])
    manual("finnhub_key", "Finnhub dashboard, with the key value hidden")
    bullets([("Step 4", "Copy backend/.env.example to backend/.env and paste each key after its name.")])
    code((ROOT / "backend" / ".env.example").read_text())
    para(".env is listed in .gitignore, so keys are never pushed to GitHub.", "Important:")

    h2("Activity 1.2: Select the Language Model")
    bullets([("Requirement", "turn structured evidence into a short, factual memo and return valid JSON."),
             ("Model chosen", "openai/gpt-oss-120b on Groq, listed by Groq as a production model."),
             ("Why not LLaMA 3.3-70B", "Groq's deprecation page gives 16 August 2026 as the shutdown date of "
                                       "llama-3.3-70b-versatile for free and developer accounts."),
             ("Second model", "openai/gpt-oss-20b labels headline tone, a simpler task."),
             ("Settings", "low reasoning effort, temperature 0.2 to keep the memo factual, JSON response format, up to 4000 tokens."),
             ("Alternative", "Anthropic Claude is used if only ANTHROPIC_API_KEY is set.")])

    h2("Activity 1.3: Define the Architecture")
    image(SHOTS / "workflow.png", 5.6, "Figure 3: Agent workflow")
    table([["Agent", "Input", "Output"],
           ["Market", "Yahoo Finance prices", "Last close, 6-month change, averages, volatility, volume"],
           ["News", "Finnhub, or Yahoo Finance", "Relevant headlines with an AI tone label"],
           ["Macro", "FRED series", "Federal funds rate, inflation, unemployment"],
           ["Synthesis", "The three results", "Memo, risks and disagreements"],
           ["Fact check", "Memo and evidence", "Passed, rewritten or flagged"]], [1.1, 1.8, 3.4])

    h2("Activity 1.4: Set Up the Development Environment")
    code("git clone https://github.com/AnaaOps/the-research-desk\ncd the-research-desk/backend\n"
         "python3 -m venv .venv\nsource .venv/bin/activate        # Windows: .venv\\Scripts\\activate\n"
         "pip install -r requirements.txt\ncp .env.example .env             # then add your keys")
    code("the-research-desk/\n├── backend/\n│   ├── app/\n│   │   ├── agents/      market.py, news.py, macro.py, "
         "synthesis.py, verifier.py\n│   │   ├── main.py      API and web server\n│   │   ├── graph.py     LangGraph workflow\n"
         "│   │   ├── llm.py       Groq / Anthropic calls\n│   │   ├── reliability.py, database.py, jobs.py\n"
         "│   │   └── schemas.py, validation.py, config.py, export.py, finnhub_client.py\n"
         "│   ├── tests/\n│   ├── requirements.txt\n│   └── run_public.py\n"
         "├── frontend/            index.html, app.js, styles.css\n└── docs/                this report")


def milestone2():
    h1("Milestone 2: Core Functionalities Development")
    h2("Activity 2.1: Build the Research Agents")
    para("Every agent returns the same structure (success flag, findings, sources, errors). A failure inside an "
         "agent is reported in that structure and never crashes the job.")
    h3("Market agent")
    code(source(APP / "agents" / "market.py", "run_market"))
    h3("News agent")
    para("Finnhub is the primary source. If it has no key or fails, Yahoo Finance is searched and only recent "
         "articles tagged with the ticker are kept. A language model then removes headlines about other "
         "organisations and labels the tone of the rest; if the model is unavailable, keywords are counted.")
    code(source(APP / "agents" / "news.py", "SENTIMENT_SYSTEM"))
    code(source(APP / "agents" / "news.py", "ai_label"))
    code(source(APP / "agents" / "news.py", "run_news"))
    h3("Macro agent")
    code(source(APP / "agents" / "macro.py", "run_macro"))

    h2("Activity 2.2: Build the Fact-check Agent")
    para("The memo is checked twice. Plain code confirms that every figure in it appears in the evidence, and a "
         "second model call looks for wrong claims, such as a wrong direction, an event that is not in the data, or "
         "advice. Problems are sent back to the Synthesis agent for one rewrite. Anything still wrong is shown to the "
         "reader as flagged.")
    code(source(APP / "agents" / "verifier.py", "unsupported_numbers"))
    code(source(APP / "agents" / "verifier.py", "check_memo"))

    h2("Activity 2.3: Build the Reliability Module")
    para("The score describes the quality of the evidence. It says nothing about whether a price will rise.")
    table([["Part", "Weight", "How it is measured"],
           ["Completeness", "30%", "Share of the three agents that returned data"],
           ["Freshness", "30%", "100 for new data, falling to 0 at 7 days (market, news) or 120 days (macro)"],
           ["Source quality", "20%", "Share of sources from trusted publishers, minus 10 for each fallback used"],
           ["Consistency", "20%", "100, minus 30 when news tone and price trend disagree"]], [1.4, 0.7, 4.2])
    para("With missing agents the score is capped at 20 + 0.8 x completeness: 74 with one agent missing and 46 "
         "with two missing.")
    code(source(APP / "reliability.py", "score"))


def milestone3():
    h1("Milestone 3: Application Development")
    h2("Activity 3.1: Orchestrate the Agents with LangGraph")
    para("The graph starts the three research agents together (fan-out) and runs synthesis only after all three "
         "have finished (fan-in). The fact check then either ends the run or loops back to synthesis.")
    code(source(APP / "graph.py", "verify_node"))
    code(source(APP / "graph.py", "build_graph"))
    h2("Activity 3.2: Write the API")
    table([["Endpoint", "Purpose"],
           ["GET /api/health", "Server status and which keys are set"],
           ["POST /api/research", "Start a job for a ticker; returns a job id"],
           ["GET /api/research/{job_id}", "Progress, memo, score, data and sources"],
           ["GET /api/research/{job_id}/memo.md", "Download the memo"],
           ["GET /api/history", "Recently saved reports"],
           ["GET /", "The web interface"]], [2.8, 3.5])
    code(source(APP / "main.py", "start_research"))
    code(source(APP / "main.py", "_run"))
    code(source(APP / "validation.py", "clean_ticker"))
    shot("apidocs", "Figure 4: Interactive API documentation at /docs", 5.6)
    h2("Activity 3.3: Integrate the Language Model")
    para("The system prompt limits the model to the supplied evidence, forbids advice and predictions, and tells it "
         "to treat headlines as data, which reduces the risk of prompt injection from news text.")
    code(source(APP / "agents" / "synthesis.py", "SYSTEM"))
    code(source(APP / "llm.py", "_groq"))
    code(source(APP / "llm.py", "complete"))
    para("The reply is parsed even if it is wrapped in markdown, checked against the Memo schema, and replaced by "
         "the template memo if anything fails. The disclaimer is always set by the application, not the model.")
    code(source(APP / "llm.py", "extract_json"))
    code(source(APP / "agents" / "synthesis.py", "run_synthesis"))


def milestone4():
    h1("Milestone 4: Frontend Development")
    h2("Activity 4.1: Design the Interface")
    para("The interface is one page written with React 18 and the htm library, so it needs no Node.js build step. "
         "Its layout follows the habits of stock research sites: search in the top bar, a quote heading, section "
         "tabs, compact tables beside the chart, and the memo set out as an article. It folds to one column on a phone.")
    bullets([("Top bar", "site name and ticker search"),
             ("Progress line", "each agent shown as waiting, working, done or failed"),
             ("Report", "price and day change, key figures, chart with 1, 3 and 6 month ranges, fact-check result, memo, risks, "
                        "economy, news, reliability and sources"),
             ("History", "earlier reports that can be reopened, plus memo download")])
    h2("Activity 4.2: Render Results Dynamically")
    para("The page starts a job, then polls it every second until the memo is ready. React redraws the progress "
         "line and the report as the data changes, and escapes all text from outside sources.")
    js = (ROOT / "frontend" / "app.js").read_text()
    code(js[js.index("  async function follow"):js.index("  useEffect(() => {")])


def milestone5():
    h1("Milestone 5: Testing and Deployment")
    h2("Activity 5.1: Run Locally")
    code("cd backend\nsource .venv/bin/activate\nuvicorn app.main:app --port 8000")
    para("Then open http://localhost:8000.")
    h2("Activity 5.2: Test the Application")
    para("Automated tests replace the data sources and the language model with fakes, so they run offline. They "
         "cover input validation, the full job flow, agent failure, scoring, caching, rate limiting, storage, AI "
         "sentiment, the fact-check rewrite loop and language model fallback.")
    code("$ python -m pytest -q\n" + "\n".join(INFO["tests"]))
    para("Live runs made while generating this report:")
    rows = [["Ticker", "Market", "News", "Macro", "Fact check", "Reliability", "Memo written by"]]
    for ticker, r in INFO["runs"].items():
        a = r["agents"]
        rows.append([ticker, a["market"], a["news"], a["macro"], r["fact_check"], r["score"], r["written_by"]])
    table(rows, [0.8, 0.6, 0.6, 0.6, 0.8, 0.8, 2.0])
    para("ZZZY is not a real company; it is included to show how failures are handled.", italic=True)
    h2("Activity 5.3: Deploy Publicly with Ngrok")
    code("pip install pyngrok\n# add NGROK_AUTHTOKEN to backend/.env\npython run_public.py")
    para("The script prints a public address that forwards to the local server. The address changes at every start "
         "on the free plan, and anyone who has it can use the application and its API quota.")
    manual("ngrok", "Terminal showing the public Ngrok URL")


def pages():
    h1("Exploring the Application's Web Pages")
    if not INFO["llm"]:
        para("These screenshots were captured without a language model key, so the memo shown is the template memo.",
             italic=True)
    for title, name, text, width in (
            ("Home Page", "home", "The landing view: a short introduction, example companies and recent research.", 6.3),
            ("Input Validation", "invalid", "A badly formed ticker is rejected before any agent runs.", 6.3),
            ("Agent Progress", "progress", "Each agent reports its own status while it works.", 6.3),
            ("Research Report", "report_top", "The quote heading, section tabs, key figures and price chart.", 6.3),
            ("Research Memo", "memo", "The fact-check result above the memo, with risks and the economy.", 6.3),
            ("Reliability and Sources", "reliability", "The score breakdown and every source used.", 6.3),
            ("Recent Headlines", "headlines", "Headlines with publisher, date and tone.", 6.3),
            ("Failure Handling", "failure", "Missing data is stated openly and the score is capped.", 6.3),
            ("History", "history", "Reports saved in SQLite can be opened again.", 6.3),
            ("Mobile View", "mobile", "The same page on a narrow screen.", 2.6)):
        if (SHOTS / f"{name}.png").exists():
            h2(title)
            para(text, "Description:")
            shot(name, None, width)


def conclusion():
    h1("Milestone 6: Conclusion")
    para("The Research Desk shows how a task can be split between cooperating agents: three collect evidence in "
         "parallel, one writes it up, one checks the writing and can send it back, and a rule-based module judges how "
         "far the evidence can be trusted. Failures are "
         "visible rather than hidden, and the application keeps working when a key or a data source is missing.")
    h2("Limitations")
    bullets(["Yahoo Finance is reached through an unofficial library and can change without notice.",
             "Headline tone and relevance are model judgements made from titles only, not full articles.",
             "The fact check can miss an error or question a correct statement; matching a number does not prove it "
             "is used correctly.",
             "News for non-US companies is sparse, and Yahoo sometimes tags an unrelated company.",
             "Economic indicators cover only the United States.",
             "There are no user accounts; the history is shared by everyone using one server.",
             "The language model can still make mistakes, so figures should be checked against the sources."])
    h2("Future Scope")
    bullets(["A fundamentals agent for earnings and balance sheet data.", "Indian economic indicators for .NS tickers.",
             "Reading full articles instead of titles only.", "User accounts and watchlists.",
             "Side-by-side comparison of two companies."])


if __name__ == "__main__":
    setup()
    for part in (front, milestone1, milestone2, milestone3, milestone4, milestone5, pages, conclusion):
        part()
    doc.save(OUT)
    print("Wrote", OUT)
