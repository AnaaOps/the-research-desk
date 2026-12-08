"""Builds docs/The_Research_Desk_Project_Report.docx on the SB project template.

Run docs/capture.py first (screenshots and measurements), then this file. Code snippets are read from the
real source files. The template's word and line limits are checked while building.
"""
import copy
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SHOTS, TEMPLATE = DOCS / "screenshots", DOCS / "template"
OUT = DOCS / "The_Research_Desk_Project_Report.docx"
INFO = json.loads((SHOTS / "info.json").read_text())
TITLE = "The Research Desk"

doc = Document(str(TEMPLATE / "project_template_sb.docx"))
RULE = None   # the template's horizontal divider


def clear_body():
    global RULE
    body = doc.element.body
    RULE = copy.deepcopy(doc.paragraphs[3]._p)
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def logos():
    header = doc.sections[0].header
    p = header.paragraphs[0]
    for run in list(p.runs):
        run._r.getparent().remove(run._r)
    p.paragraph_format.tab_stops.clear_all()
    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.5), WD_TAB_ALIGNMENT.RIGHT)
    p.add_run().add_picture(str(TEMPLATE / "logo_smartbridge.png"), height=Inches(0.55))
    p.add_run("\t")
    p.add_run().add_picture(str(TEMPLATE / "logo_skillwallet.png"), height=Inches(0.38))


# ---------------------------------------------------------------- building blocks
def heading(text, level):
    h = doc.add_paragraph(text, style=f"Heading {level}")
    h.paragraph_format.keep_with_next = True
    return h


def para(text="", bold=None, italic=False, center=False, keep=False):
    p = doc.add_paragraph()
    if bold:
        p.add_run(bold + " ").bold = True
    p.add_run(text).italic = italic
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = keep
    return p


def make_list(fmt):
    """A new bullet or numbered list definition; returns its id."""
    numbering = doc.part.numbering_part.element
    ids = [int(x.get(qn("w:abstractNumId"))) for x in numbering.findall(qn("w:abstractNum"))]
    abstract_id = max(ids) + 1
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    for level in range(2):
        lvl = OxmlElement("w:lvl")
        lvl.set(qn("w:ilvl"), str(level))
        text = ("•" if level == 0 else "◦") if fmt == "bullet" else f"%{level + 1}."
        for tag, val in (("start", "1"), ("numFmt", fmt if level == 0 or fmt == "bullet" else "lowerLetter"),
                         ("lvlText", text)):
            e = OxmlElement(f"w:{tag}")
            e.set(qn("w:val"), val)
            lvl.append(e)
        ppr, ind = OxmlElement("w:pPr"), OxmlElement("w:ind")
        ind.set(qn("w:left"), str(720 * (level + 1)))
        ind.set(qn("w:hanging"), "360")
        ppr.append(ind)
        lvl.append(ppr)
        abstract.append(lvl)
    numbering.find(qn("w:abstractNum")).addprevious(abstract)
    return numbering.add_num(abstract_id).numId


def item(num, text, bold=None, level=0):
    p = doc.add_paragraph()
    pr = p._p.get_or_add_pPr().get_or_add_numPr()
    pr.get_or_add_ilvl().val = level
    pr.get_or_add_numId().val = num
    p.paragraph_format.space_after = Pt(3)
    if bold:
        p.add_run(bold + ": ").bold = True
    p.add_run(text)


def bullets(items, fmt="bullet"):
    num = make_list(fmt)
    for x in items:
        if isinstance(x, tuple):
            item(num, x[1], x[0])
        else:
            item(num, x)


def shade(element, fill):
    s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear")
    s.set(qn("w:fill"), fill)
    element.append(s)


def code(text, caption):
    lines = text.rstrip().splitlines()
    assert len(lines) < 25, f"snippet too long ({len(lines)} lines): {caption}"
    p = doc.add_paragraph()
    shade(p._p.get_or_add_pPr(), "F4F4F4")
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.keep_together = True
    run = p.add_run("\n".join(lines))
    run.font.name, run.font.size = "Courier New", Pt(8)
    caption_line(caption)


def caption_line(text):
    p = para(text, italic=True, center=True)
    p.runs[-1].font.size = Pt(9.5)
    p.runs[-1].font.color.rgb = RGBColor(0x40, 0x40, 0x40)


def snippet(path, start, end):
    """Lines of a source file from the one containing `start` to the next one containing `end`."""
    lines = (ROOT / path).read_text().splitlines()
    a = next(i for i, line in enumerate(lines) if start in line)
    b = next(i for i in range(a, len(lines)) if end in lines[i])
    block = lines[a:b + 1]
    pad = min(len(x) - len(x.lstrip()) for x in block if x.strip())
    return "\n".join(x[pad:] for x in block)


def picture(name, caption, width=6.3, max_height=7.2):
    path = SHOTS / f"{name}.png"
    w, h = Image.open(path).size
    doc.add_picture(str(path), width=Inches(min(width, max_height * w / h)))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.keep_with_next = True
    caption_line(caption)


def table(rows, widths):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        for k, v in (("val", "single"), ("sz", "4"), ("color", "000000")):
            e.set(qn(f"w:{k}"), v)
        borders.append(e)
    t._tbl.tblPr.append(borders)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = t.cell(r, c)
            cell.width = Inches(widths[c])
            cell.text = str(value)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            cell.paragraphs[0].runs[0].font.size = Pt(9.5)
            if r == 0:
                cell.paragraphs[0].runs[0].bold = True
                shade(cell._tc.get_or_add_tcPr(), "F2F2F2")
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def words(*texts):
    return sum(len(t.split()) for t in texts)


# ---------------------------------------------------------------- sections
def front():
    heading(TITLE, 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading("Multi-Agent Investment Research Assistant", 3).alignment = WD_ALIGN_PARAGRAPH.CENTER
    para("Anushka Rajput, Alok Kharwar, Arpit, Angelina", "Team:", center=True)
    para("CSE (Artificial Intelligence), KIET Group of Institutions", center=True)
    para("https://github.com/AnaaOps/the-research-desk", "Repository:", center=True)
    doc.element.body.find(qn("w:sectPr")).addprevious(copy.deepcopy(RULE))

    heading("Project Description", 2)
    description = (
        "The Research Desk is a multi-agent research assistant (several small programs, called agents, that each "
        "do one job) that turns a stock ticker into a sourced research memo in under a minute. It is for students "
        "and first-time investors who would otherwise collect prices, news and economic figures from many websites "
        "by hand.",
        "A user types a ticker into a web page built with React. A FastAPI server passes it to LangGraph, a library "
        "that controls the order in which agents run. Market, News and Macro agents gather evidence at the same "
        "time. A Synthesis agent writes the memo with a language model hosted on Groq, and finished reports are "
        "saved in a SQLite database.",
        "The defining idea is that the memo is not trusted just because a model wrote it. A Fact-check agent "
        "compares it with the collected data and can send it back for a rewrite, while a separate reliability score "
        "tells the reader how complete and fresh that data is.")
    assert 150 <= words(*description) <= 250, words(*description)
    for text in description:
        para(text)

    heading("Objectives", 2)
    bullets([
        "Automate the manual collection of prices, news and economic data into one research memo.",
        "Demonstrate cooperating agents that run in parallel and check one another's work.",
        "Show every source and every failure, so the reader can judge how far to trust the result.",
        "Separate the writing of the memo from the checking and scoring of it.",
        "Keep the project free to run, using free tiers and no frontend build tools.",
    ])

    heading("Key Features", 2)
    features = [
        ("One-ticker research", "Type a ticker and get prices, news, economy and a memo, gathered by three parallel agents."),
        ("Fact-checked AI memo", "A second agent tests the memo's figures and claims, and asks for a rewrite when they fail."),
        ("Evidence reliability score", "A score out of 100 rates completeness, freshness, source quality and consistency of the data."),
        ("AI news sentiment", "A language model labels each headline's tone and removes articles about other organisations."),
        ("Price chart and key figures", "See the day's change, averages, volatility and a one, three or six month chart."),
        ("Live progress", "The page shows each agent as waiting, working, done or failed while research runs."),
        ("Open sources and failures", "Every source is listed with its date, and missing data is stated at the top."),
        ("History and download", "Reopen earlier reports from the database or download any memo as a Markdown file."),
    ]
    assert all(words(t) <= 25 for _, t in features)
    bullets(features)

    heading("Use Cases / Scenarios", 2)
    for title, text in (
            ("A student's first company study",
             "A finance student has to present on Apple the next morning. They search AAPL and read the price "
             "figures, headlines and memo on one page, then download the memo with its source links."),
            ("A cautious first-time investor",
             "A young professional has heard good things about Tesla and wants evidence before forming a view. They "
             "search TSLA, read the risks and the reliability score, and open the sources to check the claims."),
            ("A look at an Indian company",
             "A club member comparing IT firms enters TCS.NS. They get prices in rupees and the news that could be "
             "found, with a note that the economic figures are for the United States.")):
        heading(f"Scenario: {title}", 3)
        para(text)


def architecture():
    heading("Technical Architecture", 2)
    heading("Architecture Overview", 3)
    picture("architecture", "System architecture showing the frontend, backend, agents, AI model layer and data sources.")
    heading("System Components", 3)
    bullets([
        ("Web Interface (React, frontend/app.js)", "takes the ticker, shows progress and displays the report."),
        ("API Server (FastAPI, app/main.py)", "validates input, limits requests, runs jobs and serves the page."),
        ("Orchestrator (LangGraph, app/graph.py)", "runs the agents in order and handles the rewrite loop."),
        ("Research Agents (app/agents/)", "Market Agent, News Agent and Macro Agent collect evidence in parallel."),
        ("Synthesis Agent (app/agents/synthesis.py)", "writes the memo from that evidence using Groq Models."),
        ("Fact-check Agent (app/agents/verifier.py)", "tests the memo against the evidence and can reject it."),
        ("Reliability Module (app/reliability.py)", "scores the quality of the evidence from 0 to 100."),
        ("Report Database (SQLite, app/database.py)", "stores finished reports, agent results and sources."),
    ])
    heading("Data Flow", 3)
    bullets([
        "The user enters a ticker in the Web Interface.",
        "The API Server checks the format, creates a job and starts the Orchestrator.",
        "The Research Agents fetch data from Yahoo Finance, Finnhub and FRED at the same time.",
        "The Synthesis Agent writes the memo and the Reliability Module scores the evidence.",
        "The Fact-check Agent tests the memo and returns it to the Synthesis Agent once if it finds problems.",
        "The API Server saves the report in the Report Database and the Web Interface displays it.",
    ], "decimal")


WORKFLOW = [
    ("Set Up the Foundations", ["Create the project structure", "Configure API keys", "Define data models and database"]),
    ("Build the Research Agents", ["Build the Market Agent", "Build the News Agent", "Build the Macro Agent"]),
    ("Implement the AI Layer", ["Choose the models", "Write the memo prompt", "Build the Fact-check Agent"]),
    ("Connect and Score the Agents", ["Orchestrate with LangGraph", "Score evidence reliability"]),
    ("Build the Backend", ["Add the API routes", "Validate input and handle errors"]),
    ("Build the Frontend", ["Design the page layout", "Render results dynamically"]),
    ("Test the Application", ["Run automated tests", "Check live test cases"]),
    ("Deploy the Application", ["Run it locally", "Share it with Ngrok"]),
]


def workflow_and_prerequisites():
    heading("Project Workflow", 2)
    num = make_list("decimal")
    for n, (title, activities) in enumerate(WORKFLOW, 1):
        item(num, title, f"Milestone {n}")
        sub = make_list("bullet")
        for i, a in enumerate(activities, 1):
            item(sub, f"Activity {n}.{i}: {a}", level=1)

    heading("Prerequisites", 2)
    groups = {
        "Technical Knowledge": ["Python basics and virtual environments", "HTML, CSS, JavaScript and basic React",
                                "REST APIs and JSON", "Git basics"],
        "Software Requirements": ["Python 3.9 or newer, with pip", "A code editor and a modern browser", "Git",
                                  "Node.js is NOT needed"],
        "API / Account Requirements": ["Groq API key, free sign-up: console.groq.com",
                                       "Finnhub API key, free sign-up: finnhub.io",
                                       "FRED API key, free: fred.stlouisfed.org",
                                       "Ngrok account, only for a public link",
                                       "Yahoo Finance needs no account"],
    }
    for name, items in groups.items():
        assert all(words(i) < 12 for i in items)
        heading(name, 3)
        bullets(items)


# ---------------------------------------------------------------- milestones
counter = [0, 0]


def milestone(goal):
    counter[0] += 1
    counter[1] = 0
    heading(f"Milestone {counter[0]}: {WORKFLOW[counter[0] - 1][0]}", 3)
    para(goal)


def activity(text, warning=None):
    title = WORKFLOW[counter[0] - 1][1][counter[1]]
    counter[1] += 1
    heading(f"Activity {counter[0]}.{counter[1]}: {title}", 4)
    para(text)
    if warning:
        para(warning, "Warning:")


def checkpoint(text):
    para(text, "Checkpoint:")


def milestones():
    heading("Milestones & Activities", 2)

    milestone("Prepare the folders, keys and shared data shapes that every later step depends on.")
    activity("Clone the repository and create a virtual environment inside the backend folder. Install the "
             "libraries listed in backend/requirements.txt.", "Run these with Python 3.9 or newer.")
    code("git clone https://github.com/AnaaOps/the-research-desk\ncd the-research-desk/backend\n"
         "python3 -m venv .venv\nsource .venv/bin/activate     # Windows: .venv\\Scripts\\activate\n"
         "pip install -r requirements.txt", "Commands that set up the project.")
    activity("Copy backend/.env.example to backend/.env and paste each key after its name. The app also runs with "
             "the keys left empty, using a template memo and public data.",
             "Never commit .env or show keys in screenshots. It is listed in .gitignore.")
    code("cp .env.example .env\n\n# inside .env\nGROQ_API_KEY=your_groq_key\nFINNHUB_API_KEY=your_finnhub_key\n"
         "FRED_API_KEY=your_fred_key", "The shape of the .env file.")
    activity("app/schemas.py defines what every agent returns, so later steps can treat them alike. "
             "app/database.py stores finished reports in three tables.")
    code(snippet("backend/app/schemas.py", "class AgentResult", "used_fallback"), "The common result of a research agent.")
    picture("er", "Entity relationship diagram: one report has many agent results and many sources.", 5.4)
    checkpoint("The libraries install without errors and the keys are in place.")

    milestone("Write three agents that each collect one kind of evidence and never crash the whole job.")
    activity("app/agents/market.py downloads six months of daily prices from Yahoo Finance and calculates the "
             "change, averages and volatility. An unknown ticker returns a failed result with a message.",
             "yfinance is an unofficial library and can change without notice.")
    code(snippet("backend/app/agents/market.py", "close, vol = hist", "volatility = float"),
         "The core price calculations.")
    activity("app/agents/news.py asks Finnhub first and falls back to Yahoo Finance. A small language model then "
             "drops unrelated headlines and labels the tone of the rest; keywords are used if the model fails.",
             "Finnhub's free plan refuses non-US tickers, so those use the fallback.")
    code(snippet("backend/app/agents/news.py", "labels = ai_label(ticker, items)", 'method = "AI model"'),
         "Applying the model's relevance and tone labels.")
    activity("app/agents/macro.py reads the federal funds rate, consumer price index and unemployment rate from "
             "FRED. Without a key it reads FRED's public CSV download of the same series.")
    code(snippet("backend/app/agents/macro.py", "def _year_ago", "return obs[-1][1]"),
         "Matching the same month last year to calculate inflation.")
    checkpoint("Each agent returns findings, sources and errors for a real ticker.")

    milestone("Add the language models that write the memo and then check it.")
    activity("openai/gpt-oss-120b writes and checks the memo, and the smaller openai/gpt-oss-20b labels headlines. "
             "The settings are in app/llm.py: low temperature for factual text and replies in JSON.",
             "Groq shuts old models down; check its deprecation page if requests start failing.")
    code(snippet("backend/app/llm.py", "body = {", 'body["reasoning_effort"]'), "The request sent to Groq.")
    activity("The system prompt in app/agents/synthesis.py limits the model to the supplied evidence, forbids "
             "advice and treats headlines as data. If the reply is unusable, a template memo is used.")
    code(snippet("backend/app/agents/synthesis.py", "SYSTEM = (", "conflict between pieces of evidence"),
         "The start of the memo prompt.")
    activity("app/agents/verifier.py checks that every number in the memo appears in the evidence, then asks the "
             "model to find wrong claims. Any problem is sent back for one rewrite.",
             "The check reduces errors but cannot guarantee that none remain.")
    code(snippet("backend/app/agents/verifier.py", "def check_memo", "do not claim the memo passed"),
         "The two checks made on every memo.")
    checkpoint("A memo is written from real evidence and receives a passed, revised or flagged result.")

    milestone("Join the agents into one workflow and rate the evidence it produced.")
    activity("app/graph.py starts the three Research Agents together and waits for all of them before synthesis. "
             "A conditional edge sends a rejected memo back to the Synthesis Agent.")
    code(snippet("backend/app/graph.py", "g = StateGraph(State)", "return g.compile()"), "The agent graph.")
    activity("app/reliability.py combines completeness (30%), freshness (30%), source quality (20%) and consistency "
             "(20%). Missing agents cap the score, so an incomplete report cannot look strong.")
    code(snippet("backend/app/reliability.py", "total = round(", "total = cap"), "The weighted score and its cap.")
    checkpoint("One call to the graph returns a checked memo and a score.")

    milestone("Expose the workflow through a web server that is safe to call.")
    activity("app/main.py offers POST /api/research to start a job and GET /api/research/{job_id} to follow it. "
             "Other routes return history, a downloadable memo and a health check.")
    code(snippet("backend/app/main.py", '@app.post("/api/research"', "return job"), "The route that starts research.")
    picture("apidocs", "The interactive API list that FastAPI serves at /docs.", 5.0)
    activity("app/validation.py rejects badly formed tickers before any agent runs. The server also limits requests "
             "per minute and caches a result for five minutes.", "Port 8000 must be free when the server starts.")
    code(snippet("backend/app/validation.py", "_TICKER = re.compile", "return t"), "Ticker validation.")
    checkpoint("The API returns a finished report for a valid ticker and a clear error for an invalid one.")

    milestone("Present the report in a layout that feels like a stock research site.")
    activity("frontend/styles.css sets a top search bar, a figures table beside the chart and a memo set out as an "
             "article. The page folds to one column on a phone.")
    code(snippet("frontend/styles.css", "@media (max-width: 760px)", ".headlines, .sources"), "The phone layout rules.")
    activity("frontend/app.js starts a job, then asks for its status every second until the memo is ready. React "
             "redraws the page as data arrives and escapes outside text.",
             "React loads from a public CDN, so the browser needs internet access.")
    code(snippet("frontend/app.js", "let current = await start();", "current = await api"), "Polling the job.")
    checkpoint("A search in the browser shows progress and then a full report.")

    milestone("Prove the behaviour with repeatable tests and real searches.")
    activity("The tests in backend/tests replace the data sources and models with fakes, so they run offline. They "
             "cover validation, agent failure, scoring, storage, sentiment and the rewrite loop.")
    code("$ pip install -r requirements-dev.txt\n$ python -m pytest -q\n" + "\n".join(INFO["tests"]),
         "Output of the test run.")
    activity("Search real and invalid tickers and compare the page with the expected result. The table shows the "
             "cases run while this report was generated.")
    runs = INFO["runs"]
    outcome = lambda t: (f"{sum(runs[t]['agents'][a] == 'done' for a in ('market', 'news', 'macro'))} of 3 agents, "
                         f"score {runs[t]['score']}, check {runs[t]['fact_check']}, {runs[t]['seconds']} s")
    table([["Input", "Expected result", "Observed"],
           ["AAPL", "Full report", outcome("AAPL")],
           ["TCS.NS", "Report in rupees, news by fallback", outcome("TCS.NS")],
           ["ZZZY (not a company)", "Failures shown, score at most 46", outcome("ZZZY")],
           ["bad ticker!", "Rejected with a message", "Rejected (see Input Section)"]], [1.4, 2.2, 2.7])
    checkpoint("All tests pass and the live cases behave as expected.")

    milestone("Run the finished project and, if wanted, share it.")
    activity("From the backend folder, start the server and open http://localhost:8000. Before a demo, check that "
             ".env has the keys and that the machine is online.")
    code("source .venv/bin/activate\nuvicorn app.main:app --port 8000", "Starting the application.")
    activity("Add NGROK_AUTHTOKEN to .env, install pyngrok and run backend/run_public.py, which prints a public "
             "address.", "Anyone with the address can use your API quota. Stop the script after the demo.")
    code("pip install pyngrok\npython run_public.py", "Creating a temporary public link.")
    checkpoint("The application opens on the local machine, or on the printed public address.")


# ---------------------------------------------------------------- closing sections
def exploring():
    heading("Exploring the Application", 2)
    heading("Home Page", 3)
    picture("home", "The opening screen.")
    para("The user reads what the site does and searches from the top bar or picks an example company.")
    heading("Input Section", 3)
    picture("invalid", "An invalid ticker is refused.")
    para("The user enters a ticker such as AAPL or TCS.NS. Badly formed input is rejected before any agent runs.")
    heading("Processing State", 3)
    picture("progress", "Agents reporting progress.")
    para("Each step shows whether it is waiting, working, done or failed.")
    heading("Results Section", 3)
    para("The user receives:", keep=True)
    bullets(["Company name, price, day's change and exchange", "Key figures and a price chart",
             "Fact-check result and research memo", "Risks, disagreements and US economic figures",
             "Headlines with publisher, date and tone", "Reliability score with its four parts",
             "Source list, memo download and report history"])
    picture("report_top", "Price, key figures and chart.")
    picture("memo", "The fact-check result, memo, risks and economy.")
    picture("headlines", "Headlines judged by the AI model, with unrelated articles removed.")
    picture("reliability", "The reliability score and every source used.")
    heading("Missing Data", 3)
    picture("failure", "A ticker that does not exist.")
    para("Missing data is stated at the top, and the score is capped.")
    heading("Report History", 3)
    picture("history", "Earlier reports.")
    para("Selecting a ticker reopens its saved report.")


def closing():
    runs = INFO["runs"]
    slowest = max(r["seconds"] for r in runs.values())
    passed = INFO["tests"][-1].split(" in ")[0]
    heading("Results / Outcomes", 2)
    bullets([
        f"Automation met: one ticker produced a full memo, and the slowest of {len(runs)} live searches took "
        f"{slowest} seconds, verified by timing the runs made for this report.",
        "Cooperating agents met: the Fact-check Agent caught three deliberately planted errors (a false price "
        "trend, an invented takeover and buy advice), verified by a manual check on 8 December 2026.",
        f"Transparency and separation met: {passed} automated tests, including failed agents, score caps and the "
        "rewrite loop, verified by running pytest.",
        f"Free to run met: with every key left blank, {INFO['no_keys']['agents_ok']} of 3 research agents still "
        "returned data and a template memo was produced, verified by a live run.",
        "Partly met: coverage of Indian companies is weaker (some, such as INFY.NS in one check, returned no news), "
        "and the public Ngrok link has not yet been tried.",
    ])

    heading("Future Scope", 2)
    bullets([
        ("Company fundamentals", "adding revenue, profit and valuation ratios would give the memo a view of the business."),
        ("Indian data sources", "local news and economic figures would make reports on .NS shares as useful as US ones."),
        ("Faster, cheaper model use", "caching headline labels would reduce calls and avoid free-tier limits."),
        ("Measured accuracy", "a labelled set of headlines and memos would show how often the AI agents are right."),
        ("Production readiness", "user accounts, HTTPS hosting and a shared database would let many people use it safely."),
    ])

    heading("Conclusion", 2)
    conclusion = (
        "The Research Desk shows that useful research help comes from dividing work and checking it, not from asking "
        "one model for an answer. Small agents with clear jobs, joined by LangGraph and served through FastAPI and "
        "React, turned scattered public data into a readable memo with its sources attached. The lesson worth "
        "keeping is to treat generated text as a draft: test it against the evidence, send it back when it fails, "
        "and tell the reader how good that evidence was. The same pattern could be reused for study summaries, news "
        "briefings or any report where a confident but wrong sentence would mislead.")
    assert 80 <= words(conclusion) <= 120, words(conclusion)
    para(conclusion)


if __name__ == "__main__":
    clear_body()
    logos()
    for section in (front, architecture, workflow_and_prerequisites, milestones, exploring, closing):
        section()
    doc.save(OUT)
    print("Wrote", OUT)
