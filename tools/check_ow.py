"""Validate the organic waste thematic edition and the site's independent voice.

Run:  python3 tools/check_ow.py [research_dir] [dist_dir]
      python3 tools/check_ow.py --self-test     (the bad fixture must trip every rule family)

Rule families:
  edition    edition.yml names its dates and ranges; every source cited by the edition was published on or before the
             research cutoff (the edition never moves the cutoff); every cited claim exists, is not withdrawn, and, if marked
             read, has a located passage
  data       value chain, barriers, measurement and cases tables have their columns; barrier ratings use the four labels;
             every intervention a barrier points to exists in interventions.csv
  pages      every organic waste page has a short answer and an evidence limit, is built, and states the edition date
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


def check(res, dist):
    errs = []
    ow = os.path.join(res, "organic-waste"); data = os.path.join(res, "data")
    if not os.path.exists(os.path.join(ow, "edition.yml")): return ["edition: research/organic-waste/edition.yml missing"]
    ed = yaml.safe_load(open(os.path.join(ow, "edition.yml"), encoding="utf-8"))
    for k in ("id", "title", "country", "researched", "researched_iso", "evidence_published_up_to", "claim_range", "source_range"):
        if not ed.get(k): errs.append(f"edition: edition.yml lacks {k}")
    claims = {r["claim_id"]: r for r in rd(os.path.join(data, "claims.csv"))}
    sources = {r["source_id"]: r for r in rd(os.path.join(data, "sources.csv"))}
    passages = {r["claim_id"]: r for r in rd(os.path.join(data, "claim-passages.csv"))}
    ints = {r["int_id"] for r in rd(os.path.join(data, "interventions.csv"))}
    cited = set()
    for name, cols in COLS.items():
        p = os.path.join(ow, name)
        if not os.path.exists(p): errs.append(f"data: {name} missing"); continue
        hdr = next(csv.reader(open(p, encoding="utf-8")))
        if hdr != cols: errs.append(f"data: {name} columns {hdr} differ from {cols}")
        for i, r in enumerate(rd(p), 2):
            if not ids(r.get("claim_ids")): errs.append(f"data: {name}:{i} cites no claim")
            cited |= set(ids(r.get("claim_ids")))
            if name == "barriers.csv":
                if r["evidence_rating"] not in LABELS: errs.append(f"data: barriers.csv:{i} rating '{r['evidence_rating']}' is not one of the four labels")
                for x in ids(r["intervention_ids"]):
                    if x not in ints: errs.append(f"data: barriers.csv:{i} unknown intervention {x}")
    for pg in PAGES:
        p = os.path.join(res, "site-content", "organic-waste", pg + ".md")
        if not os.path.exists(p): errs.append(f"pages: site-content/organic-waste/{pg}.md missing"); continue
        fm, body = front(p)
        if not fm.get("answer"): errs.append(f"pages: {pg}.md has no short answer")
        if not fm.get("limit"): errs.append(f"pages: {pg}.md has no evidence limit")
        cited |= set(re.findall(r"\[(C\d{3})\]", body + " " + str(fm.get("answer", ""))))
        if PROMISE.search(body): errs.append(f"voice: {pg}.md promises an outcome: '{PROMISE.search(body).group(0)}'")
    lo, hi = [int(x[1:]) for x in ed.get("claim_range", "C0-C0").split("-")]
    cited |= {c for c in claims if lo <= int(c[1:]) <= hi}
    for c in sorted(cited):
        if c not in claims: errs.append(f"edition: cites unknown claim {c}"); continue
        if claims[c]["status"] == "withdrawn": errs.append(f"edition: cites withdrawn claim {c}")
        if claims[c]["status"] == "read" and passages.get(c, {}).get("verification_state") != "passage_found":
            errs.append(f"edition: {c} is marked read but no supporting passage is located")
        if lo <= int(c[1:]) <= hi:
            for s in ids(claims[c]["source_ids"]):
                d = (sources.get(s, {}).get("pub_date") or "")[:10]
                if s not in sources: errs.append(f"edition: {c} cites unknown source {s}")
                elif re.match(r"\d{4}", d) and d > CUTOFF and not CUTOFF.startswith(d): errs.append(f"edition: {s} published {d}, after the research cutoff {CUTOFF}")
    if dist and os.path.isdir(dist):
        for pg in PAGES:
            f = os.path.join(dist, "places", "organic-waste", pg + ".html")
            if not os.path.exists(f): errs.append(f"pages: places/organic-waste/{pg}.html not built"); continue
            if f"researched {ed.get('researched', '')}" not in open(f, encoding="utf-8").read(): errs.append(f"pages: {pg}.html does not state the edition date")
        for f in glob.glob(os.path.join(dist, "**", "*.html"), recursive=True) + glob.glob(os.path.join(dist, "**", "*.md"), recursive=True):
            t = open(f, encoding="utf-8", errors="ignore").read()
            m = APPLICANT.search(re.sub(r"<[^>]+>", " ", t))
            if m: errs.append(f"voice: {os.path.relpath(f, dist)} speaks as an applicant: '{m.group(0)}'")
    return errs


def self_test():
    tmp = tempfile.mkdtemp(); res, dist = os.path.join(tmp, "research"), os.path.join(tmp, "dist")
    shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "report", "signals", "__pycache__"))
    os.makedirs(os.path.join(dist, "places", "organic-waste"))
    for pg in PAGES: open(os.path.join(dist, "places", "organic-waste", pg + ".html"), "w").write("<p>no edition line</p>")
    open(os.path.join(dist, "places", "organic-waste", "index.html"), "a").write("<p>We propose a two-year project.</p>")
    b = os.path.join(res, "organic-waste", "barriers.csv"); t = open(b, encoding="utf-8").read()
    open(b, "w", encoding="utf-8").write(t.replace(",Moderate,", ",Very strong,", 1).replace("bulk-generator-organics-contracts", "not-an-intervention", 1))
    p = os.path.join(res, "site-content", "organic-waste", "people.md"); t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(t.replace("limit:", "nolimit:", 1) + "\nThis model will eliminate burning.\n")
    s = os.path.join(res, "data", "sources.csv"); t = open(s, encoding="utf-8").read()
    open(s, "w", encoding="utf-8").write(t.replace("S189,", "S189,", 1).replace(",2026-09-15,", ",2026-12-15,", 1))
    e = check(res, dist); shutil.rmtree(tmp)
    fams = {x.split(":")[0] for x in e}
    print(f"organic waste self-test: injected faults -> {len(e)} errors, families {sorted(fams)}")
    for x in e[:8]: print("   ", x)
    return 0 if {"edition", "data", "pages", "voice"} <= fams else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    res = args[0] if args else os.path.join(ROOT, "research"); dist = args[1] if len(args) > 1 else os.path.join(ROOT, "site", "dist")
    errs = check(res, dist)
    for x in errs: print("ERROR", x)
    print(f"organic waste: {len(errs)} errors")
    sys.exit(1 if errs else 0)
