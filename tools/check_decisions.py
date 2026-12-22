"""Decision connections: contract checks for research/decisions/decisions.yml and every place a decision is rendered.

Run:  python3 tools/check_decisions.py [research_dir] [dist_dir]
      python3 tools/check_decisions.py --self-test      (injected faults; each must be caught)

Data rules (research/analysis/decisions.py, with research/decisions/vocabulary.yml and relations.yml): every decision
has a known kind; IDs exist; the lever targets each edge; a gap needs a reviewed gap binding; every evidence use is a
declared, typed binding (relation, vocabulary endpoint, exact place crosswalk, the claim's own period, setting, register
locator, limitation, dependency fingerprint); evidence types must fit the endpoint (a total is not receipt, an
inventory is not exposure, an approval is not delivery, a model is not an observation, a secondary report is not
independent confirmation); observations and evaluated effects sit in the target place and period; partial or
not-located reviews, withdrawn, provisional and derived records never bind; authored wording has no figures, em
dashes, imperatives, "current" rules, effect claims, source counts, signal IDs, unbound [Cnnn] references or (for fleet
decisions) payment words; income decisions include people without active registration; designs are labelled proposed.

Built-output rules: each published section appears only on the intervention it binds; its links are relative and every
fragment exists (so it works under /clean-air/); record text equals the claim register in HTML, Markdown and
llms-full.txt, with the scope note, open question and proposed check beside it; stage labels and the missing note
appear for fleet decisions and no payment words or empty headings leak into them; gap and lever pages link back;
pack JSON keeps editorial next steps apart from evidence and types every evidence use; a held decision leaves no
trace in any page, mirror, pack or corpus, and never removes another decision.

These checks are structural. Whether authored prose is a fair reading of the evidence still needs a person.
"""
import yaml
import csv, glob, json, os, re, shutil, subprocess, sys, tempfile
from urllib.parse import urldefrag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import decisions as DEC  # noqa: E402

CUTOFF = "2026-11-22"
PAYMENT_WORDS = re.compile(r"\b(payment|paid|receipt|compensation|registration|registered)\b", re.I)


def section_html(page, anchor):
    m = re.search(rf'<section\b[^>]*\bid="{re.escape(anchor)}"[^>]*>(.*?)</section>', page, re.S)
    return m.group(1) if m else None


def check_dist(ds, dist, res):
    errs = []
    claims = {r["claim_id"]: r for r in csv.DictReader(open(os.path.join(res, "data", "claims.csv"), encoding="utf-8"))}
    pages = {os.path.relpath(p, dist): p for p in glob.glob(os.path.join(dist, "what-works", "*.html"))}
    unlink = lambda s: re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)   # glossary terms become Markdown links in mirrors
    full = unlink(open(os.path.join(dist, "llms-full.txt"), encoding="utf-8").read()) if os.path.exists(os.path.join(dist, "llms-full.txt")) else ""
    norm = lambda s: re.sub(r"\s+", " ", s)
    for d in ds:
        a = d.get("anchor") or ""
        own = f"what-works/{d.get('intervention_id')}.html"
        for rel, p in pages.items():
            if rel != own and f'id="{a}"' in open(p, encoding="utf-8").read():
                errs.append(f"{d['decision_id']}: rendered on unbound page {rel}")
        if not d["_published"]:
            # a held decision leaves no trace anywhere
            needles = [f'#{a}"', d.get("question") or "\x00", d.get("open_question") or "\x00", f'"decision_id": "{d["decision_id"]}"']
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
        # no empty headings: every subheading is followed by content before the next heading
        if re.search(r"</h\d>\s*(<h\d|$)", sec): errs.append(f"{d['decision_id']}: empty subsection in the section")
        text = norm(re.sub(r"<[^>]+>", "", re.sub(r"</(p|li|h\d)>", " ", sec)))   # glossary terms are links inside the prose
        md = unlink(open(pages[own][:-5] + ".md", encoding="utf-8").read()) if os.path.exists(pages[own][:-5] + ".md") else ""
        for x in d["_records"]:
            reg = claims[x["claim_id"]]["claim"]
            if norm(reg) not in text: errs.append(f"{d['decision_id']}: record text for {x['claim_id']} differs from the register on {own}")
            if norm(reg) not in norm(md): errs.append(f"{d['decision_id']}: record text for {x['claim_id']} missing from the Markdown mirror")
            if norm(reg) not in norm(full): errs.append(f"{d['decision_id']}: record text for {x['claim_id']} missing from llms-full.txt")
        fields = ["scope_note", "open_question", "proposed_check"] + (["missing_note"] if d.get("missing_note") else [])
        for f in fields:
            if norm(d[f]) not in norm(full): errs.append(f"{d['decision_id']}: {f} lost from llms-full.txt")
            if norm(d[f]) not in text: errs.append(f"{d['decision_id']}: {f} missing from the section")
            if norm(d[f]) not in norm(md): errs.append(f"{d['decision_id']}: {f} missing from the Markdown mirror")
        if d["_kind"].get("stage_labels"):
            for s in d["_stages"]:
                if f"{s['state_label']}: {s['label']}" not in text: errs.append(f"{d['decision_id']}: stage label '{s['state_label']}: {s['label']}' missing")
            if "Proposed:" not in text: errs.append(f"{d['decision_id']}: proposed stage label missing")
        if d.get("kind") == "fleet_exposure":
            authored = text
            for x in d["_records"]: authored = authored.replace(norm(claims[x["claim_id"]]["claim"]), "")
            m = PAYMENT_WORDS.search(authored)
            if m: errs.append(f"{d['decision_id']}: payment wording leaks into a fleet decision ({m.group(0)})")
        for g in d.get("gap_ids") or []:
            gp = os.path.join(dist, "evidence", "gaps.html")
            row = re.search(rf'<tr id="{g}">(.*?)</tr>', open(gp, encoding="utf-8").read(), re.S) if os.path.exists(gp) else None
            if not row or f'{own.split("/")[-1]}#{a}' not in row.group(1): errs.append(f"{d['decision_id']}: gap {g} does not link back to the decision")
        lp = os.path.join(dist, "systems-map", "levers", f"{d['lever_id']}.html")
        if not os.path.exists(lp) or f'#{a}"' not in open(lp, encoding="utf-8").read(): errs.append(f"{d['decision_id']}: lever page does not link back to the decision")
        seen_in_pack = False
        for pk in glob.glob(os.path.join(dist, "packs", "*", "*.json")):
            j = json.load(open(pk, encoding="utf-8"))
            for x in j.get("decisions", []):
                if x["decision_id"] != d["decision_id"]: continue
                seen_in_pack = True
                if "proposed_check" in x or x.get("editorial_next_steps", {}).get("status") != "proposed, not a finding":
                    errs.append(f"{d['decision_id']}: {os.path.relpath(pk, dist)} mixes editorial next steps with evidence")
                for r in x["records"]:
                    if r["text"] != claims[r["claim_id"]]["claim"]: errs.append(f"{d['decision_id']}: {os.path.relpath(pk, dist)} record text differs from the register")
                for u in x.get("evidence_uses", []):
                    if not (u.get("endpoint") and u.get("relation") and u.get("place") and u.get("period") and u.get("fingerprint")):
                        errs.append(f"{d['decision_id']}: {os.path.relpath(pk, dist)} has an untyped evidence use"); break
        if not seen_in_pack: errs.append(f"{d['decision_id']}: no evidence pack carries the decision")
    return errs


def check(res, dist):
    ds, errs = DEC.load(res, CUTOFF)
    if dist and os.path.isdir(dist): errs += check_dist(ds, dist, res)
    return ds, errs


# ---------- self-test ----------
def _scratch():
    """A scratch copy of the registers with every decision set to published, so fixtures do not depend on whether a
    decision is held in the real selection (a rollback by `status: held` keeps these tests meaningful)."""
    tmp = tempfile.mkdtemp(prefix="ca-dec-")
    res = os.path.join(tmp, "research")
    shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "signals", "report", "themes", "breath-of-change", "__pycache__"))
    p, doc = _doc(res)
    for d in doc["decisions"]: d["status"] = "published"
    _save(p, doc)
    return tmp, res


def _doc(res):
    import yaml
    p = os.path.join(res, "decisions", "decisions.yml")
    return p, yaml.safe_load(open(p, encoding="utf-8"))


def _save(p, doc):
    import yaml
    with open(p, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, allow_unicode=True, sort_keys=False)


def _edit(res, idx=0, **kw):
    p, doc = _doc(res); doc["decisions"][idx].update(kw); _save(p, doc)


def _bind(res, idx, cid, **kw):
    """Edit (or, with _new, append) the binding for cid in decision idx; _drop removes it."""
    p, doc = _doc(res); ev = doc["decisions"][idx].setdefault("evidence", [])
    if kw.pop("_drop", False): ev[:] = [b for b in ev if b["claim"] != cid]
    elif kw.pop("_new", False): ev.append(dict(claim=cid, **kw))
    else:
        for b in ev:
            if b["claim"] == cid: b.update(kw)
    _save(p, doc)


def _csv_edit(res, fname, key, kid, **kw):
    p = os.path.join(res, "data", fname); rows = list(csv.DictReader(open(p, encoding="utf-8"))); f = list(rows[0])
    for r in rows:
        if r[key] == kid: r.update(kw)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=f, lineterminator="\n"); w.writeheader(); w.writerows(rows)


def _yedit(res, rel_path, fn, sort=False):
    """Edit a YAML register in the scratch copy (vocabulary.yml or relations.yml); sort=True rewrites its layout."""
    p = os.path.join(res, "decisions", rel_path); doc = yaml.safe_load(open(p, encoding="utf-8")); fn(doc)
    with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=sort, allow_unicode=True, width=60 if sort else 120)


def _concept(doc, cid):
    return next(c for c in doc["concepts"] if c["id"] == cid)


def _place(res, pid, label, within, geo):
    import yaml
    p = os.path.join(res, "decisions", "vocabulary.yml"); v = yaml.safe_load(open(p, encoding="utf-8"))
    v["places"].append({"id": pid, "label": label, "within": within, "geography_values": [geo]}); _save(p, v)


def _ok_binding(cid, rel, ep, place, period, loc, **kw):
    return dict(_new=True, relation=rel, endpoint=ep, place=place, period=period, setting="fixture", locator=loc, limitation="register", fingerprint="x", **kw)


# (label, decision index, mutate(res), expected error fragment)
DATA_CASES = [
    # D001: income protection
    ("survey sample becomes a city percentage", 0, lambda r: _edit(r, open_question="About 7 per cent of Delhi's workers were paid."), "contains a figure"),
    ("0/5 rewritten as 0/75", 0, lambda r: _edit(r, records_note="None of the 75 workers surveyed had been paid [C040] [C043]."), "contains a figure"),
    ("aggregate board payment becomes confirmed receipt", 0, lambda r: _bind(r, 0, "C043", relation="shows_observation", endpoint="confirmed-receipt"), "cannot show independently confirmed receipt"),
    ("payment rule becomes receipt", 0, lambda r: _bind(r, 0, "C040", relation="shows_observation", endpoint="survey-reported-receipt"), "cannot show survey-reported receipt"),
    ("approved budget becomes receipt", 0, lambda r: _bind(r, 0, "C120", **_ok_binding("C120", "shows_observation", "survey-reported-receipt", "delhi", "2025-06", "")), "partial review"),
    ("secondary report labelled independent confirmation", 0, lambda r: _bind(r, 0, "C042", endpoint="confirmed-receipt"), "secondary report cannot be independently confirmed receipt"),
    ("missing payment observation", 0, lambda r: _bind(r, 0, "C042", _drop=True), "no receipt observation"),
    ("funding judgement becomes an evaluated effect", 0, lambda r: _bind(r, 0, "C040", relation="cites_evaluation", endpoint="evaluated-effect"), "cannot show evaluated effect"),
    ("invented evaluation", 0, lambda r: _bind(r, 0, "C999", **_ok_binding("C999", "cites_evaluation", "evaluated-effect", "delhi", "2025", "Body")), "unknown claim C999"),
    ("funding note claims an effect", 0, lambda r: _edit(r, funding_note="Funding this will increase payment [C038]."), "claims an effect"),
    ("string match overrides a partial review", 0, lambda r: _bind(r, 0, "C101", **_ok_binding("C101", "cites_as_context", "agency-reported-payment", "india", "2023", "Body")), "partial review"),
    ("derived claim shown as an observed fact", 0, lambda r: _bind(r, 0, "C044", **_ok_binding("C044", "cites_as_context", "problem-context", "delhi", "2024", "Body")), "derived synthesis"),
    ("effect from another place", 0, lambda r: (_place(r, "surat", "Surat", ["india", "south-asia"], "Surat, Gujarat"),
                                                _bind(r, 0, "C249", **_ok_binding("C249", "cites_evaluation", "evaluated-effect", "surat", "2019-2021", "", evaluates="registration-compensation", comparator="x"))), "outside the decision's target place"),
    ("effect from the wrong period", 0, lambda r: (_place(r, "connaught-place", "Connaught Place", ["delhi", "delhi-ncr", "india", "south-asia"], "Delhi (Connaught Place)"),
                                                   _bind(r, 0, "C077", **_ok_binding("C077", "cites_evaluation", "evaluated-effect", "connaught-place", "2021-2023", "", evaluates="registration-compensation", comparator="x"))), "outside the target period"),
    ("observation outside the target period", 0, lambda r: _edit(r, target_period="2026"), "outside the target period"),
    ("binding period differs from the claim", 0, lambda r: _bind(r, 0, "C042", period="2025"), "is not the claim's period"),
    ("place matched by substring (Delhi-NCR bound as Delhi)", 0, lambda r: _bind(r, 0, "C039", place="delhi"), "bound to delhi but the claim's geography is delhi-ncr"),
    ("geography without a reviewed crosswalk", 0, lambda r: _bind(r, 0, "C331", **_ok_binding("C331", "cites_as_context", "problem-context", "india", "x", "")), "no reviewed place crosswalk"),
    ("dated rule described as current", 0, lambda r: _edit(r, scope_note="Delhi construction closures; the rule is currently in force."), "describes a rule as current"),
    ("a repeated source counted as independent studies", 0, lambda r: _edit(r, records_note="Two independent surveys agree [C040] [C043]."), "counts sources"),
    ("changed claim wording", 0, lambda r: _csv_edit(r, "claims.csv", "claim_id", "C042", claim="Edited fixture text (never published)."), "changed since review"),
    ("changed register locator", 0, lambda r: _csv_edit(r, "passage-reviews.csv", "claim_id", "C042", passage_pointer="Another section"), "differs from the register"),
    ("changed source date", 0, lambda r: _csv_edit(r, "sources.csv", "source_id", "S017", pub_date="2024-11"), "changed since review"),
    ("changed passage state", 0, lambda r: _csv_edit(r, "claim-passages.csv", "claim_id", "C043", verification_state="needs_manual_review"), "no located passage"),
    ("changed inline reference (C038 in the funding note)", 0, lambda r: _csv_edit(r, "claims.csv", "claim_id", "C038", notes="Fixture note (never published)"), "C038 (cites_as_context, scheme-rule): changed since review"),
    ("withdrawn claim", 0, lambda r: _csv_edit(r, "claims.csv", "claim_id", "C042", status="withdrawn"), "is withdrawn"),
    ("provisional record shown as verified", 0, lambda r: _csv_edit(r, "claims.csv", "claim_id", "C042", status="provisional"), "not read"),
    ("post-cutoff signal shown as evidence", 0, lambda r: _edit(r, records_note="See sig-85fa178ea7f6 for the latest [C040] [C043]."), "cites a signal"),
    ("cohort filters out initially unregistered workers", 0, lambda r: _edit(r, cohort_note="Count registered workers who received help and were paid."), "without active registration"),
    ("design not labelled as proposed", 0, lambda r: _edit(r, design_note="Offer help at some sites first."), "not labelled as proposed"),
    ("claim whose passage review is not_located", 0, lambda r: _bind(r, 0, "C046", **_ok_binding("C046", "cites_as_context", "problem-context", "delhi", "2025-09", "")), "not_located review"),
    ("plural attribution in authored text", 0, lambda r: _edit(r, records_note="Worker federations say boards rarely register workers [C040] [C043]."), "plural attribution"),
    ("lever does not target the edge", 0, lambda r: _edit(r, edge_ids=["E28", "E01"]), "does not target"),
    ("unrelated gap linked because IDs overlap", 0, lambda r: _edit(r, gap_ids=["G2", "G13"]), "no reviewed binding"),
    ("authored reference to an unbound claim", 0, lambda r: _edit(r, records_note="The rule describes the scheme [C040] [C043] [C044]."), "not a declared binding"),
    ("unknown decision kind", 0, lambda r: _edit(r, kind="income_support"), "unknown decision kind"),
    ("wrong kind for the evidence", 0, lambda r: _edit(r, kind="fleet_exposure"), "not allowed for kind fleet_exposure"),
    ("same record bound twice", 0, lambda r: _bind(r, 0, "C042", **_ok_binding("C042", "cites_as_context", "problem-context", "delhi", "2024-12", "Survey findings")), "bound twice"),
    ("endpoint outside the vocabulary", 0, lambda r: _bind(r, 0, "C042", endpoint="payment-confirmed"), "not in the vocabulary"),
    ("map connection offered as evidence", 0, lambda r: _bind(r, 0, "E29", **_ok_binding("E29", "cites_evaluation", "evaluated-effect", "delhi", "2024", "")), "unknown claim E29"),
    # D002: fleet exposure
    ("payment wording in a fleet decision", 1, lambda r: _edit(r, 1, open_question="The records do not tell us whether compensation followed."), "does not belong in a fleet_exposure decision"),
    ("payment record bound to a fleet decision", 1, lambda r: _bind(r, 1, "C042", **_ok_binding("C042", "cites_as_context", "survey-reported-receipt", "delhi", "2024-12", "Survey findings")), "endpoint not allowed for kind fleet_exposure"),
    ("emissions inventory shown as measured exposure", 1, lambda r: _bind(r, 1, "C028", **_ok_binding("C028", "cites_as_context", "in-vehicle-measurement", "delhi", "2015-2018", "para citing three studies")), "cannot show in-vehicle measurement"),
    ("Jakarta apportionment as a local evaluated effect", 1, lambda r: _bind(r, 1, "C133", **_ok_binding("C133", "cites_evaluation", "evaluated-effect", "jakarta", "c.2022 sampling", "Figure 2 (source contributions by season and site)", evaluates="e-bus-fleet-renewal", comparator="x")), "cannot show evaluated effect"),
    ("approval shown as buses in service", 1, lambda r: _bind(r, 1, "C120", **_ok_binding("C120", "cites_as_context", "vehicle-in-service", "south-asia", "2025-06", "")), "partial review"),
    ("model estimate shown as an observation", 1, lambda r: _bind(r, 1, "C235", **_ok_binding("C235", "cites_as_context", "roadside-concentration", "south-asia", "2020-2024", "Overview p. xxxii")), "cannot show roadside concentration"),
    ("no dated measurement", 1, lambda r: _bind(r, 1, "C031", _drop=True), "no dated measurement"),
    ("stage marked observed without a record", 1, lambda r: _edit(r, 1, stages=[{"endpoint": "in-vehicle-measurement", "state": "observed"}, {"endpoint": "personal-exposure", "state": "observed"}]), "marked observed but no binding"),
    ("stale locator on the measurement", 1, lambda r: _bind(r, 1, "C031", locator="Body"), "differs from the register"),
    ("changed measurement claim", 1, lambda r: _csv_edit(r, "claims.csv", "claim_id", "C031", period="2011"), "changed since review"),
    ("broader programme gap linked as a route evaluation", 1, lambda r: _edit(r, 1, gap_ids=["G13"]), "no reviewed binding"),
    # meaning locks: a changed meaning holds only the decisions that use the changed item
    ("meaning of a bound record type changed (scheme rule)", 0, lambda r: _yedit(r, "vocabulary.yml", lambda v: _concept(v, "scheme-rule").update(definition="What a scheme says is paid to everyone affected.")), "meaning of concept:scheme-rule changed"),
    ("admissible evidence widened for a fleet stage (personal exposure)", 1, lambda r: _yedit(r, "vocabulary.yml", lambda v: _concept(v, "personal-exposure")["allowed_evidence_types"].append("journalism")), "meaning of concept:personal-exposure changed"),
    ("qualifier meaning changed (secondary report)", 0, lambda r: _yedit(r, "vocabulary.yml", lambda v: next(q for q in v["qualifiers"] if q["id"] == "secondary_report").update(definition="An independent confirmation.")), "meaning of qualifier:secondary_report changed"),
    ("decision-kind rule changed (fleet banned words)", 1, lambda r: _yedit(r, "relations.yml", lambda v: v["decision_kinds"]["fleet_exposure"]["banned_words"].remove("paid")), "meaning of kind:fleet_exposure changed"),
    ("record-type exclusion dropped (in-vehicle measurement)", 1, lambda r: _yedit(r, "vocabulary.yml", lambda v: _concept(v, "in-vehicle-measurement").update(excludes=[])), "meaning of concept:in-vehicle-measurement changed"),
    ("meaning locks removed", 1, lambda r: _edit(r, 1, semantics={}), "no reviewed meaning locks"),
    ("effect implied without an evaluation", 1, lambda r: _edit(r, 1, open_question="Replacing diesel buses reduced roadside exposure."), "states an effect without an evaluation"),
]


def self_test():
    fails = 0
    total = 0
    for label, idx, mutate, want in DATA_CASES:
        tmp, res = _scratch(); total += 1
        try:
            mutate(res)
            ds, errs = DEC.load(res, CUTOFF)
            other = 1 - idx
            ok = any(want in e for e in errs) and ds and not ds[idx]["_published"] and ds[other]["_published"]
            print(("ok   " if ok else "MISS ") + f"D00{idx + 1}: " + label + ("" if ok else f"  (errors: {errs[:3]})")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    # positive cases: the real selection, a held status, and a fleet decision with no payment record
    tmp, res = _scratch(); total += 1
    try:
        ds, errs = DEC.load(res, CUTOFF)
        ok = not errs and all(d["_published"] for d in ds) and not any(x["concept"]["id"].endswith("receipt") or "payment" in x["concept"]["id"] for x in ds[1]["_bindings"])
        print(("ok   " if ok else "MISS ") + "valid fleet decision without any payment record, and D001 alongside" + ("" if ok else f"  {errs[:3]}")); fails += not ok
        _edit(res, 1, status="held"); ds, errs = DEC.load(res, CUTOFF); total += 1
        ok = not errs and ds[0]["_published"] and not ds[1]["_published"]
        print(("ok   " if ok else "MISS ") + "held status: D002 not published, D001 unaffected" + ("" if ok else f"  {errs[:3]}")); fails += not ok
    finally:
        shutil.rmtree(tmp)
    # meaning locks: layout, aliases, labels and wording case hold nothing; an unused concept's change holds nothing;
    # a shared relation's change holds both decisions
    for label, mutate, want_pub in [
        ("layout, aliases, labels, case and a final full stop changed: both stay published", lambda r: (
            _yedit(r, "vocabulary.yml", lambda v: [c.update(aliases=["x " + c["id"]], label=c["label"].upper()) for c in v["concepts"]]
                   + [_concept(v, "scheme-rule").update(definition=_concept(v, "scheme-rule")["definition"].upper().rstrip(".") + "  ")], sort=True),
            _yedit(r, "relations.yml", lambda v: [x.update(wording=x["wording"] + " (reworded)") for x in v["relations"]], sort=True)), [True, True]),
        ("an unused record type's meaning changed (emissions inventory): both stay published", lambda r:
            _yedit(r, "vocabulary.yml", lambda v: _concept(v, "emissions-inventory").update(definition="A share taken from an inventory.")), [True, True]),
        ("a shared relation's rule changed (context binding): both held", lambda r:
            _yedit(r, "relations.yml", lambda v: next(x for x in v["relations"] if x["id"] == "cites_as_context").update(place_rule="within_target")), [False, False]),
    ]:
        tmp, res = _scratch(); total += 1
        try:
            mutate(res); ds, errs = DEC.load(res, CUTOFF)
            got = [d["_published"] for d in ds]
            ok = got == want_pub and (want_pub != [False, False] or all(any("relation:cites_as_context" in e for e in errs if e.startswith(d["decision_id"])) for d in ds))
            print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  got {got} {errs[:3]}")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    # loader derives one source entry when two record observations share a source
    tmp, res = _scratch(); total += 1
    try:
        p = os.path.join(res, "data", "claims.csv"); rows = list(csv.DictReader(open(p, encoding="utf-8")))
        twin = dict(next(r for r in rows if r["claim_id"] == "C042")); twin["claim_id"] = "C999"
        rows.append(twin)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n"); w.writeheader(); w.writerows(rows)
        for f in ("claim-passages.csv", "passage-reviews.csv"):
            q = os.path.join(res, "data", f); rr = list(csv.DictReader(open(q, encoding="utf-8")))
            t = dict(next(r for r in rr if r["claim_id"] == "C042")); t["claim_id"] = "C999"; rr.append(t)
            with open(q, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rr[0]), lineterminator="\n"); w.writeheader(); w.writerows(rr)
        R = DEC.registers(res)
        fp = DEC.dep_fingerprint(twin, R["passages"]["C999"], R["reviews"]["C999"], [R["sources"]["S017"]])
        _bind(res, 0, "C999", **dict(_ok_binding("C999", "shows_observation", "survey-reported-receipt", "delhi", "2024-12", "Survey findings", qualifiers=["secondary_report"]), fingerprint=fp))
        ds, errs = DEC.load(res, CUTOFF)
        ok = not errs and [s["source_id"] for s in ds[0]["_sources"]] == ["S017"]
        print(("ok   " if ok else "MISS ") + "repeated source listed once, not as two sources" + ("" if ok else f" {errs} {[s['source_id'] for s in ds[0]['_sources']]}")); fails += not ok
    finally:
        shutil.rmtree(tmp)
    # built-output faults on a copy of the real build
    dist0 = os.path.join(ROOT, "site", "dist")
    if not os.path.isdir(dist0):
        print("SKIP built-output faults: site/dist not built"); return 1
    ds, errs = DEC.load(os.path.join(ROOT, "research"), CUTOFF)
    d1, d2 = ds[0], ds[1]
    live = {d["decision_id"]: d["_published"] for d in ds}
    own1 = f"what-works/{d1['intervention_id']}.html"; own2 = f"what-works/{d2['intervention_id']}.html"
    def dist_case(label, mutate, want, needs=("D001",)):
        nonlocal fails, total
        if not all(live.get(x) for x in needs):
            print("skip " + label + f" ({', '.join(needs)} held in the real selection; covered by the end-to-end builds)"); return
        total += 1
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
    dist_case("anchor works at localhost root but fails at /clean-air/", lambda D: sub(D, own1, 'href="../evidence/gaps.html#G2"', 'href="/evidence/gaps.html#G2"'), "root-relative")
    dist_case("missing anchor in the target page", lambda D: sub(D, "evidence/gaps.html", '<tr id="G2">', '<tr id="G2x">'), "anchor #G2 missing")
    dist_case("unrelated shared-claim match renders the decision elsewhere",
              lambda D: sub(D, "what-works/entitlement-enrolment.html", "<h2>Operating requirements</h2>", f'<section id="{d1["anchor"]}"></section><h2>Operating requirements</h2>'), "unbound page")
    dist_case("limitations lost in llms-full.txt", lambda D: sub(D, "llms-full.txt", d1["scope_note"], "", 99), "scope_note lost")
    dist_case("0/5 rewritten as 0/75 on the page", lambda D: sub(D, own1, "none of those five had received", "none of the 75 had received"), "differs from the register")
    dist_case("gap page loses the return link", lambda D: sub(D, "evidence/gaps.html", f"#{d1['anchor']}", "#elsewhere"), "does not link back")
    dist_case("pack mixes the proposed check into evidence",
              lambda D: sub(D, "packs/interventions/livelihood-social-protection.json", '"editorial_next_steps": {', '"proposed_check": "x", "editorial_next_steps": {'), "mixes editorial")
    dist_case("fleet: lever page loses the return link", lambda D: sub(D, f"systems-map/levers/{d2['lever_id']}.html", f"#{d2['anchor']}", "#elsewhere"), "lever page does not link back", needs=("D002",))
    dist_case("fleet: stage label dropped", lambda D: sub(D, own2, "Not known from these records:</strong> Diesel service displaced", "</strong>"), "stage label", needs=("D002",))
    dist_case("fleet: payment words leak into the section", lambda D: sub(D, own2, "move to other routes.", "move to other routes. Workers were paid."), "payment wording leaks", needs=("D002",))
    def empty_missing(D):
        p = os.path.join(D, own2); s = open(p, encoding="utf-8").read()
        s2 = re.sub(r"(What is missing</h\d>).*?(<h\d)", r"\1\n\2", s, count=1, flags=re.S); assert s2 != s
        open(p, "w", encoding="utf-8").write(s2)
    dist_case("fleet: empty subsection card", empty_missing, "empty subsection", needs=("D002",))
    dist_case("fleet: missing note lost from the Markdown mirror", lambda D: sub(D, own2[:-5] + ".md", "new buses can be added while old ones keep running", "x", 9), "missing_note missing from the Markdown mirror", needs=("D002",))
    # end-to-end: one stale dependency per decision, built into a scratch dist (D001 alone, D002 alone, neither)
    def e2e(label, mutate, expect_pub):
        nonlocal fails, total
        total += 1
        tmp = tempfile.mkdtemp(prefix="ca-decw-"); res = os.path.join(tmp, "research"); dist = os.path.join(tmp, "dist")
        try:
            shutil.copytree(os.path.join(ROOT, "research"), res, ignore=shutil.ignore_patterns("exports", "__pycache__"))
            os.makedirs(os.path.join(res, "exports"))
            for f in os.listdir(os.path.join(ROOT, "research", "exports")):
                if f.endswith((".md", ".yml")): shutil.copy(os.path.join(ROOT, "research", "exports", f), os.path.join(res, "exports", f))
            p, doc = _doc(res)
            for d in doc["decisions"]: d["status"] = "published"
            _save(p, doc)
            mutate(res)
            env = dict(os.environ, CLEAN_AIR_RESEARCH=res, CLEAN_AIR_DIST=dist)
            out = subprocess.run([sys.executable, os.path.join(ROOT, "site", "build.py")], env=env, capture_output=True, text=True)
            if out.returncode: print("MISS " + label + ": build failed", out.stderr[-800:]); fails += 1; return
            ds2, e2 = DEC.load(res, CUTOFF)
            e3 = check_dist(ds2, dist, res)
            pub = [x["_published"] for x in ds2]
            ok = pub == expect_pub and not e3
            print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  published={pub} {e2[:2]} {e3[:3]}")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    def withdraw_c042(res):
        _csv_edit(res, "claims.csv", "claim_id", "C042", status="withdrawn")
        with open(os.path.join(res, "data", "corrections.csv"), "a", encoding="utf-8") as f:
            f.write("CRTEST,2026-12-22,claim,C042,withdrawn,Fixture: earlier wording,,Fixture withdrawal for a test (never published),,\n")
    def stale_c031(res):
        _csv_edit(res, "passage-reviews.csv", "claim_id", "C031", passage_pointer="Section 3 (fixture)")
    e2e("withdrawn C042: D001 held and absent everywhere, D002 still renders", withdraw_c042, [False, True])
    e2e("stale C031 locator: D002 held and absent everywhere, D001 still renders", stale_c031, [True, False])
    e2e("both stale: neither renders, no trace left", lambda r: (withdraw_c042(r), stale_c031(r)), [False, False])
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
