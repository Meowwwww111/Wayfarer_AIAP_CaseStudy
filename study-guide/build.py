#!/usr/bin/env python3
"""Assemble index.html for the AIAP study notes (Section 0 orientation; Sections 1 and 2, read on Days 1-2).

Edit the fragments in content/ (and the BOOKS configuration below), then run:

    python build.py

Only the Python standard library is used. The generated index.html opens directly
from disk; keep the whole folder together (assets/, content/ is not needed to read).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTENT = HERE / "content"

GUIDE_TITLE = "Project Scoping & LLM System Design"   # plain text: browser-tab titles
SITE_TITLE = html.escape(GUIDE_TITLE)                  # HTML: header, breadcrumbs
SITE_TITLE_SHORT = "Scoping &amp; LLM Design"          # header title on phones
SITE_CREDIT = "AIAP · Deep-skilling notes"
THEME_KEY = "aiap-scoping-theme"
LAST_TAB_KEY = "aiap-scoping-last-tab"
# The week's groups and timings page (password-protected): tabs #groups, #timings and #presentations.
GROUPS_URL = "https://claude.ai/artifact/6sXe3JJQkW6SR2fYWSPqf1?sk=JhxMVXCoG0OyyFuSHhEnJA"

BOOKS = [
    {
        "id": "section0",
        "prefix": "s0-",
        "storageKey": "aiap-scoping-section0-v1",
        "quizKey": "aiap-scoping-section0-quiz-v1",
        "tabNum": "Section 0",
        "tabTitle": "Start here",
        "tabLabel": "Section 0 · Start here",
        "docTitle": f"Section 0 · Start here — {GUIDE_TITLE}",
        "fragments": ["section0.html"],
        "quiz": None,
        "quick": [("s0-objectives", "Objectives"), ("s0-week", "The six days"), ("s0-deliverables", "Deliverables"), ("s0-assessment", "Assessment")],
        "hero": {
            "crumb": ["AIAP", SITE_TITLE, "Section 0"],
            "eyebrow": "Section 0 · Start here",
            "title": "How the week works",
            "intro": (
                "This week is meant to get you comfortable <strong>working under ambiguity</strong>, and to train "
                "your <strong>communication</strong> and your <strong>requirements discovery</strong>. Read this "
                "section first: it sets out the six days from Friday 13 to Friday 20 November, what your team "
                "hands in and how the final presentation works. Your team has already been assigned one of the four "
                "client use cases in Section 1. Come back to this section whenever you need to check a date or a "
                "deliverable."
            ),
            "meta": "7 short chapters · about 12 minutes",
            "actions": [("s0-week", "See the six days", True), ("s0-deliverables", "What you hand in", False)],
            "cards": [
                ("Read first", [
                    "The aim of the week",
                    "The six days, with dates and milestones",
                    "What your team hands in",
                    "How the final presentation runs",
                ]),
                ("Do on Friday 13 November", [
                    "Read Section 1",
                    "Meet your team and study your assigned use case",
                    "Prepare and rank your questions for Monday",
                    "Test your model access",
                ]),
                ("Keep handy", [
                    "The milestones for each day",
                    "The setup checklist",
                    "Questions apprentices ask",
                ]),
            ],
            "path": ["Aim and objectives", "The six days", "Deliverables", "Assessment", "Setup"],
        },
        "refs": [],
        "footer": (
            "<p><strong>Section 0 · Start here.</strong> Orientation for the AIAP deep-skilling week on "
            "project scoping and LLM system design, Friday 13 to Friday 20 November.</p>"
            "<p>All organisations, people, documents and figures in these notes are fictional and exist for "
            "training only. Your mentor confirms team membership, the times of your scoping meeting and "
            "presentation, and where to hand in your work.</p>"
        ),
    },
    {
        "id": "section1",
        "prefix": "s1-",
        "storageKey": "aiap-scoping-section1-v1",
        "quizKey": "aiap-scoping-section1-quiz-v1",
        "tabNum": "Section 1",
        "tabTitle": "Project scoping",
        "tabLabel": "Section 1 · Project scoping",
        "docTitle": f"Section 1 · Project scoping — {GUIDE_TITLE}",
        "fragments": ["day1-start.html", "day1-scoping.html", "day1-practice.html", "day1-usecases.html"],
        "quiz": "day1-quiz.json",
        "quick": [("s1-start", "Running example"), ("s1-checklist", "Key concepts"), ("s1-quiz", "Quiz"), ("s1-usecases", "Use cases")],
        "hero": {
            "crumb": ["AIAP", SITE_TITLE, "Section 1"],
            "eyebrow": "Section 1 · Project scoping",
            "title": "From a vague ask to a scope you can build",
            "intro": (
                "Almost every AI project starts with a sentence like “Can AI do this for us?” "
                "This section shows you how to turn that sentence into an agreement: who the system is for, what it must "
                "change, how everyone will know it worked, and what gets decided next. Read it in the first half of "
                "Friday 13 November. It ends with the four client cases, including the one your team has been "
                "assigned, and you spend the rest of the day preparing for your scoping meeting on Monday 16 November. Section 2 "
                "comes after that meeting."
            ),
            "meta": "9 chapters · about an hour, including a 10-question practice quiz and the four client cases",
            "actions": [("s1-start", "Start with the running example", True), ("s1-usecases", "See the four use cases", False)],
            "cards": [
                ("You will learn", [
                    "Why a scope is an agreement, not a feature list",
                    "How to run discovery that surfaces hidden facts",
                    "How to write requirements you can test",
                    "How to judge feasibility before you build",
                ]),
                ("You will produce", [
                    "A stakeholder and workflow map",
                    "An evidence log: facts, assumptions, open questions",
                    "Ranked discovery questions for your client",
                    "A first draft of your scoping document",
                ]),
                ("You will do", [
                    "Study the brief for your assigned use case",
                    "Rank the questions for your scoping meeting",
                    "Draft a first scope, assumptions marked",
                    "Plan who asks what (everyone asks), and your read-back",
                ]),
            ],
            "path": ["Agree what scoping is", "Ask better questions", "Write testable requirements", "Check feasibility", "Meet your client"],
        },
        "refs": [
            ("PDPC: Advisory Guidelines on Use of Personal Data in AI Recommendation and Decision Systems (2024)",
             "https://www.pdpc.gov.sg/guidelines-and-consultation/2024/02/advisory-guidelines-on-use-of-personal-data-in-ai-recommendation-and-decision-systems"),
            ("PDPC: Advisory Guidelines on Use of Personal Data in Generative AI (July 2026), listed on the PDPC website",
             "https://www.pdpc.gov.sg/"),
            ("PDPC: Guide to Cross-Border Data Transfers",
             "https://www.pdpc.gov.sg/organisations/resources/guidance-by-topic/guide-to-cross-border-data-transfers"),
        ],
        "footer": (
            "<p><strong>Section 1 · Project scoping.</strong> Reading notes for the AIAP deep-skilling week on "
            "project scoping and LLM system design. Adapted from AISG’s project-scoping curriculum and the "
            "scoping questions used on AISG LLM projects.</p>"
            "<p>All organisations, people, documents and figures in these notes are fictional and exist for "
            "training only. Guidance on personal data is not legal advice; your client’s data protection "
            "officer and legal team make those calls.</p>"
        ),
    },
    {
        "id": "section2",
        "prefix": "s2-",
        "storageKey": "aiap-scoping-section2-v1",
        "quizKey": "aiap-scoping-section2-quiz-v1",
        "tabNum": "Section 2",
        "tabTitle": "LLM system design",
        "tabLabel": "Section 2 · LLM system design",
        "docTitle": f"Section 2 · LLM system design — {GUIDE_TITLE}",
        "fragments": ["day2-design.html", "day2-diagrams.html", "day2-evaluation.html", "day2-risk-ops.html", "day2-delivery.html", "day2-practice.html"],
        "quiz": "day2-quiz.json",
        "quick": [("s2-approach", "Approach"), ("s2-diagrams", "Diagrams"), ("s2-evaluation", "Evaluation"), ("s2-quiz", "Quiz")],
        "hero": {
            "crumb": ["AIAP", SITE_TITLE, "Section 2"],
            "eyebrow": "Section 2 · LLM system design",
            "title": "From a scope to a design you can defend",
            "intro": (
                "Section 1 was about what to build and why. This section is about how: choosing the simplest approach "
                "that works, sketching the whole system around the model, deciding how you will prove it works, "
                "and facing the risks and costs before your client does. Read it on Monday 16 November, after your "
                "scoping meeting: it turns your scope into the design you build from Tuesday 17 to Thursday "
                "19 November and present on Friday 20 November."
            ),
            "meta": "11 chapters · about 75 minutes, including a 10-question practice quiz · Chapter 07 plans your build and final presentation",
            "actions": [("s2-approach", "Start with the approach", True), ("s2-presentation", "What to bring on Friday 20 November", False)],
            "cards": [
                ("You will learn", [
                    "How to choose between software, a classifier, a prompt, a workflow, RAG and an agent",
                    "What the whole system around the model must include",
                    "How to evaluate LLM outputs against the real cost of errors",
                    "The main security, privacy, cost and operating risks",
                ]),
                ("You will produce", [
                    "An approach decision, with the alternatives you rejected",
                    "Architecture diagrams a reviewer can check in a minute",
                    "An evaluation plan with pass thresholds",
                    "A risk list, a cost and value estimate, and a build plan",
                ]),
                ("You will do", [
                    "Turn your scope into a design",
                    "Build and evaluate your proof of concept, Tuesday to Thursday",
                    "Write and test your team’s scoping skill",
                    "Present and defend it all on Friday 20 November",
                ]),
            ],
            "path": ["Choose the approach", "Sketch and draw the system", "Plan the evaluation", "Face risks and costs", "Plan the build and presentation"],
        },
        "refs": [
            ("Anthropic: Building effective agents (workflows versus agents)", "https://www.anthropic.com/engineering/building-effective-agents"),
            ("The C4 model: notation and diagram review checklist", "https://c4model.com/"),
            ("draw.io (diagrams.net): free diagram editor, browser and desktop", "https://www.drawio.com/"),
            ("Excalidraw: open-source sketching whiteboard", "https://excalidraw.com/"),
            ("Mermaid: diagrams written as text", "https://mermaid.js.org/"),
            ("OWASP Top 10 for LLM Applications (2025)", "https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/"),
            ("OWASP Top 10 for Agentic Applications (2026)", "https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/"),
            ("Singapore launches the Model AI Governance Framework for Agentic AI (MDDI, January 2026)", "https://www.mddi.gov.sg/newsroom/singapore-launches-new-model-ai-governance-framework-for-agentic-ai--/"),
            ("Updated Model AI Governance Framework for Agentic AI (IMDA factsheet, May 2026)", "https://www.imda.gov.sg/resources/press-releases-factsheets-and-speeches/factsheets/2026/updated-model-ai-governance-framework-for-agentic-ai"),
            ("PDPC: Advisory Guidelines on Use of Personal Data in Generative AI (July 2026), listed on the PDPC website",
             "https://www.pdpc.gov.sg/"),
            ("Agent Skills: SKILL.md format specification", "https://agentskills.io/specification"),
        ],
        "footer": (
            "<p><strong>Section 2 · LLM system design.</strong> Reading notes for the AIAP deep-skilling week on "
            "project scoping and LLM system design. Adapted from AISG’s project-scoping curriculum and the "
            "ML-systems design notebooks, rewritten for LLM systems.</p>"
            "<p>All organisations, people, documents and figures are fictional. Prices in the cost examples are "
            "illustrative assumptions, not any provider’s price list; use your provider’s current prices "
            "and your own measured token counts. Security and privacy guidance is not legal advice.</p>"
        ),
    },
]

# Names the course owner asked to keep out of these notes (tool attributions and models not used
# on the course). The build stops if any of them appears in the generated page.
FORBIDDEN = re.compile(r"astra|claude|sea[\s-]?lion", re.I)

SECTION_RE = re.compile(r"(<section\b[^>]*>)(.*?)(</section>)", re.S)
ATTR_RE = re.compile(r'([a-zA-Z-]+)="([^"]*)"')
H3_RE = re.compile(r"<h3(?![^>]*\bid=)([^>]*)>(.*?)</h3>", re.S)
ID_RE = re.compile(r'\bid="([^"]+)"')
HREF_RE = re.compile(r'href="#([^"]+)"')


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:48].rstrip("-") or "part"


def attrs(tag: str) -> dict:
    return dict(ATTR_RE.findall(tag))


def add_h3_ids(section_id: str, body: str, used: set) -> str:
    def repl(m):
        base = f"{section_id}-{slugify(m.group(2))}"
        hid, n = base, 2
        while hid in used:
            hid = f"{base}-{n}"
            n += 1
        used.add(hid)
        return f'<h3 id="{hid}"{m.group(1)}>{m.group(2)}</h3>'
    return H3_RE.sub(repl, body)


def load_sections(book: dict, used_ids: set) -> list[dict]:
    raw = "\n".join((CONTENT / f).read_text(encoding="utf-8") for f in book["fragments"])
    sections = []
    for m in SECTION_RE.finditer(raw):
        a = attrs(m.group(1))
        sid = a.get("id")
        if not sid or not sid.startswith(book["prefix"]):
            sys.exit(f"Section without a {book['prefix']} id in {book['id']}: {m.group(1)}")
        body = add_h3_ids(sid, m.group(2), used_ids)
        sections.append({"id": sid, "title": a.get("data-title", sid), "num": a.get("data-num", ""),
                         "open": m.group(1), "body": body})
    return sections


def footer_html(sec: dict, nxt: dict | None) -> str:
    nxt_html = (f'<a class="next-link" href="#{nxt["id"]}">Next: {nxt["title"]} →</a>' if nxt else
                '<a class="next-link" href="#top-of-page">Back to the top ↑</a>')
    return (f'<div class="section-footer"><button type="button" class="btn study-btn" data-section="{sec["id"]}" '
            f'aria-pressed="false">Mark as studied</button>{nxt_html}</div>')


def hero_html(book: dict) -> str:
    h = book["hero"]
    crumb = '<span aria-hidden="true">/</span>'.join(h["crumb"])
    actions = "".join(
        f'<a class="btn{" btn-primary" if primary else ""}" href="#{target}">{label}</a>'
        for target, label, primary in h["actions"])
    cards = "".join(
        f'<div class="scope-card"><div class="card-label">{label}</div><ul>'
        + "".join(f"<li>{item}</li>" for item in items) + "</ul></div>"
        for label, items in h["cards"])
    path = '<li class="path-label">Learning path</li>' + '<li class="arrow" aria-hidden="true">→</li>'.join(
        f'<li class="stage">{s}</li>' for s in h["path"])
    return (f'<header class="hero" id="{book["id"]}">'
            f'<div class="breadcrumb">{crumb}</div>'
            f'<div class="eyebrow">{h["eyebrow"]}</div>'
            f'<h1>{h["title"]}</h1>'
            f'<p class="hero-intro">{h["intro"]}</p>'
            f'<p class="hero-meta">{h["meta"]}</p>'
            f'<div class="hero-actions">{actions}</div>'
            f'<div class="scope-cards">{cards}</div>'
            f'<ol class="learning-path" aria-label="Learning path">{path}</ol>'
            f'</header>')


def sidebar_html(book: dict, sections: list[dict], hidden: bool) -> str:
    items = "".join(
        f'<li data-section="{s["id"]}"><a href="#{s["id"]}"><span class="num">{s["num"]}</span>'
        f'<span class="label">{s["title"]}</span><span class="check" aria-hidden="true">✓</span></a></li>'
        for s in sections)
    refs = "".join(f'<li><a href="{url}" target="_blank" rel="noopener">{html.escape(t)}</a></li>'
                   for t, url in book["refs"])
    return (f'<div class="side-block" data-book="{book["id"]}"{" hidden" if hidden else ""}>'
            f'<p class="nav-label">{book["tabLabel"]}</p>'
            f'<div class="study-progress"><span class="study-count">0 of {len(sections)} chapters studied</span>'
            f'<div class="track"><span></span></div></div>'
            f'<ul class="chapter-list">{items}</ul>'
            + (f'<p class="nav-label" style="margin-top:26px">References</p><ul class="side-refs">{refs}</ul>'
               f'<p class="side-note">Links to outside references need an internet connection; everything else works offline.</p>'
               if refs else '') +
            f'</div>')


def validate_quiz(book: dict, questions: list, section_ids: set, all_ids: set) -> None:
    if len(questions) != 10:
        sys.exit(f"{book['id']}: expected exactly 10 questions, found {len(questions)}")
    for q in questions:
        if len(q["options"]) != 4:
            sys.exit(f"{book['id']} Q{q['id']}: needs four options")
        if q["answer"] not in (0, 1, 2, 3):
            sys.exit(f"{book['id']} Q{q['id']}: answer index must be 0-3")
        if q["reviewId"] not in all_ids:
            sys.exit(f"{book['id']} Q{q['id']}: reviewId {q['reviewId']} not found")
        for key in ("question", "explanation", "topic"):
            if not q.get(key):
                sys.exit(f"{book['id']} Q{q['id']}: missing {key}")


LINK_RE = re.compile(r'<a href="#([^"]+)"[^>]*>(.*?)</a>', re.S)
LABEL_RES = [re.compile(r"Section (\d), Chapters? (\d\d)"), re.compile(r"^(\d) · (\d\d)$"), re.compile(r"()\bChapters? (\d\d)")]


def check_chapter_labels(book_sections: dict) -> None:
    """Stop the build if a link's chapter label doesn't match the chapter it points to."""
    where = {}  # any id -> (section number as a string, chapter number)
    for book in BOOKS:
        sec_no = book["tabNum"].split()[-1]
        for s in book_sections[book["id"]]:
            for i in [s["id"]] + ID_RE.findall(s["body"]):
                where[i] = (sec_no, s["num"])
    problems = []
    for book in BOOKS:
        for s in book_sections[book["id"]]:
            for target, text in LINK_RE.findall(s["body"]):
                if target not in where:
                    continue
                label = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
                for rx in LABEL_RES:
                    m = rx.search(label)
                    if m:
                        sec, chap = m.group(1), m.group(2)
                        want_sec, want_chap = where[target]
                        if chap != want_chap or (sec and sec != want_sec):
                            problems.append(f"{s['id']}: '{label}' points to {target} (Section {want_sec}, Chapter {want_chap})")
                        break
    if problems:
        sys.exit("Chapter labels that don't match their targets:\n  " + "\n  ".join(problems))


ICON_SEARCH = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
               '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>')
ICON_MOON = ('<svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
             '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>')
ICON_SUN = ('<svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
            '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2.2M12 19.3v2.2M4.6 4.6l1.6 1.6M17.8 17.8l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.6 19.4l1.6-1.6M17.8 6.2l1.6-1.6"/></svg>')
ICON_MENU = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
             '<path d="M4 7h16M4 12h16M4 17h16"/></svg>')
ICON_CLOSE = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
              '<path d="M6 6l12 12M18 6 6 18"/></svg>')
ICON_GROUPS = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
               '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 19.5a5.5 5.5 0 0 1 11 0"/>'
               '<circle cx="17" cy="9" r="2.6"/><path d="M15.6 14.4a4.6 4.6 0 0 1 4.9 5.1"/></svg>')


def build() -> None:
    used_ids: set = set()
    book_sections = {}
    for book in BOOKS:
        book_sections[book["id"]] = load_sections(book, used_ids)

    panels, sides, tabs, quick, quiz_scripts = [], [], [], [], []
    for i, book in enumerate(BOOKS):
        secs = book_sections[book["id"]]
        parts = []
        for j, s in enumerate(secs):
            nxt = secs[j + 1] if j + 1 < len(secs) else None
            parts.append(s["open"] + s["body"] + footer_html(s, nxt) + "</section>")
        panels.append(
            f'<div class="panel" id="panel-{book["id"]}" role="tabpanel" aria-labelledby="tab-{book["id"]}" '
            f'data-book="{book["id"]}"{" hidden" if i else ""}>' + hero_html(book) + "\n".join(parts) +
            f'<footer class="panel-footer">{book["footer"]}</footer></div>')
        sides.append(sidebar_html(book, secs, hidden=bool(i)))
        tabs.append(
            f'<button type="button" class="tab" role="tab" id="tab-{book["id"]}" aria-controls="panel-{book["id"]}" '
            f'aria-selected="{"true" if i == 0 else "false"}" tabindex="{0 if i == 0 else -1}" data-book="{book["id"]}">'
            f'<span class="tab-num">{book["tabNum"]}</span><span class="tab-title">{book["tabTitle"]}</span></button>')
        for target, label in book["quick"]:
            quick.append(f'<a href="#{target}" data-book="{book["id"]}"{" hidden" if i else ""}>{label}</a>')

    body_html = "\n".join(panels)
    all_ids = set(ID_RE.findall(body_html)) | {"top-of-page"}
    for b in BOOKS:
        all_ids.add(b["id"])

    # validate ids and links
    dupes = {x for x in ID_RE.findall(body_html) if ID_RE.findall(body_html).count(x) > 1}
    if dupes:
        sys.exit(f"Duplicate ids: {sorted(dupes)}")
    missing = sorted({h for h in HREF_RE.findall(body_html) if h not in all_ids})
    if missing:
        sys.exit(f"Broken in-page links: {missing}")
    check_chapter_labels(book_sections)

    for book in BOOKS:
        if not book.get("quiz"):
            continue
        questions = json.loads((CONTENT / book["quiz"]).read_text(encoding="utf-8"))
        validate_quiz(book, questions, {s["id"] for s in book_sections[book["id"]]}, all_ids)
        quiz_scripts.append(
            f'<script type="application/json" id="quiz-data-{book["id"]}">'
            + json.dumps(questions, ensure_ascii=False).replace("</", "<\\/") + "</script>")

    config = {
        "themeKey": THEME_KEY,
        "lastTabKey": LAST_TAB_KEY,
        "books": [{k: b[k] for k in ("id", "prefix", "storageKey", "quizKey", "tabLabel", "docTitle")} for b in BOOKS],
    }

    page = f"""<!doctype html>
<html lang="en-SG" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(BOOKS[0]["docTitle"])}</title>
<meta name="description" content="Orientation (Section 0) and self-paced reading notes (Sections 1 and 2) for the AIAP week on project scoping and LLM system design.">
<link rel="icon" href="assets/aisg-emblem.png" type="image/png">
<script>(function(){{try{{var t=localStorage.getItem('{THEME_KEY}');if(t&&JSON.parse(t)==='light'){{document.documentElement.setAttribute('data-theme','light');}}}}catch(e){{}}}})();</script>
<link rel="stylesheet" href="assets/vendor/katex/katex.min.css">
<link rel="stylesheet" href="styles.css">
</head>
<body>
<span id="top-of-page"></span>
<a class="skip-link" href="#main">Skip to lesson</a>
<header class="site-header">
  <button type="button" class="icon-btn menu-btn" aria-label="Open chapter menu" aria-expanded="false" aria-controls="sidebar">{ICON_MENU}</button>
  <a class="brand" href="#top-of-page" aria-label="{SITE_TITLE}: back to the top">
    <picture class="brand-logo"><source media="(max-width: 720px)" srcset="assets/aisg-emblem.png" width="128" height="128"><img src="assets/aisg-logo.webp" alt="AI Singapore" width="2048" height="385"></picture>
    <span class="brand-text"><span class="brand-title"><span class="bt-full">{SITE_TITLE}</span><span class="bt-short">{SITE_TITLE_SHORT}</span></span><span class="brand-credit">{SITE_CREDIT}</span></span>
  </a>
  <nav class="quick-links" aria-label="Quick links">{''.join(quick)}</nav>
  <a class="groups-link" href="{GROUPS_URL}#groups" target="_blank" rel="noopener" aria-label="Groups and timings: your team, use case and time slots (opens in a new tab)">{ICON_GROUPS}<span class="gl-full">Groups and timings</span><span class="gl-short">Groups</span></a>
  <button type="button" class="search-trigger" aria-label="Search this section">{ICON_SEARCH}<span class="search-label">Search this section</span><kbd>Ctrl K</kbd></button>
  <button type="button" class="icon-btn theme-btn" aria-label="Switch to light theme">{ICON_MOON}{ICON_SUN}</button>
</header>
<div class="subject-tabs" role="tablist" aria-label="Reading sections">{''.join(tabs)}</div>
<div class="reading-progress" aria-hidden="true"></div>
<aside class="sidebar" id="sidebar" aria-label="Chapters">{''.join(sides)}</aside>
<div class="drawer-backdrop" aria-hidden="true"></div>
<div class="reading-shell">
<main id="main" class="article" tabindex="-1">
{body_html}
</main>
</div>
<dialog class="search-dialog" aria-labelledby="search-title">
  <div class="dialog-head"><h2 id="search-title">Search <span class="search-scope"></span></h2>
  <button type="button" class="icon-btn dialog-close" aria-label="Close search">{ICON_CLOSE}</button></div>
  <div class="search-body">
    <label class="visually-hidden" for="search-input">Search this section's notes</label>
    <input id="search-input" class="search-input" type="search" placeholder="Search this section’s notes, e.g. evidence log" autocomplete="off">
    <ul class="search-results" aria-live="polite"></ul>
  </div>
</dialog>
<dialog class="viewer-dialog" aria-labelledby="viewer-title">
  <div class="dialog-head"><h2 id="viewer-title" class="viewer-title">Diagram</h2>
  <button type="button" class="icon-btn dialog-close" aria-label="Close diagram">{ICON_CLOSE}</button></div>
  <p class="viewer-hint">Scroll sideways to see the whole diagram.</p>
  <div class="viewer-body" tabindex="0" role="region" aria-label="Enlarged diagram"></div>
</dialog>
<script type="application/json" id="site-config">{json.dumps(config, ensure_ascii=False)}</script>
{''.join(quiz_scripts)}
<script src="assets/vendor/katex/katex.min.js"></script>
<script src="assets/vendor/katex/contrib/auto-render.min.js"></script>
<script src="assets/vendor/mermaid/mermaid.min.js"></script>
<script src="app.js"></script>
</body>
</html>
"""
    # GROUPS_URL is exempt, so the link to the groups and timings page can appear; its link text
    # never names the host, and any other mention still stops the build.
    bad = FORBIDDEN.findall(page.replace("assets/vendor", "").replace(GROUPS_URL, ""))
    if bad:
        sys.exit(f"Forbidden terms found in page: {sorted(set(bad))}")
    (HERE / "index.html").write_text(page, encoding="utf-8")
    total = sum(len(v) for v in book_sections.values())
    print(f"Built index.html: {len(BOOKS)} sections, {total} chapters, {len(page):,} bytes")


if __name__ == "__main__":
    build()
