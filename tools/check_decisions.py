"""Decision connections: contract checks for research/decisions/decisions.yml and every place a decision is rendered.

Run:  python3 tools/check_decisions.py [research_dir] [dist_dir]
      python3 tools/check_decisions.py --self-test      (injected faults; each must be caught)

Data rules (research/analysis/decisions.py): IDs exist; the lever targets each edge; receipt claims are dated, read,
direct observations with a located passage, no partial review and an unchanged fingerprint; derived, modelled,
official-total and inventory claims never count as receipt; evaluated effects need an evaluation; authored wording
has no figures, em dashes, imperatives, "current" rules, effect claims, source counts or signal IDs; the cohort
includes people without active registration and the design is labelled proposed.

Built-output rules: the section appears only on the intervention it binds (a shared claim never attaches it
elsewhere); its links are relative and every fragment exists in the target page (so it works under /clean-air/);
the receipt text equals the claim register in HTML, Markdown and llms-full.txt, with the scope note and open
question beside it; the gap and lever pages link back to the anchor; pack JSON keeps editorial next steps apart
from evidence; a held decision leaves no trace in any page, mirror, pack or corpus.

These checks are structural. Whether authored prose is a fair reading of the evidence still needs a person.
"""
import csv, glob, json, os, re, shutil, subprocess, sys, tempfile
from urllib.parse import urldefrag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import decisions as DEC  # noqa: E402

CUTOFF = "2026-11-22"


def section_html(page, anchor):
    m = re.search(rf'<section\b[^>]*\bid="{re.escape(anchor)}"[^>]*>(.*?)</section>', page, re.S)
    return m.group(1) if m else None


def check_dist(ds, dist, res):
    errs = []
    claims = {r["claim_id"]: r for r in csv.DictReader(open(os.path.join(res, "data", "claims.csv"), encoding="utf-8"))}
    pages = {os.path.relpath(p, dist): p for p in glob.glob(os.path.join(dist, "what-works", "*.html"))}
    full = open(os.path.join(dist, "llms-full.txt"), encoding="utf-8").read() if os.path.exists(os.path.join(dist, "llms-full.txt")) else ""
    norm = lambda s: re.sub(r"\s+", " ", s)
    for d in ds:
        a = d.get("anchor") or ""
        own = f"what-works/{d.get('intervention_id')}.html"
        for rel, p in pages.items():
            if rel != own and f'id="{a}"' in open(p, encoding="utf-8").read():
                errs.append(f"{d['decision_id']}: rendered on unbound page {rel}")
        if not d["_published"]:
            # a held decision leaves no trace anywhere
            needles = [f'#{a}"', d.get("question") or "\x00", d.get("open_question") or "\x00"]
            for p in glob.glob(os.path.join(dist, "**", "*"), recursive=True):
                if os.path.isfile(p) and p.endswith((".html", ".md", ".json", ".txt")):
                    t = open(p, encoding="utf-8", errors="ignore").read()
                    for n in needles:
                        if n in t: errs.append(f"{d['decision_id']}: held decision still appears in {os.path.relpath(p, dist)}"); break
            continue
        if own not in pages: errs.append(f"{d['decision_id']}: {own} not built"); continue
        page = open(pages[own], encoding="utf-8").read()
        sec = section_html(page, a)
        if sec is None: errs.append(f"{d['decision_id']}: section #{a} missing from {own}"); continue
        ev, op = page.find("<h2>Evidence</h2>"), page.find("<h2>Operating requirements</h2>")
        mm = re.search(rf'<section\b[^>]*\bid="{re.escape(a)}"', page); pos = mm.start() if mm else -1
        if not (ev < pos < op): errs.append(f"{d['decision_id']}: section not inside Evidence, before Operating requirements")
        if pos > page.find('<details class="evidence">') > 0: errs.append(f"{d['decision_id']}: section hidden inside or after the collapsed claims")
        for href in re.findall(r'href="([^"]+)"', sec):
            if href.startswith("/") or re.match(r"https?:", href): errs.append(f"{d['decision_id']}: root-relative or absolute link {href}"); continue
            path, frag = urldefrag(href)
            target = os.path.normpath(os.path.join(os.path.dirname(pages[own]), path)) if path else pages[own]
            if not os.path.exists(target): errs.append(f"{d['decision_id']}: link target missing {href}"); continue
            if frag and f'id="{frag}"' not in open(target, encoding="utf-8").read(): errs.append(f"{d['decision_id']}: anchor #{frag} missing in {path}")
        text = norm(re.sub(r"<[^>]+>", " ", sec))
        md = open(pages[own][:-5] + ".md", encoding="utf-8").read() if os.path.exists(pages[own][:-5] + ".md") else ""
        for c in d["_claims"]["receipt_claim_ids"]:
            reg = claims[c["claim_id"]]["claim"]
            if norm(reg) not in text: errs.append(f"{d['decision_id']}: receipt text for {c['claim_id']} differs from the register on {own}")
            if norm(reg) not in norm(md): errs.append(f"{d['decision_id']}: receipt text for {c['claim_id']} missing from the Markdown mirror")
            if norm(reg) not in norm(full): errs.append(f"{d['decision_id']}: receipt text for {c['claim_id']} missing from llms-full.txt")
        for f in ("scope_note", "open_question", "proposed_check"):
            if norm(d[f]) not in norm(full): errs.append(f"{d['decision_id']}: {f} lost from llms-full.txt")
            if norm(d[f]) not in text: errs.append(f"{d['decision_id']}: {f} missing from the section")
        for g in d.get("gap_ids") or []:
            gp = os.path.join(dist, "evidence", "gaps.html")
            row = re.search(rf'<tr id="{g}">(.*?)</tr>', open(gp, encoding="utf-8").read(), re.S) if os.path.exists(gp) else None
            if not row or f'{own.split("/")[-1]}#{a}' not in row.group(1): errs.append(f"{d['decision_id']}: gap {g} does not link back to the decision")
        lp = os.path.join(dist, "systems-map", "levers", f"{d['lever_id']}.html")
        if not os.path.exists(lp) or f'#{a}"' not in open(lp, encoding="utf-8").read(): errs.append(f"{d['decision_id']}: lever page does not link back to the decision")
        for pk in glob.glob(os.path.join(dist, "packs", "*", "*.json")):
            j = json.load(open(pk, encoding="utf-8"))
            for x in j.get("decisions", []):
                if x["decision_id"] != d["decision_id"]: continue
                if "proposed_check" in x or x.get("editorial_next_steps", {}).get("status") != "proposed, not a finding":
                    errs.append(f"{d['decision_id']}: {os.path.relpath(pk, dist)} mixes editorial next steps with evidence")
                for r in x["records"]:
                    if r["text"] != claims[r["claim_id"]]["claim"]: errs.append(f"{d['decision_id']}: {os.path.relpath(pk, dist)} record text differs from the register")
    return errs


def check(res, dist):
    ds, errs = DEC.load(res, CUTOFF)
    if dist and os.path.isdir(dist): errs += check_dist(ds, dist, res)
    return ds, errs


# ---------- self-test ----------
def _scratch():
    tmp = tempfile.mkdtemp(prefix="ca-dec-")
    res = os.path.join(tmp, "research")
    shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "signals", "report", "__pycache__"))
    return tmp, res


def _edit_yaml(res, **kw):
    import yaml
    p = os.path.join(res, "decisions", "decisions.yml"); doc = yaml.safe_load(open(p, encoding="utf-8"))
    doc["decisions"][0].update(kw); yaml.safe_dump(doc, open(p, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)


def _edit_claim(res, cid, **kw):
    p = os.path.join(res, "data", "claims.csv"); rows = list(csv.DictReader(open(p, encoding="utf-8"))); f = list(rows[0])
    for r in rows:
        if r["claim_id"] == cid: r.update(kw)
    w = csv.DictWriter(open(p, "w", encoding="utf-8", newline=""), fieldnames=f, lineterminator="\n"); w.writeheader(); w.writerows(rows)


DATA_CASES = [  # (label, yaml edits, claim edits, expected error fragment)
    ("survey sample becomes a city percentage", {"open_question": "About 7 per cent of Delhi's workers were paid."}, {}, "contains a figure"),
    ("0/5 rewritten as 0/75", {"records_note": "None of the 75 workers surveyed had been paid."}, {}, "contains a figure"),
    ("aggregate board payment becomes confirmed receipt", {"receipt_claim_ids": ["C043"], "reported_payment_claim_ids": [], "fingerprints": {"C043": "x"}}, {}, "not a direct observation of receipt"),
    ("payment rule (registration, eligibility) becomes receipt", {"receipt_claim_ids": ["C040"], "rule_claim_ids": [], "fingerprints": {"C040": "x"}}, {}, "not a direct observation of receipt"),
    ("approved budget becomes receipt", {"receipt_claim_ids": ["C120"], "fingerprints": {"C120": "x"}}, {}, "not a direct observation of receipt"),
    ("funding recommendation becomes a measured improvement", {"evaluated_effect_claim_ids": ["C040"]}, {}, "not an evaluation"),
    ("funding note claims an effect", {"funding_note": "Funding this will increase payment."}, {}, "claims an effect"),
    ("string match overrides a partial review", {"problem_claim_ids": ["C039", "C101"]}, {}, "partial review"),
    ("derived claim shown as an observed fact", {"problem_claim_ids": ["C044"]}, {}, "derived synthesis"),
    ("dated rule from another jurisdiction", {"rule_claim_ids": ["C122"]}, {}, "outside the decision's scope"),
    ("dated rule described as current", {"scope_note": "Delhi construction closures; the rule is currently in force."}, {}, "describes a rule as current"),
    ("transport inventory share becomes measured exposure", {"receipt_claim_ids": ["C028"], "fingerprints": {"C028": "x"}}, {}, "not a direct observation of receipt"),
    ("forecast or model becomes an observation", {"receipt_claim_ids": ["C417"], "fingerprints": {"C417": "x"}}, {}, "not a direct observation of receipt"),
    ("a repeated source counted as independent studies", {"records_note": "Two independent surveys agree."}, {}, "counts sources"),
    ("changed claim leaves a stale statement", {}, {"C042": {"claim": "Edited fixture text (never published)."}}, "changed since review"),
    ("withdrawn claim leaves a stale statement", {}, {"C042": {"status": "withdrawn"}}, "is withdrawn"),
    ("provisional record shown as verified", {}, {"C042": {"status": "provisional"}}, "not read"),
    ("post-cutoff signal shown as evidence", {"records_note": "See sig-85fa178ea7f6 for the latest."}, {}, "cites a signal"),
    ("cohort filters out initially unregistered workers", {"cohort_note": "Count registered workers who received help and were paid."}, {}, "without active registration"),
    ("design not labelled as proposed", {"design_note": "Offer help at some sites first."}, {}, "not labelled as proposed"),
    ("one spokesperson treated as several federations", {"problem_claim_ids": ["C039", "C102"]}, {}, "not_located review"),
    ("plural attribution in authored text", {"records_note": "Worker federations say boards rarely register workers."}, {}, "plural attribution"),
    ("lever does not target the edge", {"edge_ids": ["E28", "E01"]}, {}, "does not target"),
]


def self_test():
    fails = 0
    for label, y, cl, want in DATA_CASES:
        tmp, res = _scratch()
        try:
            if y: _edit_yaml(res, **y)
            for cid, kw in cl.items(): _edit_claim(res, cid, **kw)
            ds, errs = DEC.load(res, CUTOFF)
            ok = any(want in e for e in errs) and ds and not ds[0]["_published"]
            print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  (errors: {errs[:3]})")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    # loader derives one source entry when two receipt observations share a source
    tmp, res = _scratch()
    try:
        p = os.path.join(res, "data", "claims.csv"); rows = list(csv.DictReader(open(p, encoding="utf-8")))
        twin = dict(next(r for r in rows if r["claim_id"] == "C042")); twin["claim_id"] = "C999"
        rows.append(twin); w = csv.DictWriter(open(p, "w", encoding="utf-8", newline=""), fieldnames=list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows(rows)
        for f, key in (("claim-passages.csv", "claim_id"), ("passage-reviews.csv", "claim_id")):
            q = os.path.join(res, "data", f); rr = list(csv.DictReader(open(q, encoding="utf-8")))
            t = dict(next(r for r in rr if r[key] == "C042")); t[key] = "C999"; rr.append(t)
            w = csv.DictWriter(open(q, "w", encoding="utf-8", newline=""), fieldnames=list(rr[0]), lineterminator="\n"); w.writeheader(); w.writerows(rr)
        _edit_yaml(res, receipt_claim_ids=["C042", "C999"], fingerprints={"C042": DEC.fingerprint(twin["claim"]), "C999": DEC.fingerprint(twin["claim"])})
        ds, errs = DEC.load(res, CUTOFF)
        ok = not errs and [s["source_id"] for s in ds[0]["_sources"]] == ["S017"]
        print(("ok   " if ok else "MISS ") + "repeated source listed once, not as two sources" + ("" if ok else f" {errs} {[s['source_id'] for s in ds[0]['_sources']]}")); fails += not ok
    finally:
        shutil.rmtree(tmp)
    # built-output faults on a copy of the real build
    dist0 = os.path.join(ROOT, "site", "dist")
    if not os.path.isdir(dist0):
        print("SKIP built-output faults: site/dist not built"); return 1 if fails else 0
    ds, errs = DEC.load(os.path.join(ROOT, "research"), CUTOFF)
    d = ds[0]; a = d["anchor"]; own = f"what-works/{d['intervention_id']}.html"
    def dist_case(label, mutate, want):
        nonlocal fails
        tmp = tempfile.mkdtemp(prefix="ca-decd-"); dist = os.path.join(tmp, "dist")
        shutil.copytree(dist0, dist, ignore=shutil.ignore_patterns("signals", "organisations", "places"))
        try:
            mutate(dist)
            e = check_dist(ds, dist, os.path.join(ROOT, "research"))
            ok = any(want in x for x in e)
            print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  (errors: {e[:3]})")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    def sub(dist, rel, a_, b_, count=1):
        p = os.path.join(dist, rel); t = open(p, encoding="utf-8").read(); assert a_ in t, (rel, a_[:40]); open(p, "w", encoding="utf-8").write(t.replace(a_, b_, count))
    dist_case("anchor works at localhost root but fails at /clean-air/", lambda D: sub(D, own, 'href="../evidence/gaps.html#G2"', 'href="/evidence/gaps.html#G2"'), "root-relative")
    dist_case("missing anchor in the target page", lambda D: sub(D, "evidence/gaps.html", '<tr id="G2">', '<tr id="G2x">'), "anchor #G2 missing")
    dist_case("unrelated shared-claim match renders the decision elsewhere",
              lambda D: sub(D, "what-works/entitlement-enrolment.html", "<h2>Operating requirements</h2>", f'<section id="{a}"></section><h2>Operating requirements</h2>'), "unbound page")
    dist_case("limitations lost in llms-full.txt", lambda D: sub(D, "llms-full.txt", d["scope_note"], "", 99), "scope_note lost")
    dist_case("0/5 rewritten as 0/75 on the page", lambda D: sub(D, own, "none of those five had received", "none of the 75 had received"), "differs from the register")
    dist_case("gap page loses the return link", lambda D: sub(D, "evidence/gaps.html", f"#{a}", "#elsewhere"), "does not link back")
    dist_case("pack mixes the proposed check into evidence",
              lambda D: sub(D, "packs/interventions/livelihood-social-protection.json", '"editorial_next_steps": {', '"proposed_check": "x", "editorial_next_steps": {'), "mixes editorial")
    # withdrawal end to end: a scratch research copy with C042 withdrawn, built into a scratch dist
    tmp = tempfile.mkdtemp(prefix="ca-decw-"); res = os.path.join(tmp, "research"); dist = os.path.join(tmp, "dist")
    try:
        shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "__pycache__"))
        os.makedirs(os.path.join(res, "exports"))
        for f in os.listdir(os.path.join(ROOT, "research", "exports")):
            if f.endswith(".md"): shutil.copy(os.path.join(ROOT, "research", "exports", f), os.path.join(res, "exports", f))
        _edit_claim(res, "C042", status="withdrawn")
        with open(os.path.join(res, "data", "corrections.csv"), "a", encoding="utf-8") as f:
            f.write("CRTEST,2026-12-22,claim,C042,withdrawn,Fixture: earlier wording,,Fixture withdrawal for a test (never published),,\n")
        env = dict(os.environ, CLEAN_AIR_RESEARCH=res, CLEAN_AIR_DIST=dist)
        out = subprocess.run([sys.executable, os.path.join(ROOT, "site", "build.py")], env=env, capture_output=True, text=True)
        if out.returncode: print("MISS withdrawal build failed", out.stderr[-800:]); fails += 1
        else:
            ds2, e2 = DEC.load(res, CUTOFF)
            e3 = check_dist(ds2, dist, res)
            held = ds2 and not ds2[0]["_published"] and any("is withdrawn" in x for x in e2)
            ok = held and not e3
            print(("ok   " if ok else "MISS ") + "withdrawn claim: decision held and absent from page, mirror, gap, lever, packs and llms-full" + ("" if ok else f"  {e2[:2]} {e3[:3]}")); fails += not ok
    finally:
        shutil.rmtree(tmp)
    total = len(DATA_CASES) + 1 + 7 + 1
    print(f"decisions self-test: {total - fails} of {total} injected faults caught")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    res = args[0] if args else os.environ.get("CLEAN_AIR_RESEARCH", os.path.join(ROOT, "research"))
    dist = args[1] if len(args) > 1 else os.environ.get("CLEAN_AIR_DIST", os.path.join(ROOT, "site", "dist"))
    ds, errs = check(res, dist)
    for e in errs: print("ERROR", e)
    print(f"decisions: {len(ds)} decision(s), {sum(1 for d in ds if d['_published'])} published, {len(errs)} errors")
    sys.exit(1 if errs else 0)
