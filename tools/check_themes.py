"""Validate the country x theme sections (thematic editions) and the site's independent voice.

Run:  python3 tools/check_themes.py [research_dir] [dist_dir]
      python3 tools/check_themes.py --self-test     (the bad fixture must trip every rule family)

Rule families:
  edition    edition.yml names its dates and ranges; every source cited by the edition was published on or before the
             research cutoff (the edition never moves the cutoff); every cited claim exists, is not withdrawn, and, if marked
             read, has a located passage
  data       value chain, barriers, measurement and cases tables have their columns; barrier ratings use the four labels;
             every intervention a barrier points to exists in interventions.csv
  pages      every organic waste page has a short answer and an evidence limit, is built, links to its method page, and (owner decision, 30 November 2026)
             shows no dated research-cutoff or researched-on line
  voice      no generated page speaks as an applicant or fundraiser ("we propose", "our project", "this proposal" and the like)
             and organic waste pages promise no outcomes ("will eliminate", "guarantees", "proven to")
"""
import csv, glob, os, re, shutil, sys, tempfile
import yaml

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
CUTOFF = "2026-11-22"
LABELS = {"Strong", "Moderate", "Limited/mixed", "No adequate evidence found"}
COLS = {"value-chain.csv": ["stage_id", "order", "stage", "who", "what_happens_now", "where_it_breaks", "claim_ids"],
        "barriers.csv": ["barrier_id", "barrier", "mechanism", "evidence_rating", "evidence_reason", "claim_ids", "what_would_change_it", "intervention_ids"],
        "measurement.csv": ["indicator_id", "indicator", "what_it_shows", "how", "limits", "claim_ids"],
        "cases.csv": ["case_id", "place", "what", "period", "what_happened", "lesson", "transfer_conditions", "claim_ids", "evidence_note"]}
PAGES = ["index", "value-chain", "markets", "cases", "people", "measurement", "method"]
APPLICANT = re.compile(r"\b(we propose|we will deliver|our (proposed )?project|our organi[sz]ation|this proposal|proposed project|grant application|"
                       r"apply(ing)? for (this )?(grant|funding)|funding request)\b", re.I)
PROMISE = re.compile(r"\b(will (eliminate|end|solve|stop)|guarantees?|proven to (work|reduce)|saves? [\w ,]{0,20}lives)\b", re.I)


def rd(p): return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def ids(v): return [x for x in (v or "").split(";") if x]


def front(p):
    m = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", open(p, encoding="utf-8").read(), re.S)
    return (yaml.safe_load(m.group(1)), m.group(2)) if m else ({}, "")


def editions(res):
    reg_p = os.path.join(res, "themes", "themes.yml")
    if not os.path.exists(reg_p): return None, []
    reg = yaml.safe_load(open(reg_p, encoding="utf-8")); out = []
    for c in reg["countries"]:
        for t in reg["themes"]:
            d = os.path.join(res, "themes", c, t)
            if os.path.exists(os.path.join(d, "edition.yml")): out.append((c, t, d))
    return reg, out


def in_ranges(cid, ranges):
    n = int(cid[1:])
    for r in ranges:
        lo, hi = [int(x[1:]) for x in r.split("-")]
        if lo <= n <= hi: return True
    return False


def check(res, dist):
    errs = []
    reg, eds = editions(res)
    if reg is None: return ["edition: research/themes/themes.yml missing"]
    if not eds: return ["edition: no thematic editions found"]
    data = os.path.join(res, "data")
    claims = {r["claim_id"]: r for r in rd(os.path.join(data, "claims.csv"))}
    sources = {r["source_id"]: r for r in rd(os.path.join(data, "sources.csv"))}
    passages = {r["claim_id"]: r for r in rd(os.path.join(data, "claim-passages.csv"))}
    ints = {r["int_id"] for r in rd(os.path.join(data, "interventions.csv"))}
    gaps = {r["gap_id"] for r in rd(os.path.join(data, "evidence-gaps.csv"))}
    for c, t, ow in eds:
        tag = f"{c}/{t}"
        ed = yaml.safe_load(open(os.path.join(ow, "edition.yml"), encoding="utf-8"))
        for k in ("id", "theme", "title", "country", "researched", "researched_iso", "evidence_published_up_to"):
            if not ed.get(k): errs.append(f"edition: {tag} edition.yml lacks {k}")
        for k in ("claim_ranges", "source_ranges"):   # may be empty when an edition draws only on claims already in the register
            if not isinstance(ed.get(k), list): errs.append(f"edition: {tag} edition.yml lacks {k} (use [] if no new records)")
        if ed.get("country") != c or ed.get("theme") != t: errs.append(f"edition: {tag} edition.yml names {ed.get('country')}/{ed.get('theme')}")
        for g in ed.get("gaps", []) or []:
            if g not in gaps: errs.append(f"edition: {tag} names unknown gap {g}")
        cited = set()
        for name, cols in COLS.items():
            p = os.path.join(ow, name)
            if not os.path.exists(p): errs.append(f"data: {tag} {name} missing"); continue
            hdr = next(csv.reader(open(p, encoding="utf-8")))
            if hdr != cols: errs.append(f"data: {tag} {name} columns {hdr} differ from {cols}")
            for i, r in enumerate(rd(p), 2):
                if not ids(r.get("claim_ids")): errs.append(f"data: {tag} {name}:{i} cites no claim")
                cited |= set(ids(r.get("claim_ids")))
                if name == "barriers.csv":
                    if r["evidence_rating"] not in LABELS: errs.append(f"data: {tag} barriers.csv:{i} rating '{r['evidence_rating']}' is not one of the four labels")
                    for x in ids(r["intervention_ids"]):
                        if x not in ints: errs.append(f"data: {tag} barriers.csv:{i} unknown intervention {x}")
        for pg, _ in reg["themes"][t]["pages"]:
            p = os.path.join(res, "site-content", "themes", c, t, pg + ".md")
            if not os.path.exists(p): errs.append(f"pages: {tag} site-content {pg}.md missing"); continue
            fm, body = front(p)
            if not fm.get("answer"): errs.append(f"pages: {tag} {pg}.md has no short answer")
            if not fm.get("limit"): errs.append(f"pages: {tag} {pg}.md has no evidence limit")
            cited |= set(re.findall(r"\[(C\d{3})\]", body + " " + str(fm.get("answer", ""))))
            if PROMISE.search(body): errs.append(f"voice: {tag} {pg}.md promises an outcome: '{PROMISE.search(body).group(0)}'")
        ranges = ed.get("claim_ranges") or []
        cited |= {x for x in claims if in_ranges(x, ranges)}
        for x in sorted(cited):
            if x not in claims: errs.append(f"edition: {tag} cites unknown claim {x}"); continue
            if claims[x]["status"] == "withdrawn": errs.append(f"edition: {tag} cites withdrawn claim {x}")
            if claims[x]["status"] == "read" and int(x[1:]) > 222 and passages.get(x, {}).get("verification_state") != "passage_found":
                errs.append(f"edition: {tag} {x} is marked read but no supporting passage is located")
            if in_ranges(x, ranges):
                for sid in ids(claims[x]["source_ids"]):
                    d = (sources.get(sid, {}).get("pub_date") or "")[:10]
                    if sid not in sources: errs.append(f"edition: {x} cites unknown source {sid}")
                    elif re.match(r"\d{4}", d) and d > CUTOFF and not CUTOFF.startswith(d): errs.append(f"edition: {sid} published {d}, after the research cutoff {CUTOFF}")
        if dist and os.path.isdir(dist):
            for pg, _ in reg["themes"][t]["pages"]:
                f = os.path.join(dist, "places", c, t, pg + ".html")
                if not os.path.exists(f): errs.append(f"pages: places/{c}/{t}/{pg}.html not built"); continue
                txt_ = open(f, encoding="utf-8").read()
                if "method.html" not in txt_: errs.append(f"pages: {c}/{t}/{pg}.html does not link to its method page")
                if re.search(r"(?i)research cutoff|researched (on )?\d{1,2} \w+ \d{4}", re.sub(r"<[^>]+>", " ", txt_)):
                    errs.append(f"pages: {c}/{t}/{pg}.html shows a dated cutoff or researched-on line (owner decision: not shown on pages)")
    if dist and os.path.isdir(dist):
        for f in glob.glob(os.path.join(dist, "**", "*.html"), recursive=True) + glob.glob(os.path.join(dist, "**", "*.md"), recursive=True):
            t_ = open(f, encoding="utf-8", errors="ignore").read()
            m = APPLICANT.search(re.sub(r"<[^>]+>", " ", t_))
            if m: errs.append(f"voice: {os.path.relpath(f, dist)} speaks as an applicant: '{m.group(0)}'")
    return errs


def self_test():
    tmp = tempfile.mkdtemp(); res, dist = os.path.join(tmp, "research"), os.path.join(tmp, "dist")
    shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "report", "signals", "__pycache__"))
    os.makedirs(os.path.join(dist, "places", "bangladesh", "organic-waste"))
    for pg in PAGES: open(os.path.join(dist, "places", "bangladesh", "organic-waste", pg + ".html"), "w").write("<p>no edition line</p>")
    open(os.path.join(dist, "places", "bangladesh", "organic-waste", "index.html"), "a").write("<p>We propose a two-year project.</p>")
    b = os.path.join(res, "themes", "bangladesh", "organic-waste", "barriers.csv"); t = open(b, encoding="utf-8").read()
    open(b, "w", encoding="utf-8").write(t.replace(",Moderate,", ",Very strong,", 1).replace("bulk-generator-organics-contracts", "not-an-intervention", 1))
    p = os.path.join(res, "site-content", "themes", "bangladesh", "organic-waste", "people.md"); t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(t.replace("limit:", "nolimit:", 1) + "\nThis model will eliminate burning.\n")
    s = os.path.join(res, "data", "sources.csv"); t = open(s, encoding="utf-8").read()
    open(s, "w", encoding="utf-8").write(t.replace("S189,", "S189,", 1).replace(",2026-09-15,", ",2026-12-15,", 1))
    e = check(res, dist); shutil.rmtree(tmp)
    fams = {x.split(":")[0] for x in e}
    print(f"themes self-test: injected faults -> {len(e)} errors, families {sorted(fams)}")
    for x in e[:8]: print("   ", x)
    return 0 if {"edition", "data", "pages", "voice"} <= fams else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    res = args[0] if args else os.path.join(ROOT, "research"); dist = args[1] if len(args) > 1 else os.path.join(ROOT, "site", "dist")
    errs = check(res, dist)
    for x in errs: print("ERROR", x)
    print(f"themes: {len(editions(res)[1])} editions, {len(errs)} errors")
    sys.exit(1 if errs else 0)
