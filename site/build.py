"""Build the Clean Air static site from the research files.

Run:  python3 site/build.py            -> writes site/dist/
Needs: Python 3.10+, jinja2, markdown (see site/requirements.txt), PyYAML.

Every page is generated from /research (Markdown, CSV and site-content). The templates hold
layout and interface labels only; no findings are written here. Change a rating in
research/data/*.csv and rebuild, and the site changes with it.
"""
import csv, html, json, os, re, shutil
from collections import OrderedDict
import markdown, yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.environ.get("CLEAN_AIR_RESEARCH", os.path.join(ROOT, "research"))
DATA = os.path.join(RES, "data")
DIST = os.environ.get("CLEAN_AIR_DIST", os.path.join(HERE, "dist"))
CUTOFF = "22 November 2026"
CUTOFF_ISO = "2026-11-22"
import subprocess, sys
sys.path.insert(0, HERE)
from csvsafe import safe_csv_text
from mdmirror import html_to_markdown
SITE_CFG = json.load(open(os.path.join(HERE, "site.json"), encoding="utf-8"))
BASE_URL = os.environ.get("CLEAN_AIR_BASE_URL", SITE_CFG["base_url"]).rstrip("/") + "/"
def _built():
    """Build date = date of the last commit touching research/ or site/ (deterministic); falls back to today."""
    try:
        d = subprocess.check_output(["git", "-C", ROOT, "log", "-1", "--format=%cs", "--", "research", "site"], text=True).strip()
        if d: return d
    except Exception:
        pass
    import datetime; return datetime.date.today().isoformat()
BUILT = os.environ.get("CLEAN_AIR_BUILT", _built())

env = Environment(loader=FileSystemLoader(os.path.join(HERE, "templates")),
                  autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)

# ---------- data ----------
def load(name):
    return list(csv.DictReader(open(os.path.join(DATA, name), encoding="utf-8")))

def front(path):
    t = open(path, encoding="utf-8").read()
    m = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", t, re.S)
    return (yaml.safe_load(m.group(1)), m.group(2)) if m else ({}, t)

claims = OrderedDict((r["claim_id"], r) for r in load("claims.csv"))
sources = OrderedDict((r["source_id"], r) for r in load("sources.csv"))
verif = {r["claim_id"]: r for r in load("verification.csv")}
checks = {r["source_id"]: r for r in load("source-checks.csv")}
settings = load("settings.csv")
groups = load("community-impacts.csv")
orgs = load("organisations.csv")
ints = load("interventions.csv")
emap = load("evidence-map.csv")
gaps = load("evidence-gaps.csv")
econ = load("economic-estimates.csv")
paths = load("pathways.csv")
portfolios = load("portfolios.csv")
S_BY = {s["setting_id"]: s for s in settings}
I_BY = {i["int_id"]: i for i in ints}
G_BY = {g["group_id"]: g for g in groups}
sections = json.load(open(os.path.join(RES, "site-content", "sections.json"), encoding="utf-8"))
def load_opt(name):
    return load(name) if os.path.exists(os.path.join(DATA, name)) else []
countries = load_opt("countries.csv")
programmes = load_opt("programmes.csv")
funders = load_opt("funders.csv")
glossary = load_opt("glossary.csv")
dpaths = load_opt("decision-pathways.csv")
atlas_projects = load_opt("projects.csv")
atlas_roles = load_opt("organisation-project-roles.csv")
atlas_flows = load_opt("funding-flows.csv")
atlas_cands = load_opt("org-candidates.csv")
C_BY = {c["country_id"]: c for c in countries}
passages = {r["claim_id"]: r for r in load_opt("claim-passages.csv")}
corrections = load_opt("corrections.csv")
changelog = load_opt("changelog.csv")
PROVENANCE = {"primary-study": "primary data or research study", "evaluation": "evaluation study", "legal-instrument": "regulator or official programme",
              "official-document": "regulator or official programme", "official-dataset": "regulator or official programme (data)",
              "organisational-report": "organisation or funder report (self-reported)", "programme-description": "organisation or funder report (self-reported)",
              "journalism": "media account", "modelled-estimate": "modelled estimate", "community-research": "community research",
              "derived": "site inference (derived from other claims)", "testimony": "testimony or court record", "reference": "reference work"}
STATE_LABEL = {"passage_found": "Supporting passage located", "needs_manual_review": "Passage not yet re-located; an earlier reading said supported",
               "source_accessible_passage_not_found": "Source read; supporting passage not found", "not_accessible": "Source could not be checked automatically"}
CORR_BY_CLAIM = {}
for r in corrections: CORR_BY_CLAIM.setdefault(r["record_id"], []).append(r)
for cid, c in claims.items():
    c["_withdrawn"] = c["status"] == "withdrawn"
    c["_state"] = "withdrawn" if c["_withdrawn"] else passages.get(cid, {}).get("verification_state", "needs_manual_review")
    c["_state_label"] = "Withdrawn (see corrections)" if c["_withdrawn"] else STATE_LABEL[c["_state"]]
    c["_provenance"] = PROVENANCE.get(c["evidence_type"], c["evidence_type"])
    c["_excerpt"] = passages.get(cid, {}).get("locator_excerpt", "")
    c["_corrections"] = CORR_BY_CLAIM.get(cid, [])
P_BY = {p["programme_id"]: p for p in programmes}
F_BY = {f["funder_id"]: f for f in funders}
GAP_BY = {g["gap_id"]: g for g in gaps}
DP_BY = {d["pathway_id"]: d for d in dpaths}
ARROW = {"Strong": "well established", "Moderate": "supported but context dependent",
         "Limited/mixed": "plausible / needs testing", "No adequate evidence found": "not yet established in this setting"}
reports = {}
for f in sorted(os.listdir(os.path.join(RES, "report"))):
    fm, body = front(os.path.join(RES, "report", f))
    reports[fm["id"]] = (fm, body)

NAV = [("crisis", "crisis/index.html"), ("people", "people/index.html"), ("places", "places/index.html"),
       ("what-works", "what-works/index.html"), ("organisations", "organisations/index.html"),
       ("evidence", "evidence/index.html"), ("signals", "signals/index.html")]

# ---------- helpers ----------
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

PLACEHOLDERS = {"—", "Not applicable", "Not recorded", "None recorded", "Not ranked"}

def cite_html(cid, rel):
    c = claims.get(cid)
    if not c:
        return f"[{cid}]"
    srcs = ", ".join(sources[s]["publisher"] or sources[s]["author_org"] for s in c["source_ids"].split(";") if s in sources)
    tip = (c["claim"][:180] + ("…" if len(c["claim"]) > 180 else "")) + f" (source: {srcs})"
    if c["status"] == "withdrawn":
        return (f'<a class="cite" href="{rel}evidence/claims.html#{cid}" title="Withdrawn claim: see corrections" '
                f'aria-label="Evidence {cid} (withdrawn)">{cid} withdrawn</a>')
    return (f'<a class="cite" href="{rel}evidence/claims.html#{cid}" title="{html.escape(tip, quote=True)}" '
            f'aria-label="Evidence {cid}">{cid}</a>')

def cites(text, rel):
    return re.sub(r"\[(C\d{3})\]", lambda m: cite_html(m.group(1), rel), text)

def claim_links(ids, rel):
    ids = [i for i in (ids or "").split(";") if i and i not in PLACEHOLDERS]
    return " ".join(cite_html(i, rel) for i in ids)

MD = markdown.Markdown(extensions=["tables", "sane_lists", "toc"], extension_configs={"toc": {"permalink": False}})

def md(text, rel, shift=0):
    MD.reset()
    out = MD.convert(cites(text, rel))
    if shift:
        def bump(m):
            n = min(int(m.group(2)) + shift, 6)
            return f"<{m.group(1)}h{n}"
        out = re.sub(r"<(/?)h([1-6])", bump, out)
    out = re.sub(r"<table>", '<table class="data">', out)
    # link file references in prose to their published equivalents
    out = re.sub(r"<code>data/([a-z0-9\-]+)\.csv</code>",
                 lambda m: f'<a href="{rel}downloads/data/{m.group(1)}.csv"><code>{m.group(1)}.csv</code></a>', out)
    out = out.replace("<code>VERIFICATION.md</code>", f'<a href="{rel}evidence/verification.html">verification record</a>')
    return out

def md_inline(text, rel):
    MD.reset()
    h = MD.convert(cites(text or "", rel))
    return re.sub(r"^<p>(.*)</p>$", r"\1", h.strip(), flags=re.S)

from bs4 import BeautifulSoup, NavigableString
NO_AUTOLINK = {"association", "exposure", "dose", "board-approval", "modelled-estimate", "causal-evidence"}  # common words: glossary page only
GLOSS = sorted([g for g in glossary if g["slug"] not in NO_AUTOLINK], key=lambda g: -len(g["term"]))
def glossify(html_text, rel):
    """Link the first use of each glossary term on a page ("Explain that")."""
    if not GLOSS: return html_text
    soup = BeautifulSoup(html_text, "html.parser"); used = set()
    skip = ["a", "code", "h1", "h2", "h3", "h4", "summary", "th", "caption", "script", "style", "title", "button", "label", "option"]
    queue = [n for n in soup.find_all(string=True) if not n.find_parent(skip)]
    while queue:
        node = queue.pop(0); text = str(node); best = None
        for g in GLOSS:
            if g["slug"] in used: continue
            label = g["term"].split(" (")[0]
            flags = 0 if sum(ch.isupper() for ch in label) >= 2 else re.I
            m = re.search(r"(?<![\w-])" + re.escape(label) + r"(?![\w-])", text, flags)
            if m and (best is None or m.start() < best[0].start()): best = (m, g)
        if not best: continue
        m, g = best; used.add(g["slug"])
        link = soup.new_tag("a", href=f"{rel}crisis/glossary.html#{g['slug']}")
        link["class"] = "term"; link["title"] = g["plain"]; link.string = m.group(0)
        before, after = soup.new_string(text[:m.start()]), soup.new_string(text[m.end():])
        node.replace_with(before); before.insert_after(link); link.insert_after(after)
        queue.insert(0, after)
    return str(soup)
def rating_class(v):
    v = (v or "").lower()
    if "limited effect" in v or "no meaningful effect" in v or "of no effect" in v: return "negative"
    if v.startswith("strong"): return "strong"
    if v.startswith("moderate"): return "moderate"
    if v.startswith("limited"): return "limited"
    if v.startswith("no adequate"): return "none"
    return ""

def badge(v):
    if not v or v in PLACEHOLDERS: return f'<span class="muted">{html.escape(v)}</span>' if v else ""
    return f'<span class="badge {rating_class(v)}">{html.escape(v)}</span>'

# Display labels for recommendation codes (owner decision O-V2, 23 December 2026). The code stays in the data,
# filters and exports; only the words shown to readers change. Class A keeps its label until the owner decides.
REC_LABEL = {"Fund now": "Ready to support", "Test first": "Further testing needed"}


def rec_label(v):
    return REC_LABEL.get(v, v)


def rec_badge(v):
    return f'<span class="badge {slug(v)}">{html.escape(rec_label(v))}</span>' if v else ""

DOC_REVIEWS = len({r["record_id"] for r in csv.DictReader(open(os.path.join(RES, "data", "documented-reviews.csv"), encoding="utf-8")) if r.get("record_type") == "claim"})
env.globals.update(DOC_REVIEWS=DOC_REVIEWS)
env.globals.update(BASE_URL=BASE_URL, BUILT=BUILT, ARROW=ARROW, badge=badge, rec_badge=rec_badge, rec_label=rec_label, CUTOFF=CUTOFF, CUTOFF_ISO=CUTOFF_ISO, sections=sections, NAV=NAV)
env.filters["md"] = lambda t, rel: md_inline(t, rel)
env.filters["claims"] = lambda ids, rel: claim_links(ids, rel)
env.filters["slug"] = slug
# Country x theme sections (site/build_themes.py renders their pages; loaded here so country pages can link to them)
_thr = os.path.join(RES, "themes", "themes.yml")
TH_REG = yaml.safe_load(open(_thr, encoding="utf-8")) if os.path.exists(_thr) else {"countries": {}, "themes": {}}
THEMES = []
for _c in TH_REG["countries"]:
    for _t in TH_REG["themes"]:
        _d = os.path.join(RES, "themes", _c, _t)
        if os.path.exists(os.path.join(_d, "edition.yml")):
            _e = yaml.safe_load(open(os.path.join(_d, "edition.yml"), encoding="utf-8"))
            _e.update(_dir=_d, _prose=os.path.join(RES, "site-content", "themes", _c, _t), _theme=TH_REG["themes"][_t], _nav=TH_REG["themes"][_t]["pages"])
            _e["answer"] = front(os.path.join(_e["_prose"], "index.md"))[0].get("answer", "")
            THEMES.append(_e)
TH_BY_COUNTRY = OrderedDict((c, [e for e in THEMES if e["country"] == c]) for c in TH_REG["countries"])
# Entry to a market test on the Places page (OW-02): an edition with market_test, market_test_links and an overview_entry
MT_ENTRIES = []
for _e in THEMES:
    if _e.get("market_test") and _e.get("market_test_links"):
        _m = yaml.safe_load(open(os.path.join(_e["_dir"], _e["market_test"]), encoding="utf-8"))
        if _m.get("overview_entry"):
            MT_ENTRIES.append(dict(_m["overview_entry"], href=f"{_e['country']}/{_e['theme']}/markets.html#{_m['anchor']}"))
TH_DOSSIER = {c: ("places/index.html" if c == "india" else f"places/{c}.html") for c in TH_REG["countries"]}   # India's evidence sits under Places and its settings pages
env.globals.update(THEMES=THEMES, TH_REG=TH_REG, TH_BY_COUNTRY=TH_BY_COUNTRY, TH_DOSSIER=TH_DOSSIER)
exec(open(os.path.join(HERE, "signals_data.py"), encoding="utf-8").read())   # Latest Signals records for contextual lists (discovery only)

def toc_for(html_text):
    items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', html_text)
    return items

pages = []
page_meta = {}
def render(path, template, title, description, section=None, crumbs=None, **ctx):
    depth = path.count("/")
    rel = "../" * depth
    out = env.get_template(template).render(rel=rel, path=path, title=title, description=description,
                                            section=section, crumbs=crumbs or [], **ctx)
    if ctx.get("glossify", True) and "<main" in out:
        # Split after the whole opening tag, so the parser never sees a partial tag (it used to escape its ">").
        a, rest = out.split("<main", 1); tag, rest = rest.split(">", 1); mid, b = rest.split("</main>", 1)
        out = a + "<main" + tag + ">" + glossify(mid, rel) + "</main>" + b
    elif ctx.get("glossify_within") and "<main" in out:          # one region only (the glossary's worked comparisons)
        a, rest = out.split("<main", 1); tag, rest = rest.split(">", 1); mid, b = rest.split("</main>", 1)
        soup = BeautifulSoup(mid, "html.parser"); region = soup.find(id=ctx["glossify_within"])
        if region is not None:
            region.replace_with(BeautifulSoup(glossify(str(region), rel), "html.parser"))
            out = a + "<main" + tag + ">" + str(soup) + "</main>" + b
    full = os.path.join(DIST, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(out)
    pages.append(path)
    page_meta[path] = {"title": title, "description": re.sub(r"<[^>]+>", "", description or ""), "section": section}

def report_html(rid, rel, shift=1):
    fm, body = reports[rid]
    return fm, md(body, rel, shift)

# ---------- build ----------
if os.path.exists(DIST): shutil.rmtree(DIST)
shutil.copytree(os.path.join(HERE, "static"), DIST)
# Serve compact CSS: drop comments and spare whitespace (the readable source stays in site/static/css).
for _cf in os.listdir(os.path.join(DIST, "css")):
    if _cf.endswith(".css"):
        _cp = os.path.join(DIST, "css", _cf); _c = open(_cp, encoding="utf-8").read()
        _c = re.sub(r"/\*.*?\*/", "", _c, flags=re.S); _c = re.sub(r"\s+", " ", _c)
        _c = re.sub(r"\s*([{};,>])\s*", r"\1", _c).replace(";}", "}")
        open(_cp, "w", encoding="utf-8").write(_c.strip() + "\n")
# Serve compact site.js: drop whole-line block comments and indentation only (no other rewriting; source stays readable).
_jp = os.path.join(DIST, "js", "site.js"); _j = open(_jp, encoding="utf-8").read()
_j = re.sub(r"(?ms)^[ \t]*/\*.*?\*/[ \t]*\n", "", _j); _j = re.sub(r"(?m)^[ \t]+", "", _j)
open(_jp, "w", encoding="utf-8").write(_j)

# downloads
dl = os.path.join(DIST, "downloads"); os.makedirs(os.path.join(dl, "data"), exist_ok=True)
for f in sorted(os.listdir(DATA)):
    if f.endswith(".csv"):  # escaped copy: formula-injection guard (site/csvsafe.py); canonical file untouched
        open(os.path.join(dl, "data", f), "w", encoding="utf-8").write(safe_csv_text(open(os.path.join(DATA, f), encoding="utf-8").read()))
exports = []
ex_dir = os.path.join(RES, "exports")
for f in sorted(os.listdir(ex_dir)):
    if f.endswith(".pdf") or f.endswith(".md"):
        shutil.copy(os.path.join(ex_dir, f), os.path.join(dl, f)); exports.append(f)
# errata for dated exports (research/exports/errata.yml): shown beside each link; the dated files stay unchanged
_err_path = os.path.join(ex_dir, "errata.yml")
_err = yaml.safe_load(open(_err_path, encoding="utf-8")) if os.path.exists(_err_path) else {}
ERRATA = {e["file"]: dict(e, note=e.get("note") or _err.get("note", "")) for e in (_err or {}).get("errata") or [] if e.get("file") in exports}
env.globals.update(ERRATA=ERRATA)

# home
hfm, hbody = front(os.path.join(RES, "site-content", "home.md"))
prio_groups = [g for g in groups if g.get("priority_rank")]
mfm, _ = front(os.path.join(RES, "site-content", "home-modules.md"))
TRUST = {"claims": sum(1 for c in claims.values() if c.get("status") != "withdrawn"), "sources": len(sources), "ints": len(ints),
         "rec": [(REC_LABEL.get(k, k), sum(1 for i in ints if i["recommendation"] == k)) for k in ("Fund now", "Test first", "Not recommended")],
         "gaps": len(gaps), "corrections": len(corrections), "editions": len(THEMES)}
# Regional exposure map (home page): one comparable series, AQLI 2023. Every number must appear in its cited claim, or the build stops.
EXPO = []
for _r in csv.DictReader(open(os.path.join(RES, "data", "exposure-map.csv"), encoding="utf-8")):
    for _v, _c in ((_r["pm25"], _r["pm25_claim"]), (_r["life_years"], _r["life_claim"])):
        _txt = claims[_c]["claim"]
        if claims[_c].get("status") == "withdrawn" or not re.search(r"(?<![\d.])" + re.escape(_v) + r"(?![\d])", _txt):
            raise SystemExit(f"exposure-map.csv: {_r['country']} value {_v} is not in claim {_c}")
    _lon, _lat, _yrs = float(_r["lon"]), float(_r["lat"]), float(_r["life_years"])
    EXPO.append(dict(_r, x=round((_lon - 60) / 70 * 960, 1), y=round((44 - _lat) / 56 * 520, 1), r=round(17 * _yrs ** 0.5, 1),
                     pct=round(100 * _yrs / 5.5, 1)))
EXPO.sort(key=lambda e: -float(e["life_years"]))
_EMAX = max(float(e["life_years"]) for e in EXPO)
for e in EXPO: e["pct"] = round(100 * float(e["life_years"]) / _EMAX, 1)
env.globals.update(EXPO=EXPO, EXPO_BY={e["country"].lower(): e for e in EXPO})
render("index.html", "home.html", "Clean Air", hfm["lede"], None, home=hfm, mods=mfm, I_BY=I_BY, GAP_BY=GAP_BY,
       body_html=md(hbody, "", 0), prio_groups=prio_groups, TH_REG=TH_REG, TH_BY_COUNTRY=TH_BY_COUNTRY, TRUST=TRUST, EXPO=EXPO)
render("search.html", "search.html", "Search", "Search every page, claim, place and organisation on Clean Air.", None, glossify=False)

# section pages built from report sections
def section_page(key, extra_template=None, **ctx):
    sec = sections[key]; rel = "../"
    arts = []
    for rid in sec["report"]:
        fm, h = report_html(rid, rel, 1)
        arts.append({"fm": fm, "html": h, "toc": toc_for(re.sub(r"<h3", "<h2", h))})
    render(f"{key}/index.html", extra_template or "section.html", sec["label"], sec["intro"], key,
           [("Clean Air", "index.html")], sec=sec, articles=arts, **ctx)

section_page("crisis")
section_page("people", "people.html", groups=groups)
section_page("places", "places.html", settings=settings, mt_entries=MT_ENTRIES)
section_page("what-works", "works.html", ints=ints)
section_page("support", "support.html", portfolios=portfolios, I_BY=I_BY, exports=exports)

# group pages
for g in groups:
    rs = [S_BY[s] for s in g["related_settings"].split(";") if s in S_BY]
    ri = [I_BY[i] for i in g["related_interventions"].split(";") if i in I_BY]
    render(f"people/{g['group_id']}.html", "group.html", g["group"],
           f"Exposure, impacts and protection for {g['group'].lower()}.", "people",
           [("Clean Air", "index.html"), ("People and livelihoods", "people/index.html")], g=g, rsettings=rs, rints=ri)

# setting pages
for s in settings:
    rg = [g for g in groups if s["setting_id"] in g["related_settings"].split(";")]
    render(f"places/{s['setting_id']}.html", "setting.html", s["name"], s["why_chosen"][:160], "places",
           [("Clean Air", "index.html"), ("Places", "places/index.html")], s=s, rgroups=rg)

# decision connections (research/decisions/decisions.yml): explicit editorial selections resolved from the registers.
# A decision renders only on the pages it names; a held decision (any rule failure) renders nowhere.
sys.path.insert(0, os.path.join(RES, "analysis"))
import decisions as _decisions
DECISIONS, DECISION_ERRORS = _decisions.load(RES, CUTOFF_ISO)
DEC_PUB = [d for d in DECISIONS if d["_published"]]
DEC_BY_INT = {d["intervention_id"]: d for d in DEC_PUB}
DEC_BY_GAP = {g: d for d in DEC_PUB for g in d.get("gap_ids") or []}
DEC_BY_LEVER = {d["lever_id"]: d for d in DEC_PUB}
env.globals.update(DEC_BY_INT=DEC_BY_INT, DEC_BY_GAP=DEC_BY_GAP, DEC_BY_LEVER=DEC_BY_LEVER, SOURCES_BY=sources, PROVENANCE=PROVENANCE)

# intervention pages
for i in ints:
    rg = [g for g in groups if i["int_id"] in g["related_interventions"].split(";")]
    rp = [p for p in portfolios if i["int_id"] in p["intervention_ids"].split(";")]
    em = [e for e in emap if set(e["claim_ids"].split(";")) & set(i["claim_ids"].split(";")) and e["kind"] == "intervention"]
    render(f"what-works/{i['int_id']}.html", "intervention.html", i["intervention"], i["what_it_does"][:160], "what-works",
           [("Clean Air", "index.html"), ("What works", "what-works/index.html")], i=i, rgroups=rg, rports=rp, emap=em)

# portfolio pages
for p in portfolios:
    pi = [I_BY[x] for x in p["intervention_ids"].split(";") if x in I_BY]
    render(f"support/{p['portfolio_id'].lower()}.html", "portfolio.html", p["name"], p["problem_and_population"][:160], "support",
           [("Clean Air", "index.html"), ("Where support could make a difference", "support/index.html")], p=p, pints=pi)

# decision brief and downloads
bfm, bbody = front(os.path.join(RES, "decision-brief.md"))
render("support/brief.html", "brief.html", "Decision brief", bfm.get("summary", ""), "support",
       [("Clean Air", "index.html"), ("Where support could make a difference", "support/index.html")],
       body_html=md(bbody, "../", 0), exports=exports)
render("support/downloads.html", "downloads.html", "Downloads", "Report, decision brief and every data table.", "support",
       [("Clean Air", "index.html"), ("Where support could make a difference", "support/index.html")],
       exports=exports, tables=sorted(f for f in os.listdir(DATA) if f.endswith(".csv")))

# evidence pages
ev_crumbs = [("Clean Air", "index.html"), ("Evidence", "evidence/index.html")]
section_page("evidence", "evidence.html")
render("evidence/claims.html", "claims.html", "Claim register", "Every factual claim, its sources and its verification status.",
       "evidence", ev_crumbs, claims=claims.values(), sources=sources, verif=verif)
render("evidence/sources.html", "sources.html", "Source register", "Every source with its URL, dates, type and access status.",
       "evidence", ev_crumbs, sources=sources.values(), checks=checks, claims=claims)
render("evidence/map.html", "map.html", "Evidence map", "Confidence that problems exist and that responses work, rated separately.",
       "evidence", ev_crumbs, emap=emap)
render("evidence/gaps.html", "gaps.html", "Evidence gaps", "Questions where an answer would change a funding decision.",
       "evidence", ev_crumbs, gaps=gaps)
render("evidence/economics.html", "economics.html", "Economic estimates", "Every economic figure with its population, method and limits.",
       "evidence", ev_crumbs, econ=econ)
render("evidence/pathways.html", "pathways.html", "Consequence pathways", "Each link from exposure to hardship, rated separately.",
       "evidence", ev_crumbs, paths=paths)
vfm, vbody = front(os.path.join(RES, "VERIFICATION.md"))
render("evidence/verification.html", "simple.html", "Verification record", "How every source and claim was re-checked.",
       "evidence", ev_crumbs, body_html=md(re.sub(r"\A# .*\n", "", vbody), "../", 0))
render("404.html", "simple.html", "Page not found", "Page not found.", None, [],
       body_html='<p>This page does not exist. Try the <a href="index.html">home page</a>.</p>')


# ---------- expansion pages ----------
def site_md(path):
    fm, body = front(os.path.join(RES, "site-content", path)); return fm, body
def fmt_amount(p):
    if not p["amount"]: return "Not published" if p["amount_type"] else "Not established"
    n = float(p["amount"]); cur = p["currency"]
    txt = f"{cur} {n/1e9:,.2f} billion" if n >= 1e9 else (f"{cur} {n/1e6:,.2f} million" if n >= 1e6 else f"{cur} {n:,.0f}")
    return f"{txt} ({p['amount_type']})"
env.globals.update(fmt_amount=fmt_amount, C_BY=C_BY, P_BY=P_BY, F_BY=F_BY, I_BY=I_BY, G_BY=G_BY, S_BY=S_BY, GAP_BY=GAP_BY, DP_BY=DP_BY)
home_c = [("Clean Air", "index.html")]
# Start here, glossary
sfm, sbody = site_md("start.md")
render("start/index.html", "simple.html", sfm["title"], sfm["summary"], None, home_c, body_html=md(sbody, "../", 0))
# term classification (research/taxonomy/taxonomy.yml): glossary terms and decision record types on one page.
# Inverse links come only from published decisions' validated bindings; a held decision leaves no trace here.
import taxonomy as _taxonomy
TAXONOMY = _taxonomy.load(RES, DECISIONS)
TAXONOMY["roles"] = _taxonomy.ROLE
TAXONOMY["group_label"] = {g["id"]: g["label"] for g in TAXONOMY["groups"]}
for _e in TAXONOMY["entries"]:
    _e["search"] = " ".join([_e["label"]] + _e["aliases"]).lower()
_letters = {}
for _e in TAXONOMY["entries"]:
    if _e["visibility"] == "public": _letters.setdefault(_e["label"][0].upper() if _e["label"][0].isalpha() else "#", _e["anchor"])
_QUALS = {q["id"]: q for q in (yaml.safe_load(open(os.path.join(RES, "decisions", "vocabulary.yml"), encoding="utf-8")) or {}).get("qualifiers") or []}
env.filters["lower_first"] = lambda s: (s[:1].lower() + s[1:]) if s else s
render("crisis/glossary.html", "glossary.html", "Glossary", "Plain-language meanings of the terms used on this site, the kinds of record a decision can cite, and worked comparisons of what each record can show.", "crisis",
       home_c + [(sections["crisis"]["label"], "crisis/index.html")], T=TAXONOMY, LETTERS=sorted(_letters.items(), key=lambda x: (x[0] == "#", x[0])),
       QUALIFIERS=_QUALS, glossify=False, glossify_within="comparisons-region")
# journeys
for story in sorted(os.listdir(os.path.join(RES, "site-content", "stories"))):
    fm, body = site_md(os.path.join("stories", story))
    out = "people/journey-street-vendor.html" if fm["id"] == "journey-street-vendor" else "support/journey-funder.html"
    sec = fm["section"]; crumbs = home_c + [(sections[sec]["label"], f"{sec}/index.html")]
    render(out, "story.html", fm["title"], fm["answer"], sec, crumbs, st=fm, body_html=md(body, "../", 0))
# countries and regions
active = [c for c in countries if c["coverage_status"] != "research queue"]
for c in active:
    if c["country_id"] == "india": continue
    progs = [P_BY[x] for x in c["programme_ids"].split(";") if x in P_BY]
    rel_s = [S_BY[x] for x in c["related_settings"].split(";") if x in S_BY]
    rel_i = sorted({i for p in progs for i in p["intervention_ids"].split(";") if i in I_BY})
    render(f"places/{c['country_id']}.html", "country.html", c["name"], c["takeaway"], "places",
           home_c + [("Places", "places/index.html")], c=c, progs=progs, rsettings=rel_s, rints=[I_BY[i] for i in rel_i])
for region, slug_ in [("South Asia", "south-asia"), ("Southeast Asia", "southeast-asia")]:
    rc = [c for c in countries if c["region"] == region]
    render(f"places/{slug_}.html", "region.html", region, f"{region}: country dossiers and what is still in the research queue.", "places",
           home_c + [("Places", "places/index.html")], region=region, rcountries=rc, claims=claims)
render("places/compare.html", "compare_places.html", "Comparing countries fairly", "Comparable indicators only: one source, one method, one year.", "places",
       home_c + [("Places", "places/index.html")], cs=active)
# what works: compare and not-a-solution
ww_c = home_c + [("What works", "what-works/index.html")]
render("what-works/compare.html", "compare.html", "Compare interventions", "Compare up to three interventions side by side, without a single score.", "what-works", ww_c, ints=ints)
render("what-works/not-a-solution.html", "not_solution.html", "What not to mistake for a solution", "Popular measures that the evidence does not support as air-quality investments, and why.", "what-works", ww_c,
       nots=[i for i in ints if i["recommendation"] == "Not recommended"])
# decision pathways
sp_c = home_c + [("Where support could make a difference", "support/index.html")]
render("support/pathways/index.html", "pathways_index.html", "For funders and decision-makers", "Six decision pathways, from protecting people now to building investable systems.", "support", sp_c, dps=dpaths)
for d in dpaths:
    render(f"support/pathways/{d['pathway_id'].lower()}.html", "pathway.html", d["name"], d["plain_question"], "support",
           sp_c + [("Pathways", "support/pathways/index.html")], d=d,
           dprogs=[P_BY[x] for x in d["example_programme_ids"].split(";") if x in P_BY],
           dints=[I_BY[x] for x in d["related_intervention_ids"].split(";") if x in I_BY])
# footer pages
for pg in sorted(os.listdir(os.path.join(RES, "site-content", "pages"))):
    if pg == "corrections.md": continue  # rendered with the corrections register below
    fm, body = site_md(os.path.join("pages", pg))
    render(f"about/{pg.replace('.md', '.html')}", "simple.html", fm["title"], fm["summary"], None, home_c, body_html=md(body, "../", 0))

# ---------- organisations atlas ----------
O_BY = {o["org_id"]: o for o in orgs}
J_BY = {j["project_id"]: j for j in atlas_projects}
CAT_LABEL = {"community": "Community, worker or parents' group", "ngo": "NGO", "research": "Research or data organisation",
             "public": "Public body", "funder": "Funder", "multilateral": "Multilateral or UN body", "private": "Company or social enterprise",
             "network": "Network or coalition"}
SYS_LABEL = {s["key"]: s["label"] for s in front(os.path.join(RES, "site-content", "org-atlas.md"))[0]["system"]}
SYS_LABEL.update({"protect-income": "Health and livelihood consequences"})
EXTRA_C = {"global": "Global", "regional": "Regional", "maldives": "Maldives", "timor-leste": "Timor-Leste"}
def cname(cid): return C_BY[cid]["name"] if cid in C_BY else EXTRA_C.get(cid, cid)
def split(v): return [x.strip() for x in (v or "").split(";") if x.strip()]
def proj_ref(pid, rel):
    if pid in J_BY:
        j = J_BY[pid]; return {"id": pid, "title": j["title"], "url": f"{rel}organisations/projects/{pid.lower()}.html", "status": j["status"],
                               "country": j["country"], "dates": "–".join(x for x in [j["start_date"], j["end_date"]] if x), "kind": "Activity record"}
    if pid in P_BY:
        p = P_BY[pid]; return {"id": pid, "title": p["title"], "url": f"{rel}organisations/funding/{pid.lower()}.html", "status": p["operational_stage"],
                               "country": p["country"], "dates": p["nominal_year"], "kind": "Funding record"}
    return None
def ev_bucket(o):
    sc = (o.get("source_class") or "").lower()
    if "independent" in sc: return "independent"
    if "official" in sc: return "official"
    if "company" in sc: return "company-reported"
    if "funder" in sc: return "funder-reported"
    if "journalism" in sc or "media" in sc or "court" in sc: return "journalism"
    return "organisation-reported"
EV_LABEL = {"independent": "Includes an independent test or evaluation", "official": "Official record", "funder-reported": "Funder's record",
            "organisation-reported": "Organisation's own account", "company-reported": "Company's own account", "journalism": "News reporting"}
def status_bucket(s):
    s = (s or "").lower()
    if s.startswith("historical") or "completed" in s or "report published" in s: return "historical"
    if s.startswith("announced") or "approved" in s: return "announced"
    return "active"
STATUS_LABEL = {"active": "Active when last checked", "historical": "Historical or completed", "announced": "Announced or approved"}
R_BY_ORG, R_BY_PROJ = {}, {}
for r in atlas_roles:
    R_BY_ORG.setdefault(r["organisation_id"], []).append(r); R_BY_PROJ.setdefault(r["project_id"], []).append(r)
FL_BY_ORG = {}
for f in atlas_flows:
    for k in ("funder_organisation_id", "recipient_organisation_id"):
        if f[k]: FL_BY_ORG.setdefault(f[k], []).append(f)
for o in orgs:
    o["_countries"] = split(o.get("countries_active")) or ["india"]
    o["_ev"] = ev_bucket(o); o["_status"] = status_bucket(o.get("record_status") or o.get("status_at_cutoff"))
    o["_funding"] = "funder" if o["category"] in ("funder", "multilateral") or any(f["funder_organisation_id"] == o["org_id"] for f in FL_BY_ORG.get(o["org_id"], [])) \
        else ("funded" if FL_BY_ORG.get(o["org_id"]) else "not found")
    o["_domains"] = split(o.get("domains")); o["_fns"] = split(o.get("functions").replace(",", ";"))
    o["_sys"] = split(o.get("system_roles"))
    o["_search"] = " ".join([o["organisation"], o.get("aliases", ""), o.get("places", ""), o.get("summary", ""), o.get("primary_type", ""),
                             " ".join(cname(c) for c in o["_countries"])]).lower()
    o["_claims"] = [claims[c] for c in split(o.get("claim_ids")) if c in claims]
    sids = split(o["source_ids"]) + [s for c in o["_claims"] for s in split(c["source_ids"])]
    o["_sources"] = [sources[s] for s in dict.fromkeys(sids) if s in sources]
amap = front(os.path.join(RES, "site-content", "org-atlas.md"))[0]
DOMAINS = sorted({d for o in orgs for d in o["_domains"]})
FUNCTIONS = sorted({f for o in orgs for f in o["_fns"]})
ACOUNTRIES = sorted({c for o in orgs for c in o["_countries"]}, key=lambda c: (c in EXTRA_C, cname(c)))
env.globals.update(CAT_LABEL=CAT_LABEL, SYS_LABEL=SYS_LABEL, cname=cname, proj_ref=proj_ref, EV_LABEL=EV_LABEL, STATUS_LABEL=STATUS_LABEL,
                   O_BY=O_BY, J_BY=J_BY, R_BY_ORG=R_BY_ORG, R_BY_PROJ=R_BY_PROJ, FL_BY_ORG=FL_BY_ORG, split=split)
def fmt_flow(f):
    if not f["amount"]: return "Amount not publicly disclosed"
    n = float(f["amount"]); return f"{f['original_currency']} {n/1e6:,.2f} million"
env.globals["fmt_flow"] = fmt_flow
stories = []
for fn in sorted(os.listdir(os.path.join(RES, "site-content", "org-stories"))):
    fm, body = front(os.path.join(RES, "site-content", "org-stories", fn)); fm["body"] = body; stories.append(fm)
verified_prog_links = sum(len(split(p["funder_ids"])) for p in programmes if not p["relationship_verification"].startswith("search"))
strip = {"orgs": len(orgs), "countries": len([c for c in ACOUNTRIES if c not in ("global", "regional")]),
         "projects": len(atlas_projects) + len(programmes), "links": len(atlas_flows) + verified_prog_links}
org_c = home_c + [("Organisations", "organisations/index.html")]
sec = sections["organisations"]
arts = []
for rid in sec["report"]:
    fm_, h = report_html(rid, "../", 1); arts.append({"fm": fm_, "html": h})
unowned = sum(1 for j in atlas_projects if j["continuing_cost_owner"] == "Not established")
render("organisations/index.html", "orgs.html", amap["title"], amap["deck"], "organisations", home_c, sec=sec, articles=arts,
       orgs=orgs, baseline=[o for o in orgs if o["record_origin"].startswith("baseline")], amap=amap, amap_md=lambda k: md_inline(amap[k], "../"),
       strip=strip, DOMAINS=DOMAINS, FUNCTIONS=FUNCTIONS, ACOUNTRIES=ACOUNTRIES, stories=stories, unowned=unowned, nproj=len(atlas_projects),
       measurement=dict(intro=amap["measurement"]["intro"], questions=amap["measurement"]["questions"],
                        examples=md_inline(amap["measurement"]["examples"], "../"), limit=amap["measurement"]["limit"]))
for o in orgs:
    projs = [(r, proj_ref(r["project_id"], "../../")) for r in R_BY_ORG.get(o["org_id"], [])]
    jl = [J_BY[r["project_id"]] for r in R_BY_ORG.get(o["org_id"], []) if r["project_id"] in J_BY]
    render(f"organisations/o/{o['slug']}.html", "org_profile.html", o["organisation"], (o.get("summary") or "")[:160], "organisations", org_c,
           o=o, projs=[x for x in projs if x[1]], jl=jl, flows=FL_BY_ORG.get(o["org_id"], []),
           fstory=[s for s in stories if o["org_id"] in s.get("orgs", [])])
pr_c = org_c + [("What are organisations doing?", "organisations/projects/index.html")]
allproj = [proj_ref(j["project_id"], "../../") | {"domain": j["domain"], "aq": j["air_quality_objective"], "desc": j["short_plain_language_description"]} for j in atlas_projects] + \
          [proj_ref(p["programme_id"], "../../") | {"domain": p["sector"], "aq": p["air_quality_intent"], "desc": p["beneficiaries"]} for p in programmes]
render("organisations/projects/index.html", "org_projects.html", "What are organisations doing?", "Every documented project and funding record, with who did what and what is known about results.",
       "organisations", org_c, allproj=allproj)
for j in atlas_projects:
    render(f"organisations/projects/{j['project_id'].lower()}.html", "org_project.html", j["title"], j["short_plain_language_description"], "organisations", pr_c,
           j=j, jroles=R_BY_PROJ.get(j["project_id"], []), jflows=[f for f in atlas_flows if f["project_id"] == j["project_id"]],
           jclaims=[claims[c] for c in split(j["claim_ids"]) if c in claims], jstory=[s for s in stories if j["project_id"] in s.get("projects", [])])
for s_ in stories:
    render(f"organisations/stories/{s_['id']}.html", "org_story.html", s_["title"], s_["summary"], "organisations", org_c, st=s_, body_html=md(s_["body"], "../../", 0))
places_rows = []
for c in ACOUNTRIES:
    os_ = [o for o in orgs if c in o["_countries"]]
    places_rows.append(dict(cid=c, name=cname(c), n=len(os_), comm=sum(1 for o in os_ if o["category"] in ("community", "ngo")),
                            priv=sum(1 for o in os_ if o["category"] == "private"), res=sum(1 for o in os_ if o["category"] in ("research", "public")),
                            fund=sum(1 for o in os_ if o["category"] in ("funder", "multilateral")),
                            proj=sum(1 for j in atlas_projects if j["country"] == c) + sum(1 for p in programmes if p["country"] == c),
                            dossier=(c in C_BY and C_BY[c]["coverage_status"] != "research queue"), orgs=os_))
render("organisations/places/index.html", "org_places.html", "Where is action documented?", "Organisations and projects by country, with an honest note on who is under-represented.",
       "organisations", org_c, prows=places_rows, missing=[c for c in countries if c["country_id"] not in ACOUNTRIES])
gfm, gbody = site_md("org-gaps.md")
render("organisations/gaps/index.html", "org_gaps.html", gfm["title"], gfm["summary"], "organisations", org_c, body_html=md(gbody, "../../", 0), cands=atlas_cands)
mfm2, mbody = site_md("org-methods.md")
render("organisations/methods/index.html", "simple.html", mfm2["title"], mfm2["summary"], "organisations", org_c, body_html=md(mbody, "../../", 0))
render("organisations/compare.html", "org_compare.html", "Compare organisations", "Compare up to three organisations side by side: what they do, who pays, and what evidence exists. No ranking.",
       "organisations", org_c, orgs=[o for o in orgs if o["record_origin"].startswith("atlas")] + [o for o in orgs if o["record_origin"].startswith("baseline")])
# public export (no internal research notes, no personal data)
PUB_O = ["org_id", "organisation", "category", "primary_type", "legal_form", "profit_status", "hq_country", "countries_active", "places", "functions", "domains",
         "communities", "system_roles", "summary", "website", "record_status", "activity_period", "date_last_checked", "source_class", "business_role",
         "independent_test", "conflict_note", "claim_ids", "source_ids"]
export = {"title": "Clean Air organisations atlas", "research_cutoff": CUTOFF_ISO,
          "attribution": "Clean Air (independent evidence site). Reuse with attribution and a link to the source register; check each record's sources and last-checked date before relying on it. Inclusion does not imply endorsement.",
          "organisations": [{k: o.get(k, "") for k in PUB_O} for o in orgs], "projects": atlas_projects, "roles": atlas_roles, "funding_flows": atlas_flows}
open(os.path.join(DIST, "downloads", "data", "organisations-atlas.json"), "w", encoding="utf-8").write(json.dumps(export, ensure_ascii=False, indent=1))
# funding atlas
fa_c = home_c + [("Organisations", "organisations/index.html"), ("Who funded what?", "organisations/funding/index.html")]
render("organisations/funding/index.html", "funding.html", "Who funded what?", "Verified grants, loans, technical assistance and public budgets, with stage, amount type and source.", "organisations",
       home_c + [("Organisations", "organisations/index.html")], progs=programmes, funders=funders, flows=atlas_flows)
for p_ in programmes:
    render(f"organisations/funding/{p_['programme_id'].lower()}.html", "programme.html", p_["title"], p_["beneficiaries"], "organisations", fa_c, p=p_)
for f in funders:
    fp = [P_BY[x] for x in f["programme_ids"].split(";") if x in P_BY]
    render(f"organisations/funders/{f['funder_id']}.html", "funder.html", f["name"], f["role_in_this_edition"], "organisations", fa_c, f=f, fprogs=fp)
# coverage dashboard
from collections import Counter
cov = {
  "claims": len(claims), "claims_read": sum(1 for c in claims.values() if c["status"] == "read"),
  "claims_prov": [c for c in claims.values() if c["status"] == "provisional"],
  "sources": len(sources), "src_access": Counter(s["access_status"] for s in sources.values()),
  "src_type": Counter(s["source_type"] for s in sources.values()),
  "unreachable": [checks[k] for k in checks if checks[k]["reachable"] != "yes"],
  "countries": Counter(c["coverage_status"].split(" (")[0] for c in countries),
  "prog_cat": Counter(p["funding_category"] for p in programmes),
  "prog_ver": Counter(p["relationship_verification"].split(":")[0] for p in programmes),
  "prog_noamt": [p for p in programmes if not p["amount"]],
  "int_class": Counter(i.get("intervention_class", "") for i in ints),
  "int_ev": Counter(i["evidence_intervention"].split(" (")[0] for i in ints),
  "funder_queue": [f for f in funders if f["verification"] == "research queue"],
  "gaps": len(gaps), "glossary": len(glossary), "pathways": len(dpaths),
  "verified": sum(1 for v in verif.values() if v.get("manual_verdict") == "supported"),
}
render("evidence/coverage.html", "coverage.html", "Coverage and quality", "What the evidence base covers, how well it is sourced, and what is still open.", "evidence",
       home_c + [("Evidence", "evidence/index.html")], cov=cov, countries=countries)

exec(open(os.path.join(HERE, "build_boc.py"), encoding="utf-8").read())
exec(open(os.path.join(HERE, "build_themes.py"), encoding="utf-8").read())
exec(open(os.path.join(HERE, "build_map.py"), encoding="utf-8").read())
exec(open(os.path.join(HERE, "build_signals.py"), encoding="utf-8").read())
# ---------- site search index (read by js/search.js on search.html only) ----------
_sx_pages = [{"t": page_meta[p]["title"], "d": page_meta[p]["description"][:240], "u": p,
              "s": (sections.get(page_meta[p]["section"], {}) or {}).get("label", "") if page_meta[p]["section"] else ""}
             for p in pages if p.endswith(".html") and p not in ("search.html", "404.html")]
_sx_claims = [{"id": cid, "t": c["claim"], "g": c.get("geography", ""), "p": c.get("period", "")}
              for cid, c in claims.items() if c.get("status") != "withdrawn"]
open(os.path.join(DIST, "search-index.json"), "w", encoding="utf-8").write(
    json.dumps({"pages": _sx_pages, "claims": _sx_claims}, ensure_ascii=False, separators=(",", ":")))
exec(open(os.path.join(HERE, "build_agent.py"), encoding="utf-8").read())
exec(open(os.path.join(HERE, "build_share.py"), encoding="utf-8").read())
