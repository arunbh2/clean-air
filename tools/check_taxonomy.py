#!/usr/bin/env python3
"""Term classification checks (CA-02B): research/taxonomy/taxonomy.yml over the glossary and decision vocabulary.

  python3 tools/check_taxonomy.py              registry rules and the built glossary, taxonomy.json and corpus
  python3 tools/check_taxonomy.py --self-test  injected faults: every one must be caught, and valid states must pass

Registry rules live in research/analysis/taxonomy.py (coverage, groups, facets, languages, aliases after Unicode and
case folding, broader and supersession cycles, typed matches with reviewed hashes, comparisons). This file adds the
built-site rules: anchors kept, fragments resolve, caveats kept, internal and draft terms unpublished, a held decision
leaves no link, and the text of a corrected claim appears only in archives and correction records.
"""
import csv, glob, json, os, re, shutil, subprocess, sys, tempfile
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import decisions as DEC  # noqa: E402
import taxonomy as TAX   # noqa: E402

CUTOFF = "2026-11-22"
PAGE = "crisis/glossary.html"
FIXED_IDS = ["comparisons", "topics", "a-z"]
# where the text of a corrected or withdrawn claim may still appear: dated exports, correction records and the claim
# export's correction history; llms-full.txt only on corrections rows
ARCHIVE_OK = re.compile(r"^(downloads/[^/]+_cutoff-\d{4}-\d{2}-\d{2}\.(md|pdf)|downloads/data/(corrections\.csv|claims\.json)|about/corrections\.(html|md))$")


def _txt(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).replace("&#39;", "'").replace("&#34;", '"').replace("&amp;", "&").strip()


def check_registry(res):
    ds, _ = DEC.load(res, CUTOFF)
    T = TAX.load(res, ds)
    return T, ds, list(T["errors"])


def check_dist(T, ds, dist, res):
    errs = []
    p = os.path.join(dist, PAGE)
    if not os.path.exists(p): return [f"{PAGE}: not built"]
    h = open(p, encoding="utf-8").read()
    ids = re.findall(r'\bid="([^"]+)"', h)
    for i in set(ids):
        if ids.count(i) > 1: errs.append(f"{PAGE}: id {i!r} used {ids.count(i)} times")
    pub = [e for e in T["entries"] if e["visibility"] == "public"]
    for g in csv.DictReader(open(os.path.join(res, "data", "glossary.csv"), encoding="utf-8")):
        if g["slug"] not in ids: errs.append(f"{PAGE}: existing term anchor #{g['slug']} lost")
    for i in FIXED_IDS:
        if i not in ids: errs.append(f"{PAGE}: section anchor #{i} lost")
    text = _txt(h)
    for e in pub:
        if e["anchor"] not in ids: errs.append(f"{PAGE}: no entry for {e['ref']}")
        if e["caution"] and _txt(e["caution"]) not in text: errs.append(f"{PAGE}: caveat lost for {e['ref']}")
        for x in e["excludes"]:
            if _txt(x) not in text: errs.append(f"{PAGE}: exclusion {x!r} lost for {e['ref']}")
    for e in T["entries"]:
        if e["visibility"] != "public" and (f'id="{e["anchor"]}"' in h or f'#{e["anchor"]}"' in h):
            errs.append(f"{PAGE}: internal or draft term {e['ref']} is published")
    # fragments on the page and links into it from anywhere on the site
    for frag in re.findall(r'href="#([^"]+)"', h):
        if frag not in ids: errs.append(f"{PAGE}: link to #{frag}, which does not exist")
    for f in glob.glob(os.path.join(dist, "**", "*.html"), recursive=True):
        for frag in set(re.findall(r'glossary\.html#([\w-]+)', open(f, encoding="utf-8", errors="ignore").read())):
            if frag not in ids: errs.append(f"{os.path.relpath(f, dist)}: link to {PAGE}#{frag}, which does not exist")
    for href in set(re.findall(r'href="\.\./((?:what-works|evidence)/[\w-]+\.html)#([\w-]+)"', h)):
        tp = os.path.join(dist, href[0])
        if not os.path.exists(tp) or f'id="{href[1]}"' not in open(tp, encoding="utf-8").read():
            errs.append(f"{PAGE}: link to {href[0]}#{href[1]} does not resolve")
    # comparisons follow published decisions only; a held decision leaves no link, comparison or export entry
    pubd = {d["decision_id"]: d for d in ds if d["_published"]}
    md = os.path.join(dist, PAGE[:-5] + ".md")
    mdt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", open(md, encoding="utf-8").read()) if os.path.exists(md) else ""
    mdt = re.sub(r"\s+", " ", mdt)
    for c in T["comparisons"]:
        if c["id"] not in ids: errs.append(f"{PAGE}: comparison {c['id']} missing")
        for f in ("question", "intro", "takeaway"):
            if _txt(c[f]) not in text: errs.append(f"{PAGE}: comparison {c['id']} lost its {f}")
            if _txt(c[f]) not in mdt: errs.append(f"{PAGE[:-5]}.md: comparison {c['id']} lost its {f}")
    tj = os.path.join(dist, "downloads", "data", "taxonomy.json")
    J = json.load(open(tj, encoding="utf-8")) if os.path.exists(tj) else {}
    if not J: errs.append("downloads/data/taxonomy.json: missing")
    jrefs = [t["ref"] for t in J.get("terms", [])]
    if sorted(jrefs) != sorted(e["ref"] for e in pub): errs.append("taxonomy.json: terms differ from the public glossary entries")
    for d in ds:
        if d["_published"]: continue
        needles = [f'#{d["anchor"]}"', f"decision {d['decision_id']}<", f'"decision_id": "{d["decision_id"]}"']
        for n in needles:
            if n in h: errs.append(f"{PAGE}: held decision {d['decision_id']} still linked ({n})")
        if d["decision_id"] in json.dumps(J): errs.append(f"taxonomy.json: held decision {d['decision_id']} still listed")
    for t in J.get("terms", []):
        for u in t.get("used_in", []):
            if u["decision_id"] not in pubd: errs.append(f"taxonomy.json: {t['ref']} used in unpublished {u['decision_id']}")
    # historical text: the old wording of a corrected or withdrawn claim only in archives and correction records
    olds = [(r["correction_id"], re.sub(r"\s+", " ", r["old_text"]).strip()) for r in csv.DictReader(open(os.path.join(res, "data", "corrections.csv"), encoding="utf-8"))
            if r["record_type"] == "claim" and r["change_type"] in ("corrected", "withdrawn") and len(r.get("old_text") or "") >= 40]
    for f in glob.glob(os.path.join(dist, "**", "*"), recursive=True):
        if not f.endswith((".html", ".md", ".txt", ".json", ".csv")) or os.path.isdir(f): continue
        rel = os.path.relpath(f, dist)
        if ARCHIVE_OK.match(rel): continue
        s = re.sub(r"\s+", " ", open(f, encoding="utf-8", errors="ignore").read())
        for cid, old in olds:
            if old[:90] in s:
                if rel == "llms-full.txt" and all(re.search(r"\|\s*corrected\s*\|", line) or "| withdrawn |" in line
                                                 for line in open(f, encoding="utf-8").read().splitlines() if old[:60] in line):
                    continue
                errs.append(f"{rel}: carries the superseded wording of {cid} outside an archive or correction record")
    return errs


# ---------------------------------------------------------------- self-test
def _scratch(full=False):
    tmp = tempfile.mkdtemp(prefix="ca-tax-")
    res = os.path.join(tmp, "research")
    ign = shutil.ignore_patterns("__pycache__") if full else shutil.ignore_patterns("exports", "signals", "report", "themes", "breath-of-change", "__pycache__")
    shutil.copytree(os.path.join(ROOT, "research"), res, ignore=ign)
    p = os.path.join(res, "decisions", "decisions.yml"); doc = yaml.safe_load(open(p, encoding="utf-8"))
    for d in doc["decisions"]: d["status"] = "published"
    with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)
    return tmp, res


def _tx(res, fn):
    p = os.path.join(res, "taxonomy", "taxonomy.yml"); doc = yaml.safe_load(open(p, encoding="utf-8")); fn(doc)
    with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)


def _append(res, text):
    with open(os.path.join(res, "taxonomy", "taxonomy.yml"), "a", encoding="utf-8") as fh: fh.write(text)


def _dup(res):
    p = os.path.join(res, "taxonomy", "taxonomy.yml"); s = open(p, encoding="utf-8").read()
    s = s.replace("  glossary:pm10:", "  glossary:pm25: {group: pollutants, facets: [pollutant]}\n  glossary:pm10:", 1)
    open(p, "w", encoding="utf-8").write(s)


def _gl(res, slug, **kw):
    p = os.path.join(res, "data", "glossary.csv"); rows = list(csv.DictReader(open(p, encoding="utf-8"))); f = list(rows[0])
    for r in rows:
        if r["slug"] == slug: r.update(kw)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=f, lineterminator="\n"); w.writeheader(); w.writerows(rows)


def _rebind(res, idx, cid, endpoint, relation, place, quals=None):
    """Bind an existing claim in a decision with a correct fingerprint and locator, so only the meaning rule can fail."""
    R = DEC.registers(res); c = R["claims"][cid]
    srcs = [R["sources"][s] for s in DEC._split(c["source_ids"]) if s in R["sources"]]
    p = os.path.join(res, "decisions", "decisions.yml"); doc = yaml.safe_load(open(p, encoding="utf-8"))
    doc["decisions"][idx]["evidence"].append({"claim": cid, "relation": relation, "endpoint": endpoint, "place": place, "period": c["period"],
        "setting": "fixture", "locator": R["reviews"].get(cid, {}).get("passage_pointer") or c["locator"], "limitation": "register",
        "qualifiers": quals or [], "fingerprint": DEC.dep_fingerprint(c, R["passages"].get(cid, {}), R["reviews"].get(cid, {}), srcs),
        **({"review_event": R["review_heads"][cid]["event_id"]} if cid in R["review_heads"] else {})})
    with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)


def _term(doc, ref):
    return doc["terms"].setdefault(ref, {}) if isinstance(doc["terms"].get(ref), dict) else doc["terms"][ref]


REG_CASES = [
    ("duplicate term ID", lambda r: _dup(r), "duplicate key"),
    ("alias collides with another label after Unicode folding (full-width PM2.5)", lambda r: _tx(r, lambda d: _term(d, "glossary:pm10").update(aliases=["ＰＭ２．５"])), "collides with glossary:pm25"),
    ("ambiguous abbreviation (AQI given to NCAP)", lambda r: _tx(r, lambda d: _term(d, "glossary:ncap").update(aliases=["aqi"])), "collides with glossary:aqi"),
    ("alias in another case repeating a record label (BOARD APPROVAL on fleet approval)", lambda r: _tx(r, lambda d: _term(d, "glossary:grant").update(aliases=["BOARD APPROVAL"])), "glossary:grant"),
    ("record-type alias kept in the taxonomy (duplicate authority)", lambda r: _tx(r, lambda d: _term(d, "record:fleet-approval").update(aliases=["bus loan"])), "belong in vocabulary.yml"),
    ("broken related reference", lambda r: _gl(r, "pm25", related="pm25;no-such-term"), "does not exist"),
    ("supersession cycle", lambda r: _tx(r, lambda d: (_term(d, "glossary:pm25").update(status="superseded", superseded_by="glossary:pm10"),
                                                        _term(d, "glossary:pm10").update(status="superseded", superseded_by="glossary:pm25"))), "supersession cycle"),
    ("language not declared", lambda r: _tx(r, lambda d: _term(d, "glossary:dose").update(lang="hi")), "is not declared"),
    ("hierarchy cycle", lambda r: _tx(r, lambda d: _term(d, "glossary:pm10").update(broader=["glossary:pm25"])), "hierarchy cycle"),
    ("accidental equivalence: a result treated as the method (exact, no review)", lambda r: _tx(r, lambda d: _term(d, "record:ambient-source-contribution")["match"].update(type="exact")), "needs an equivalence_review"),
    ("untyped old glossary link", lambda r: _tx(r, lambda d: _term(d, "record:personal-exposure").pop("match")), "no typed match"),
    ("stale definition behind a reviewed match (exposure reworded)", lambda r: _gl(r, "exposure", plain="Pollution measured at the nearest monitor."), "not reviewed for the current definitions"),
    ("unsupported country transfer in a comparison", lambda r: _tx(r, lambda d: d["comparisons"][1].update(takeaway=d["comparisons"][1]["takeaway"] + " The same holds in Jakarta.")), "outside decision D002"),
    ("draft term placed in a comparison (draft leakage)", lambda r: _tx(r, lambda d: _term(d, "glossary:dose").update(status="draft")), "row glossary:dose is not a public term"),
    ("agency total described as receipt in a comparison", lambda r: _tx(r, lambda d: d["comparisons"][0].update(takeaway="The board confirmed that all workers were paid.")), "confirmed that"),
    ("unknown facet", lambda r: _tx(r, lambda d: _term(d, "glossary:pm25").update(facets=["weather"])), "unknown facet"),
    ("term not classified", lambda r: _tx(r, lambda d: d["terms"].pop("glossary:csr")), "not classified"),
]


def self_test():
    fails = total = 0
    def report(ok, label, extra=""):
        nonlocal fails, total
        total += 1; fails += not ok
        print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  {extra}"))
    tmp, res = _scratch()
    try:
        T, ds, errs = check_registry(res)
        report(not errs and len(T["comparisons"]) == 2, "valid registry passes with both comparisons", errs[:3])
    finally:
        shutil.rmtree(tmp)
    for label, mutate, want in REG_CASES:
        tmp, res = _scratch()
        try:
            mutate(res); T, ds, errs = check_registry(res)
            report(any(want in e for e in errs), label, errs[:3])
        finally:
            shutil.rmtree(tmp)
    # decision-level misuse: the decision is held, its comparison and links go, the other decision's stay
    for label, idx, args, gone, kept in [
        ("agency payment total bound as survey receipt", 0, ("C043", "survey-reported-receipt", "shows_observation", "delhi", None), "compare-payment", "compare-monitor"),
        ("emissions inventory bound as personal exposure", 1, ("C028", "personal-exposure", "cites_as_context", "delhi", None), "compare-monitor", "compare-payment"),
    ]:
        tmp, res = _scratch()
        try:
            cid, ep, rel, pl, _ = args
            R = DEC.registers(res); geo = R["geo_to_place"].get(R["claims"][cid]["geography"]) or pl
            _rebind(res, idx, cid, ep, rel, geo)
            T, ds, errs = check_registry(res)
            ids = [c["id"] for c in T["comparisons"]]
            held = ds[idx]["decision_id"]
            uses = [u["decision_id"] for e in T["entries"] for u in e["used_in"]]
            report(not ds[idx]["_published"] and ds[1 - idx]["_published"] and gone not in ids and kept in ids and held not in uses,
                   f"{label}: decision held, its comparison and links removed, the other kept", f"{[d['_published'] for d in ds]} {ids}")
        finally:
            shutil.rmtree(tmp)
    # built-output faults on a copy of the real build
    dist0 = os.path.join(ROOT, "site", "dist")
    res0 = os.path.join(ROOT, "research")
    T0, ds0, _ = check_registry(res0)
    for label, mutate, want in [
        ("existing anchor lost", lambda d: _sub(d, PAGE, 'id="dose"', 'id="dose-x"'), "#dose lost"),
        ("caveat lost", lambda d: _sub(d, PAGE, "Rarely measured directly", "Measured"), "caveat lost for glossary:dose"),
        ("inventory share caution lost", lambda d: _sub(d, PAGE, "This share alone cannot tell us", "This share can tell us"), "caveat lost for record:emissions-inventory"),
        ("broken in-page fragment", lambda d: _sub(d, PAGE, 'href="#dose"', 'href="#dosage"'), "#dosage"),
        ("internal term published", lambda d: _sub(d, PAGE, "</dl>", '<div id="record-problem-context"></div></dl>'), "record:problem-context is published"),
        ("superseded claim wording on an ordinary page", lambda d: _sub(d, "evidence/index.html", "</main>", "<p>Worker federations attribute low disbursement partly to welfare boards' weak enrolment and registration of workers.</p></main>"), "superseded wording of CR016"),
        ("taxonomy export loses a term", lambda d: _json(d, lambda j: j["terms"].pop()), "terms differ"),
    ]:
        tmp = tempfile.mkdtemp(prefix="ca-taxd-")
        try:
            d = os.path.join(tmp, "dist"); shutil.copytree(dist0, d)
            mutate(d); errs = check_dist(T0, ds0, d, res0)
            report(any(want in e for e in errs), "built: " + label, errs[:3])
        finally:
            shutil.rmtree(tmp)
    # end to end: D002 held -> no D002 link anywhere on the glossary or export; record types and D001 links stay
    tmp, res = _scratch(full=True)
    try:
        p = os.path.join(res, "decisions", "decisions.yml"); doc = yaml.safe_load(open(p, encoding="utf-8"))
        doc["decisions"][1]["status"] = "held"
        with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)
        dist = os.path.join(tmp, "dist")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "site", "build.py")], env=dict(os.environ, CLEAN_AIR_RESEARCH=res, CLEAN_AIR_DIST=dist),
                             capture_output=True, text=True)
        T, ds, errs = check_registry(res)
        errs += check_dist(T, ds, dist, res) if out.returncode == 0 else [out.stderr[-300:]]
        h = open(os.path.join(dist, PAGE), encoding="utf-8").read() if out.returncode == 0 else ""
        ok = (out.returncode == 0 and not errs and "fleet-to-exposure" not in h and 'id="compare-monitor"' not in h
              and 'id="record-in-vehicle-measurement"' in h and "registration-to-payment" in h)
        report(ok, "end to end: D002 held removes its comparison and links; record types and D001 links remain", errs[:3])
    finally:
        shutil.rmtree(tmp)
    print(f"taxonomy self-test: {total - fails} of {total} cases behaved as expected")
    return 1 if fails else 0


def _sub(dist, rel, old, new):
    p = os.path.join(dist, rel); s = open(p, encoding="utf-8").read()
    assert old in s, (rel, old)
    open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))


def _json(dist, fn):
    p = os.path.join(dist, "downloads", "data", "taxonomy.json"); j = json.load(open(p, encoding="utf-8")); fn(j)
    open(p, "w", encoding="utf-8").write(json.dumps(j))


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    res = os.path.join(ROOT, "research")
    dist = os.environ.get("CLEAN_AIR_DIST", os.path.join(ROOT, "site", "dist"))
    T, ds, errs = check_registry(res)
    errs += check_dist(T, ds, dist, res)
    for e in errs: print("ERROR", e)
    pub = [e for e in T["entries"] if e["visibility"] == "public"]
    print(f"taxonomy: {len(T['entries'])} terms ({len(pub)} public), {len(T['comparisons'])} comparisons, {len(errs)} errors")
    sys.exit(1 if errs else 0)
