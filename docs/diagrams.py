"""Architecture, workflow and ER diagrams drawn as SVG, so they stay sharp in the report."""

STYLE = ("<style>body{margin:0;background:#fff;font-family:Helvetica,Arial,sans-serif}"
         ".t{font-size:15px;font-weight:700;fill:#14213d}.s{font-size:12px;fill:#475069}"
         ".g{font-size:12px;font-weight:700;fill:#5d6678;letter-spacing:1px}"
         ".f{font-size:13px;fill:#14213d;font-family:Menlo,monospace}</style>")
ARROW = ("<defs><marker id='a' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' "
         "orient='auto-start-reverse'><path d='M0 0L10 5L0 10z' fill='#475069'/></marker></defs>")


def svg(w, h, body):
    return (f"<html><body>{STYLE}<svg id='d' xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}'>"
            f"{ARROW}{body}</svg></body></html>")


def box(x, y, w, h, title, lines=(), fill="#eef2ff", stroke="#1f4fd8"):
    out = f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='10' fill='{fill}' stroke='{stroke}' stroke-width='1.5'/>"
    top = y + h / 2 - (len(lines) * 17) / 2 + 5
    out += f"<text class='t' x='{x + w / 2}' y='{top}' text-anchor='middle'>{title}</text>"
    for i, line in enumerate(lines):
        out += f"<text class='s' x='{x + w / 2}' y='{top + 18 * (i + 1)}' text-anchor='middle'>{line}</text>"
    return out


def arrow(*points, both=False):
    d = "M" + " L".join(f"{x} {y}" for x, y in points)
    start = " marker-start='url(#a)'" if both else ""
    return f"<path d='{d}' fill='none' stroke='#475069' stroke-width='1.6' marker-end='url(#a)'{start}/>"


def architecture():
    """Component names here must match the report's System Components and Data Flow."""
    green, amber, violet = ("#ecfdf3", "#12794a"), ("#fff7e6", "#9a6700"), ("#f5edff", "#6b2fbf")
    b = "<text class='g' x='20' y='24'>FRONTEND</text>"
    b += box(260, 30, 380, 56, "Web Interface", ["React single page"])
    b += arrow((450, 88), (450, 128), both=True)
    b += "<text class='s' x='462' y='112'>REST / JSON</text><text class='g' x='20' y='124'>BACKEND</text>"
    b += box(260, 130, 380, 56, "API Server", ["FastAPI"])
    b += arrow((642, 158), (700, 158), both=True)
    b += box(702, 130, 180, 56, "Report Database", ["SQLite"], *amber)
    b += arrow((450, 188), (450, 222))
    b += box(260, 224, 380, 56, "Orchestrator", ["LangGraph"])
    b += arrow((450, 282), (450, 314))
    b += "<rect x='140' y='316' width='620' height='112' rx='12' fill='none' stroke='#12794a' stroke-dasharray='6 4'/>"
    b += "<text class='t' x='450' y='338' text-anchor='middle'>Research Agents</text>"
    for x, name, sub in ((156, "Market Agent", "prices"), (354, "News Agent", "headlines"), (552, "Macro Agent", "economy")):
        b += box(x, 350, 192, 64, name, [sub], *green)
    b += "<text class='g' x='20' y='466'>EXTERNAL DATA SOURCES</text>"
    b += arrow((450, 430), (450, 456), both=True)
    b += box(260, 458, 380, 52, "Yahoo Finance, Finnhub, FRED", (), *amber)
    b += arrow((760, 372), (790, 372), (790, 545), (130, 545), (130, 576))
    b += box(30, 578, 200, 60, "Synthesis Agent", ["writes the memo"], *green)
    b += arrow((232, 596), (298, 596))
    b += arrow((300, 622), (234, 622))
    b += "<text class='s' x='236' y='656'>rewrite once</text>"
    b += box(300, 578, 200, 60, "Fact-check Agent", ["tests the memo"], *green)
    b += arrow((502, 608), (558, 608))
    b += box(560, 578, 200, 60, "Reliability Module", ["scores evidence"])
    b += "<text class='g' x='20' y='694'>AI MODEL LAYER</text>"
    b += box(260, 704, 380, 52, "Groq Models", ["openai/gpt-oss-120b and gpt-oss-20b"], *violet)
    b += arrow((130, 640), (130, 730), (258, 730), both=True)
    b += arrow((400, 640), (400, 702), both=True)
    b += arrow((846, 372), (846, 730), (642, 730), both=True) if False else ""
    b += "<text class='s' x='650' y='724'>News Agent also uses it</text><text class='s' x='650' y='740'>for headline sentiment</text>"
    return svg(900, 770, b)


def workflow():
    b = box(300, 10, 240, 46, "User enters a ticker")
    b += arrow((420, 58), (420, 82))
    b += box(300, 84, 240, 46, "Input check (format)")
    for x, name in ((60, "Market agent"), (330, "News agent"), (600, "Macro agent")):
        b += arrow((420, 132), (420, 152), (x + 90, 152), (x + 90, 176))
        b += box(x, 178, 180, 46, name, (), "#ecfdf3", "#12794a")
        b += arrow((x + 90, 226), (x + 90, 248), (420, 248), (420, 270))
    b += "<text class='s' x='620' y='146'>runs in parallel</text>"
    b += box(280, 272, 280, 46, "Synthesis agent writes the memo", (), "#ecfdf3", "#12794a")
    b += arrow((420, 320), (420, 344))
    b += box(280, 346, 280, 46, "Fact-check agent tests the memo", (), "#ecfdf3", "#12794a")
    b += arrow((562, 369), (640, 369), (640, 295), (562, 295))
    b += "<text class='s' x='650' y='330'>problems found:</text><text class='s' x='650' y='346'>rewrite once</text>"
    b += arrow((420, 394), (420, 418))
    b += box(280, 420, 280, 46, "Score evidence, save and show")
    return svg(840, 478, b)


def er():
    def table(x, y, name, fields):
        w, h = 280, 40 + 22 * len(fields)
        out = f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='#fff' stroke='#1f4fd8' stroke-width='1.5'/>"
        out += f"<rect x='{x}' y='{y}' width='{w}' height='30' fill='#1f4fd8'/>"
        out += f"<text class='t' x='{x + w / 2}' y='{y + 20}' text-anchor='middle' style='fill:#fff'>{name}</text>"
        for i, f in enumerate(fields):
            out += f"<text class='f' x='{x + 12}' y='{y + 50 + 22 * i}'>{f}</text>"
        return out

    b = table(20, 90, "reports", ["job_id  TEXT  PK", "ticker  TEXT", "created_at  TEXT",
                                  "reliability_score  INTEGER", "written_by  TEXT", "payload  TEXT (JSON)"])
    b += table(500, 10, "agent_results", ["id  INTEGER  PK", "job_id  TEXT  FK", "agent  TEXT",
                                          "status  TEXT", "summary  TEXT (JSON)"])
    b += table(500, 200, "sources", ["id  INTEGER  PK", "job_id  TEXT  FK", "name  TEXT", "url  TEXT",
                                     "fetched_at  TEXT", "data_as_of  TEXT"])
    b += arrow((300, 150), (400, 150), (400, 80), (498, 80))
    b += arrow((300, 200), (400, 200), (400, 270), (498, 270))
    for y in (72, 262):
        b += f"<text class='s' x='474' y='{y}'>N</text>"
    for y in (142, 192):
        b += f"<text class='s' x='310' y='{y}'>1</text>"
    return svg(800, 390, b)


ALL = {"architecture": architecture, "workflow": workflow, "er": er}
