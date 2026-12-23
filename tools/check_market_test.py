#!/usr/bin/env python3
"""Check the market test records (OW-01: India organic waste, markets page #market-test) and their built pages.

Rules (each has a failing fixture in --self-test):
  schema        every finding names claims, basis, scope, what it shows, its limit and the next question; routes link to real what-works pages
  evidence      cited claims exist, are not withdrawn, and (after C222) have a located passage; held or withdrawn evidence never reaches a case
  forecast      a claim stating capacity, expected output or a planned purchase sits only in a finding whose basis is 'forecast', and that
                finding never describes performance
  repeat sale   no finding, route or demand note presents a sale or a planned purchase as a repeat paid sale
  unpaid work   the calculator warns on zero labour (Python and JS); no text calls a route profitable or viable
  baseline      with an unknown methane baseline, the methane and air text and the built section carry no emission quantity
  geography     findings use Indian evidence only; non-Indian records appear only under 'contrast'; the Dhaka landfill gap (G25) is never used
  duplicates    two findings resting on the same outlet for the same place declare it (same_outlet_as), so one outlet is never counted twice
  calculator    the shared formula reproduces the synthetic test vectors in Python and in the browser script (via node when present)
  pages         anchor, heading, illustrative label, worked example, entry and return links, script scoped to one page, static fallback,
                Markdown mirror carries the static content and no calculator controls
  OW-02 rules (renewal decision):
  field sheet   the output question splits sale and on-site use as labelled alternatives; metering is never offered as proof of payment;
                an avoided expense is kept apart from cash received; absence is worded as "we did not find ... in the sources reviewed"
  stress        the fictional stress test reconciles mass (no transformed tonnes counted as disposal or emissions), the balances, the
                difference and the break-even fees; first-mile costs sit inside labour and other costs (no double counting); per accepted
                tonne is undefined at zero acceptance; cash on payday keeps receipts apart from invoices; a wage cut is never an efficiency gain
  trace         each dated row has claims, a basis and what it cannot show; a later row from an outlet already used declares it; no row
                infers continuous operation or a cause
  failures      five failure states, each cell marked proposed, rule text or reported; rule text cites a legal-text claim
  methane+      no emission quantity in the service trace with an unknown baseline; map links exist and carry the no-local-health caution
  entry         the Places page (one choice from home) links to the market test
Usage: python3 tools/check_market_test.py [--self-test]
"""
import copy, csv, os, re, shutil, subprocess, sys, tempfile
import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import market_test as MT

BASES = {"legal-text", "government-account", "case-page", "organisation-reported", "journalism-snapshot", "national-analysis", "forecast", "method"}
FORECAST = re.compile(r"(?i)\b(expected to|will (purchase|produce|be)|has a capacity|capacity to treat|would be generated|planned)\b")
PERFORM = re.compile(r"(?i)\b(produced|operat(es|ed|ing)\b|achieved|delivered|bought|purchased|runs at|ran at|utilisation of)\b")
REPEAT = re.compile(r"(?i)\brepeat(ed)?\s+(paid\s+)?(sale|sales|purchase|purchases|payment|payments|buyer|buyers|order|orders)\b")
PROFIT = re.compile(r"(?i)\b(profitab\w*|commercially viable|financially viable|viable business)\b")
EMISSION = re.compile(r"(?i)\d[\d,.]*\s*(t|tonnes?|tons?|kg|kt|mt)\s*(of\s+)?(co2e?|co2-equivalent|ch4|methane|carbon)\b|\btco2e?\b")
NON_INDIA = re.compile(r"(?i)\b(bangladesh|dhaka|nepal|kathmandu|indonesia|jakarta|faridpur|jashore|barguna|sakhipur)\b")
VECTORS = [({"T": 100, "a": 0.9, "y": 0.2, "u": 1, "p": 4000, "f": 1000, "L": 80000, "O": 65000}, 90, 18, 17000, 811.11),
           ({"T": 100, "a": 0.9, "y": 0.2, "u": 0.5, "p": 4000, "f": 1000, "L": 80000, "O": 65000}, 90, 9, -19000, 1211.11)]


def rd(p):
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def records(res):
    """Yield (country, theme, edition dict, market test dict) for every edition with a market test."""
    reg = yaml.safe_load(open(os.path.join(res, "themes", "themes.yml"), encoding="utf-8"))
    for c in reg["countries"]:
        for t in reg["themes"]:
            d = os.path.join(res, "themes", c, t)
            p = os.path.join(d, "edition.yml")
            if not os.path.exists(p): continue
            ed = yaml.safe_load(open(p, encoding="utf-8"))
            if ed.get("market_test"):
                yield c, t, ed, yaml.safe_load(open(os.path.join(d, ed["market_test"]), encoding="utf-8"))


def texts(mt):
    """Every reader-facing string in the record, with a label."""
    out = [("answer", mt.get("answer", "")), ("demand_example", mt.get("demand_example", "")), ("money_note", mt.get("money_note", ""))]
    for f in mt.get("findings", []) + mt.get("contrast", []):
        for k in ("title", "shows", "scope", "limit", "decision", "next_question"):
            out.append((f"{f.get('id')}.{k}", str(f.get(k, ""))))
    for r in mt.get("routes", []):
        for k, _ in mt.get("route_rows", []):
            out.append((f"route {r.get('id')}.{k}", str(r.get(k, ""))))
    for s in mt.get("sequence", []):
        for k in ("material", "cash", "responsibility", "open_question"):
            out.append((f"step {s.get('step')}.{k}", str(s.get(k, ""))))
    return out


def check_record(res, c, t, ed, mt):
    errs = []
    tag = f"{c}/{t}"
    data = os.path.join(res, "data")
    claims = {r["claim_id"]: r for r in rd(os.path.join(data, "claims.csv"))}
    sources = {r["source_id"]: r for r in rd(os.path.join(data, "sources.csv"))}
    passages = {r["claim_id"]: r for r in rd(os.path.join(data, "claim-passages.csv"))}
    ints = {r["int_id"] for r in rd(os.path.join(data, "interventions.csv"))}
    for k in ("anchor", "heading", "lead", "lead_label", "answer", "findings", "routes", "calculator", "methane_steps", "field_sheet"):
        if not mt.get(k): errs.append(f"schema: {tag} market test lacks {k}")
    if "illustrative" not in str(mt.get("lead_label", "")).lower(): errs.append(f"schema: {tag} lead is not labelled illustrative")
    if len(mt.get("field_sheet", [])) != 6: errs.append(f"schema: {tag} field sheet has {len(mt.get('field_sheet', []))} questions, not six")
    cited_all = []
    for grp in ("findings", "contrast"):
        for f in mt.get(grp, []) or []:
            fid = f.get("id", "?")
            for k in ("id", "title", "claim_ids", "basis", "scope", "shows", "limit", "next_question"):
                if not f.get(k): errs.append(f"schema: {tag} {grp} {fid} lacks {k}")
            if f.get("basis") not in BASES: errs.append(f"schema: {tag} {fid} basis '{f.get('basis')}' is not one of {sorted(BASES)}")
            cids = f.get("claim_ids") or []
            cited_all += cids
            # geography
            for x in cids:
                geo = claims.get(x, {}).get("geography", "")
                if grp == "findings" and NON_INDIA.search(geo):
                    errs.append(f"geography: {tag} finding {fid} uses {x} ({geo}) as Indian evidence; move it to contrast")
                if grp == "contrast" and not NON_INDIA.search(geo):
                    errs.append(f"geography: {tag} contrast {fid} cites {x} ({geo}), which is not regional contrast")
            if grp == "contrast" and "contrast" not in f.get("title", "").lower():
                errs.append(f"geography: {tag} contrast {fid} is not labelled as contrast")
            # forecast
            fc = [x for x in cids if FORECAST.search(claims.get(x, {}).get("claim", ""))]
            if fc and f.get("basis") != "forecast":
                errs.append(f"forecast: {tag} {fid} cites plans or expected output ({', '.join(fc)}) under basis '{f.get('basis')}'")
            if f.get("basis") == "forecast":
                m = PERFORM.search(f.get("shows", "") + " " + f.get("title", ""))
                if m: errs.append(f"forecast: {tag} {fid} describes performance ('{m.group(0)}') from a forecast")
    # claims cited anywhere
    for s in mt.get("sequence", []): cited_all += s.get("claim_ids") or []
    for r in mt.get("routes", []): cited_all += r.get("claim_ids") or []
    for k in ("demand_example_claims", "methane_metric_claims", "methane_tool_claims", "air_claims", "worker_claims"):
        cited_all += mt.get(k) or []
    for x in dict.fromkeys(cited_all):
        cl = claims.get(x)
        if not cl: errs.append(f"evidence: {tag} cites unknown claim {x}"); continue
        if cl["status"] == "withdrawn": errs.append(f"evidence: {tag} cites withdrawn claim {x}")
        elif cl["status"] != "read": errs.append(f"evidence: {tag} cites {x} with status {cl['status']}")
        if int(x[1:]) > 222 and passages.get(x, {}).get("verification_state") != "passage_found":
            errs.append(f"evidence: {tag} {x} has no located passage")
    if "G25" in str(mt): errs.append(f"geography: {tag} uses G25 (Dhaka landfill methane) in the Indian market test")
    # duplicates: two findings on the same place resting on the same outlet
    seen = {}
    for f in mt.get("findings", []):
        pubs = {sources.get(s, {}).get("publisher", "") for x in f.get("claim_ids", []) for s in claims.get(x, {}).get("source_ids", "").split(";") if s}
        for pub in pubs:
            key = (f.get("place"), pub)
            if key in seen and seen[key] != f["id"]:
                if f.get("same_outlet_as") != seen[key]:
                    errs.append(f"duplicates: {tag} {f['id']} and {seen[key]} rest on the same outlet ({pub}) for {f.get('place')} without same_outlet_as")
            else:
                seen.setdefault(key, f["id"])
    # repeat sale / profitability
    for lbl, txt in texts(mt):
        m = REPEAT.search(txt)
        absence = lbl.endswith(("limit", "next_question", "open_question"))   # limits and questions may name what no record shows
        if m and lbl != "answer" and not absence:
            errs.append(f"repeat sale: {tag} {lbl} presents '{m.group(0)}' as a finding")
        if lbl == "answer" and m and not re.search(r"(?i)none of them shows[^.]*repeat", txt):
            errs.append(f"repeat sale: {tag} short answer mentions '{m.group(0)}' without saying no record shows it")
        m = PROFIT.search(txt)
        if m: errs.append(f"unpaid work: {tag} {lbl} calls a route '{m.group(0)}'")
    if mt.get("demand_example") and FORECAST.search(" ".join(claims.get(x, {}).get("claim", "") for x in mt.get("demand_example_claims", []))):
        if not re.search(r"(?i)not reported|planned|committed", mt["demand_example"]):
            errs.append(f"forecast: {tag} demand example presents a planned purchase as a purchase")
    # routes
    for r in mt.get("routes", []):
        if r.get("what_works") not in ints: errs.append(f"schema: {tag} route {r.get('id')} links unknown what-works page {r.get('what_works')}")
        for k, _ in mt.get("route_rows", []):
            if not r.get(k): errs.append(f"schema: {tag} route {r.get('id')} lacks {k}")
    if mt.get("air_link") and mt["air_link"] not in ints: errs.append(f"schema: {tag} air link {mt['air_link']} unknown")
    # baseline
    if mt.get("methane_baseline") == "unknown":
        if "methane_result" in mt: errs.append(f"baseline: {tag} gives a methane result with an unknown baseline")
        for lbl in ("methane_caption", "methane_tool_note", "air_note"):
            if EMISSION.search(str(mt.get(lbl, ""))): errs.append(f"baseline: {tag} {lbl} carries an emission quantity with an unknown baseline")
        for s in mt.get("methane_steps", []):
            if EMISSION.search(s): errs.append(f"baseline: {tag} methane step carries an emission quantity: {s[:60]}")
        if EMISSION.search(str(mt.get("methane_metric_note", ""))): errs.append(f"baseline: {tag} metric note carries an emission quantity")
    # unpaid work in the calculator
    calc = mt.get("calculator", {})
    if not any("unpaid" in x.lower() for x in calc.get("cautions", [])): errs.append(f"unpaid work: {tag} calculator cautions omit the zero-labour warning")
    ex = dict(calc.get("example_a", {}), L=0)
    if not any("unpaid" in n.lower() for n in MT.compute(ex).get("notes", [])): errs.append("unpaid work: the formula gives no warning when labour is zero")
    errs += check_ow2(res, tag, mt, claims, sources)
    return errs


METER = re.compile(r"(?i)\bmeter")
PAYWORD = re.compile(r"(?i)\b(sale|sold|paid|invoice|payment)")
ABSENCE = re.compile(r"(?i)\b(none of these records is public|no public answer|not public|nowhere public|not stated in any record)\b")
CONTINUOUS = re.compile(r"(?i)\b(continuous(ly)?|ever since|throughout|has (run|operated) since|without (a )?(break|interruption))\b")
CAUSE = re.compile(r"(?i)\b(because|caused by|due to|as a result of|led to)\b")
WAGE_GAIN = re.compile(r"(?i)\b(wage|pay)\s*cuts?\b[^.]*\befficien")
HEALTHY = re.compile(r"(?i)\b(protects? health|saves? lives|improves? (local )?air|reduces? (asthma|illness))\b")
OUTCOME = re.compile(r"(?i)(\d+(\.\d+)?\s*(%|per cent)|\b(rose|fell|increased|decreased|doubled|halved) (by|to)\b)")


def check_ow2(res, tag, mt, claims, sources):
    errs = []
    edges = {r["edge_id"] for r in rd(os.path.join(res, "systems-map", "edges.csv"))}
    # field sheet
    fs = mt.get("field_sheet", [])
    alts = [q for q in fs if isinstance(q, dict)]
    if not alts: errs.append(f"field sheet: {tag} no question splits sale and on-site use into labelled alternatives")
    for q in fs:
        parts = [q] if isinstance(q, str) else [q.get("question", "")] + [a.get("text", "") for a in q.get("alternatives", [])]
        for x in parts:
            if METER.search(x) and PAYWORD.search(x) and "cannot show" not in x:
                errs.append(f"field sheet: {tag} metering is offered as proof of a sale or payment: {x[:70]}")
    for q in alts:
        labels = " ".join(a.get("label", "") for a in q.get("alternatives", [])).lower()
        if not ("sold" in labels and "site" in labels): errs.append(f"field sheet: {tag} alternatives are not labelled for sale and on-site use")
        if not re.search(r"(?i)avoided expense.*not cash", q.get("note", "")): errs.append(f"field sheet: {tag} does not separate an avoided expense from cash received")
    for lbl in ("field_sheet_intro", "sequence_caption", "trace_not_found"):
        if ABSENCE.search(str(mt.get(lbl, ""))): errs.append(f"absence: {tag} {lbl} claims records are nowhere public; say we did not find them in the sources reviewed")
    for s in mt.get("sequence", []):
        if ABSENCE.search(str(s.get("responsibility", ""))): errs.append(f"absence: {tag} step {s.get('step')} claims a record does not exist")
    # stress test
    st = mt.get("stress")
    if st:
        r = MT.load_stress_from(mt)
        m, rc, fm, cash = r["mass"], r["recon"], r["fm"], r["cash"]
        if round(m["accepted"] + m["rejected"], 6) != m["collected"]: errs.append(f"stress: {tag} accepted and rejected do not add up to collected")
        if round(m["transformed"] + m["saleable"], 6) != m["accepted"]: errs.append(f"stress: {tag} transformed and saleable tonnes do not add up to accepted")
        if not re.search(r"(?i)(not|none of it is) counted as disposal or as emissions", st.get("transform", "")): errs.append(f"stress: {tag} transformed tonnes are not kept apart from disposal and emissions")
        if round(rc["diff"], 2) != round(m["unsold_b"] * mt["calculator"]["example_a"]["p"], 2): errs.append(f"stress: {tag} the difference between the cases is not the unsold compost")
        if not fm["fits"]: errs.append(f"stress: {tag} first-mile costs exceed labour or other costs (double counting)")
        if r["fm_zero"]["per_accepted"] is not None: errs.append(f"stress: {tag} first-mile cost per accepted tonne is defined at zero acceptance")
        if cash["shortfall"] != max(0, cash["wages"] - cash["available"]): errs.append(f"stress: {tag} cash shortfall does not follow from cash available and wages")
        if any(k == "receipt" and "invoice" in w.lower() for _, w, k, _ in st["cash"]["events"]): errs.append(f"stress: {tag} an invoice is counted as a cash receipt")
        if not (rc["bal_a"] > 0 and cash["shortfall"] > 0): errs.append(f"stress: {tag} the delayed-payment scenario no longer shows a surplus with a cash shortfall")
        a_txt = st.get("absorb", "")
        if WAGE_GAIN.search(a_txt) and "not an efficiency gain" not in a_txt: errs.append(f"stress: {tag} a wage cut is presented as an efficiency gain")
        if "scenario assumption" not in a_txt: errs.append(f"stress: {tag} holding wages fixed is not labelled a scenario assumption")
        if not st.get("excluded"): errs.append(f"stress: {tag} does not say what the balance excludes")
    # trace
    seen_pub = []
    for row in mt.get("trace", []):
        for k in ("event", "what", "claim_ids", "basis", "cannot_show"):
            if not row.get(k): errs.append(f"trace: {tag} row {row.get('event')} lacks {k}")
        if row.get("basis") not in BASES: errs.append(f"trace: {tag} row {row.get('event')} basis unknown")
        w = row.get("what", "")
        if CONTINUOUS.search(w): errs.append(f"trace: {tag} row {row.get('event')} infers continuous operation")
        if CAUSE.search(w): errs.append(f"trace: {tag} row {row.get('event')} states a cause beyond the source")
        ids = set(row.get("claim_ids", []))
        pubs = {sources.get(s, {}).get("publisher", "") for x in ids for s in claims.get(x, {}).get("source_ids", "").split(";") if s}
        for pub, prev_ids in seen_pub:
            if pub in pubs and not (ids & prev_ids) and not row.get("same_outlet"):
                errs.append(f"trace: {tag} row {row.get('event')} uses {pub} again without declaring the same outlet")
        seen_pub += [(p, ids) for p in pubs]
    # failures
    if mt.get("failures"):
        states = {f.get("state") for f in mt["failures"]}
        for need in ("Contaminated load", "Plant downtime", "Buyer takes less", "Delayed municipal payment", "Unsafe load"):
            if need not in states: errs.append(f"failures: {tag} lacks the failure state '{need}'")
        for f in mt["failures"]:
            for k in ("responsible", "pays", "record", "contest", "before_renewal", "basis_note"):
                if not f.get(k): errs.append(f"failures: {tag} {f.get('state')} lacks {k}")
            for k in ("responsible", "pays"):
                if not str(f.get(k, "")).startswith("Proposed"): errs.append(f"failures: {tag} {f.get('state')} {k} is not marked as proposed")
            if f.get("basis_note", "").startswith("Rule text"):
                if not any(claims.get(x, {}).get("source_ids", "") == "S210" for x in f.get("claim_ids", [])):
                    errs.append(f"failures: {tag} {f.get('state')} states rule text without a legal-text claim")
            if f.get("basis_note", "").startswith("Reported") and not f.get("claim_ids"):
                errs.append(f"failures: {tag} {f.get('state')} reports an observation without a claim")
        if len(mt.get("renewal_terms", [])) < 5: errs.append(f"failures: {tag} renewal terms incomplete")
    # buyer path and grant
    if mt.get("buyer_steps"):
        names = [s[0] for s in mt["buyer_steps"]]
        for need in ("Product specification", "Quality test", "Delivered price", "Settlement", "Second order"):
            if need not in names: errs.append(f"buyer: {tag} lacks the step '{need}'")
        if not re.search(r"(?i)temporary.*permanent.*after the grant ends", mt.get("grant_question", "")): errs.append(f"buyer: {tag} grant question does not separate setup cost from deficit")
    # workers
    for row in mt.get("worker_rows", []):
        if OUTCOME.search(" ".join(row)): errs.append(f"workers: {tag} worker measure states an outcome: {row[0]}")
    # methane trace and map links
    if mt.get("methane_baseline") == "unknown":
        for x in mt.get("methane_trace", []) + [mt.get("methane_trace_caption", ""), mt.get("methane_separate", "")]:
            if EMISSION.search(x): errs.append(f"baseline: {tag} methane trace carries an emission quantity with an unknown baseline")
    for e in mt.get("map_links", []):
        if e not in edges: errs.append(f"methane+: {tag} map link {e} does not exist")
    if mt.get("map_links") and "none of them shows" not in mt.get("map_links_caption", ""): errs.append(f"methane+: {tag} map links lack the no-local-health caution")
    for lbl in ("map_links_caption", "methane_separate", "methane_trace_caption"):
        if HEALTHY.search(str(mt.get(lbl, ""))): errs.append(f"methane+: {tag} {lbl} implies a local health or air outcome")
    # profitability wording in new text
    for lbl in ("trace_contrast", "second_city", "grant_question"):
        mm = PROFIT.search(str(mt.get(lbl, "")))
        if mm: errs.append(f"unpaid work: {tag} {lbl} calls a route '{mm.group(0)}'")
    return errs


def check_formula(js_path):
    errs = []
    for v, A, S, bal, be in VECTORS:
        r = MT.compute(v)
        if not r["ok"] or round(r["accepted"], 2) != A or round(r["sold"], 2) != S or round(r["balance"], 2) != bal or round(r["break_even_fee"], 2) != be:
            errs.append(f"calculator: Python formula gives {r} for {v}, expected A={A}, S={S}, balance={bal}, break-even={be}")
    for bad, why in [({"T": None}, "missing"), ({"a": -0.1}, "negative"), ({"u": 1.2}, "above 1"), ({"p": float("inf")}, "finite")]:
        r = MT.compute(dict(VECTORS[0][0], **bad))
        if r["ok"] or not any(why in e for e in r["errors"]): errs.append(f"calculator: Python validation misses a {why} input")
    r = MT.compute(dict(VECTORS[0][0], a=0))
    if not r["ok"] or r["break_even_fee"] is not None: errs.append("calculator: accepted tonnes of zero must leave the break-even fee undefined")
    node = shutil.which("node")
    if node and os.path.exists(js_path):
        prog = ("const m=require(process.argv[1]);const V=JSON.parse(process.argv[2]);const o=V.map(v=>{const r=m.compute(v[0]);"
                "return [r.accepted,r.sold,Math.round(r.balance*100)/100,Math.round(r.break_even_fee*100)/100]});"
                "const z=m.compute(Object.assign({},V[0][0],{L:0})).notes.join(' ');const n=m.compute(Object.assign({},V[0][0],{a:0}));"
                "const bad=['T','a','u','p'].map((k,i)=>m.compute(Object.assign({},V[0][0],{[k]:[null,-0.1,1.2,Infinity][i]})).ok);"
                "console.log(JSON.stringify({o,z,nz:n.break_even_fee,bad}))")
        import json
        vec = json.dumps([[v, A, S, bal, be] for v, A, S, bal, be in VECTORS]).replace("Infinity", "1e999")
        out = subprocess.run([node, "-e", prog, os.path.abspath(js_path), vec], capture_output=True, text=True)
        if out.returncode:
            errs.append(f"calculator: browser script failed under node: {out.stderr.strip()[:200]}")
        else:
            got = json.loads(out.stdout)
            for (v, A, S, bal, be), o in zip(VECTORS, got["o"]):
                if o != [A, S, bal, be]: errs.append(f"calculator: browser script gives {o} for u={v['u']}, expected {[A, S, bal, be]}")
            if "unpaid" not in got["z"].lower(): errs.append("calculator: browser script gives no warning when labour is zero")
            if got["nz"] is not None: errs.append("calculator: browser script gives a break-even fee when nothing is accepted")
            if any(got["bad"]): errs.append("calculator: browser script accepts a missing, negative, above-1 or non-finite input")
    return errs


def check_pages(dist, c, t, ed, mt):
    errs = []
    base = os.path.join(dist, "places", c, t)
    if not os.path.isdir(base): return [f"pages: {c}/{t} not built"]
    page = lambda n: open(os.path.join(base, n), encoding="utf-8").read() if os.path.exists(os.path.join(base, n)) else ""
    mk = page("markets.html")
    anchor = mt["anchor"]
    if f'id="{anchor}"' not in mk: errs.append(f"pages: markets.html lacks the #{anchor} anchor")
    if mt["heading"] not in mk: errs.append("pages: markets.html lacks the market test heading")
    if mt["lead_label"] not in mk: errs.append("pages: markets.html lacks the illustrative label on the lead")
    ra, rb = MT.compute(VECTORS[0][0]), MT.compute(VECTORS[1][0])
    for want in (MT.rupees(abs(ra["balance"])), MT.rupees(ra["break_even_fee"]), MT.rupees(abs(rb["balance"])), MT.rupees(rb["break_even_fee"])):
        if want not in mk: errs.append(f"pages: the static worked example lacks {want}")
    sec = mk[mk.find(f'id="{anchor}"'):] if f'id="{anchor}"' in mk else ""
    meth = sec[sec.find('id="mt-methane"'):sec.find('id="mt-field-sheet"')] if 'id="mt-methane"' in sec else ""
    if EMISSION.search(re.sub(r"<[^>]+>", " ", meth)) and mt.get("methane_baseline") == "unknown":
        errs.append("baseline: the built methane section carries an emission quantity")
    if ed.get("market_test_calculator"):
        tag_ = re.search(r'<div[^>]*\bid="mt-calc"[^>]*>', mk)
        if not tag_ or not re.search(r'\shidden(=""|\s|>)', tag_.group(0)): errs.append("pages: calculator controls are not hidden before the script runs (no static fallback)")
        if "js/market-test.js" not in mk: errs.append("pages: markets.html does not load the calculator script")
    for f in ("index.html", "cases.html", "people.html", "measurement.html", "value-chain.html", "method.html"):
        if "market-test.js" in page(f): errs.append(f"pages: {f} loads the calculator script")
    if ed.get("market_test_links"):
        if f'markets.html#{anchor}' not in page("index.html"): errs.append("pages: index.html has no entry link to the market test")
        for k in mt.get("return_links", {}):
            if f'markets.html#{anchor}' not in page(k + ".html"): errs.append(f"pages: {k}.html has no return link to the market test")
    if mt.get("overview_entry") and ed.get("market_test_links"):
        home = open(os.path.join(dist, "index.html"), encoding="utf-8").read() if os.path.exists(os.path.join(dist, "index.html")) else None
        pl = open(os.path.join(dist, "places", "index.html"), encoding="utf-8").read() if os.path.exists(os.path.join(dist, "places", "index.html")) else ""
        if home is not None and 'href="places/index.html"' not in home: errs.append("entry: the home page no longer links to Places")
        if f"{c}/{t}/markets.html#{anchor}" not in pl: errs.append("entry: the Places page has no link to the market test (two choices from home)")
    if mt.get("trace") and 'id="mt-trace"' not in mk: errs.append("pages: markets.html lacks the dated trace")
    if mt.get("stress"):
        for want in ("36,000", "53,000"):
            if want not in mk: errs.append(f"pages: the stress test lacks {want}")
    md = page("markets.md")
    if md:
        if mt["heading"] not in md or "field sheet" not in md.lower(): errs.append("pages: markets.md mirror lacks the market test or its field sheet")
        if "Try your own numbers" in md or "Load the example" in md: errs.append("pages: markets.md mirror carries calculator controls")
    else:
        errs.append("pages: markets.md mirror missing")
    for root, _, fs in os.walk(dist):
        for fn in fs:
            if fn.endswith(".html") and os.path.join(root, fn) != os.path.join(base, "markets.html"):
                if 'id="market-test"' in open(os.path.join(root, fn), encoding="utf-8", errors="ignore").read():
                    errs.append(f"pages: {os.path.relpath(os.path.join(root, fn), dist)} duplicates the market test section")
    return errs


def check(res, dist, js):
    errs = []
    n = 0
    for c, t, ed, mt in records(res):
        n += 1
        errs += check_record(res, c, t, ed, mt)
        if dist: errs += check_pages(dist, c, t, ed, mt)
    errs += check_formula(js)
    return errs, n


def self_test():
    res0, dist0 = os.path.join(ROOT, "research"), os.path.join(ROOT, "site", "dist")
    js0 = os.path.join(ROOT, "site", "static", "js", "market-test.js")
    base_errs, _ = check(res0, dist0, js0)
    if base_errs:
        print("self-test needs a clean tree first:", *base_errs[:5], sep="\n  "); return 1
    mtp = os.path.join(res0, "themes", "india", "organic-waste", "market-test.yml")
    MT0 = yaml.safe_load(open(mtp, encoding="utf-8"))
    ok_all = []

    def fault(name, edit_mt=None, edit_csv=None, edit_dist=None, edit_js=None, expect=""):
        tmp = tempfile.mkdtemp(prefix="mt-test-")
        try:
            res = os.path.join(tmp, "research")
            shutil.copytree(os.path.join(res0, "themes"), os.path.join(res, "themes"))
            shutil.copytree(os.path.join(res0, "data"), os.path.join(res, "data"))
            mt = copy.deepcopy(MT0)
            if edit_mt: edit_mt(mt)
            yaml.safe_dump(mt, open(os.path.join(res, "themes", "india", "organic-waste", "market-test.yml"), "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
            if edit_csv: edit_csv(os.path.join(res, "data"))
            dist = None
            if edit_dist:
                dist = os.path.join(tmp, "dist")
                os.makedirs(os.path.join(dist, "places", "india"))
                shutil.copytree(os.path.join(dist0, "places", "india", "organic-waste"), os.path.join(dist, "places", "india", "organic-waste"))
                edit_dist(os.path.join(dist, "places", "india", "organic-waste"))
            js = js0
            if edit_js:
                js = os.path.join(tmp, "market-test.js"); open(js, "w").write(edit_js(open(js0).read()))
            errs, _ = check(res, dist, js)
            hit = [e for e in errs if expect in e]
            ok = bool(hit)
            ok_all.append(ok)
            print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f" (errors: {errs[:3]})"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def find(mt, fid): return next(f for f in mt["findings"] + mt.get("contrast", []) if f["id"] == fid)

    def set_csv(path, cid, col, val):
        rows = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
        hdr = list(rows[0].keys())
        for r in rows:
            if r["claim_id"] == cid: r[col] = val
        w = csv.DictWriter(open(path, "w", encoding="utf-8", newline=""), fieldnames=hdr); w.writeheader(); w.writerows(rows)

    fault("forecast mistaken for performance (basis)", lambda m: find(m, "indore-terms").update(basis="government-account"), expect="forecast:")
    fault("forecast mistaken for performance (wording)", lambda m: find(m, "indore-terms").update(shows="The plant produced 17,000 kg of gas a day."), expect="forecast:")
    fault("sale mistaken for repeat payment", lambda m: find(m, "bowenpally-2023").update(shows="The market has a repeat buyer for its electricity."), expect="repeat sale:")
    fault("demand example drops the planned label", lambda m: m.update(demand_example="The municipal corporation buys half of the gas for city buses."), expect="forecast:")
    fault("unpaid work mistaken for profitability", lambda m: m["routes"][1].update(money_kind="Product sale; a profitable route"), expect="unpaid work:")
    fault("zero-labour caution removed", lambda m: m["calculator"].update(cautions=[x for x in m["calculator"]["cautions"] if "unpaid" not in x.lower()]), expect="unpaid work:")
    fault("unknown baseline yields a number (step)", lambda m: m["methane_steps"].append("The market avoids 120 tonnes of CO2e a year."), expect="baseline:")
    fault("unknown baseline yields a number (result field)", lambda m: m.update(methane_result="45 t CH4"), expect="baseline:")
    fault("Bangladesh geography used as Indian evidence", lambda m: find(m, "pune-fees")["claim_ids"].append("C301"), expect="geography:")
    fault("Dhaka landfill gap used for India", lambda m: m["methane_steps"].append("Use the baseline in G25."), expect="geography:")
    fault("duplicate studies counted twice", lambda m: find(m, "bowenpally-2026").pop("same_outlet_as"), expect="duplicates:")
    fault("withdrawn evidence in a case", edit_csv=lambda d: set_csv(os.path.join(d, "claims.csv"), "C427", "status", "withdrawn"), expect="withdrawn claim C427")
    fault("held evidence (no located passage)", edit_csv=lambda d: set_csv(os.path.join(d, "claim-passages.csv"), "C428", "verification_state", "needs_manual_review"), expect="no located passage")
    fault("finding without a limit", lambda m: find(m, "rules-2026").pop("limit"), expect="lacks limit")
    fault("lead not labelled illustrative", lambda m: m.update(lead_label="A market"), expect="illustrative")
    fault("unknown what-works page", lambda m: m["routes"][0].update(what_works="no-such-page"), expect="unknown what-works")
    fault("field sheet not six questions", lambda m: m["field_sheet"].pop(), expect="not six")
    fault("browser formula drifts from Python", edit_js=lambda s: s.replace("var bal = fees + prod - v.L - v.O", "var bal = fees + prod - v.L"), expect="browser script gives")
    fault("browser script accepts a fraction above 1", edit_js=lambda s: s.replace('if (FRAC[k] && x > 1)', 'if (false)'), expect="accepts a missing")
    fault("anchor missing from the built page", edit_dist=lambda d: open(os.path.join(d, "markets.html"), "w").write(open(os.path.join(d, "markets.html")).read().replace('id="market-test"', 'id="mt"')), expect="#market-test anchor")
    fault("return link missing on cases", edit_dist=lambda d: open(os.path.join(d, "cases.html"), "w").write(open(os.path.join(d, "cases.html")).read().replace("markets.html#market-test", "markets.html")), expect="cases.html has no return link")
    fault("no static fallback (controls not hidden)", edit_dist=lambda d: open(os.path.join(d, "markets.html"), "w").write(open(os.path.join(d, "markets.html")).read().replace('hidden="" id="mt-calc"', 'id="mt-calc"')), expect="static fallback")
    fault("calculator controls in the Markdown mirror", edit_dist=lambda d: open(os.path.join(d, "markets.md"), "a").write("\nTry your own numbers\n"), expect="mirror carries calculator")
    # OW-02 faults
    def fs4(m): return next(q for q in m["field_sheet"] if isinstance(q, dict))
    fault("field sheet conflates metering with payment (old wording)", lambda m: m["field_sheet"].__setitem__(3, "Proof of a repeat paid sale, such as two settled invoices to the same buyer, or a metered record of on-site use."), expect="field sheet:")
    fault("field sheet: meter reading offered as proof of sale", lambda m: fs4(m)["alternatives"][1].update(text="A meter log proves the electricity was sold."), expect="metering is offered")
    fault("field sheet: avoided expense merged with cash", lambda m: fs4(m).update(note="A lower bill counts as income."), expect="avoided expense")
    fault("absence worded as nowhere public", lambda m: m.update(field_sheet_intro="None of these records is public for the cases above."), expect="absence:")
    fault("transformed tonnes counted as emissions", lambda m: m["stress"].update(transform="The other 72 tonnes are lost as methane."), expect="stress:")
    fault("first-mile costs double counted", lambda m: m["stress"]["first_mile"].update(crew_rate=400), expect="double counting")
    fault("invoice counted as a cash receipt", lambda m: m["stress"]["cash"]["events"].append(["31 March", "City invoice for service fees", "receipt", 90000]), expect="invoice is counted")
    fault("delayed settlement no longer short (invoice paid early)", lambda m: m["stress"]["cash"].update(opening=200000), expect="surplus with a cash shortfall")
    fault("wage cut called an efficiency gain", lambda m: m["stress"].update(absorb="A wage cut is an efficiency gain that closes the gap."), expect="efficiency gain")
    fault("trace infers continuous operation", lambda m: m["trace"][2].update(what=m["trace"][2]["what"] + " It has run continuously since."), expect="continuous operation")
    fault("trace states a cause beyond the source", lambda m: m["trace"][5].update(what="The plant stopped because the department paid late."), expect="states a cause")
    fault("trace reuses an outlet without saying so", lambda m: m["trace"][6].pop("same_outlet"), expect="without declaring the same outlet")
    fault("failure row presents a term as law", lambda m: m["failures"][0].update(responsible="The law makes the generator pay."), expect="not marked as proposed")
    fault("failure row missing a state", lambda m: m["failures"].pop(3), expect="Delayed municipal payment")
    fault("rule text without a legal-text claim", lambda m: m["failures"][0].update(claim_ids=[]), expect="legal-text claim")
    fault("no baseline yields a number (service trace)", lambda m: m["methane_trace"].append("The market avoids 40 t CH4 a month."), expect="baseline:")
    fault("map links imply local health", lambda m: m.update(map_links_caption="These links show the service protects health."), expect="methane+:")
    fault("map link to a missing edge", lambda m: m["map_links"].append("E999"), expect="does not exist")
    fault("worker measure states an outcome", lambda m: m["worker_rows"][0].__setitem__(1, "Earnings rose by 20 per cent."), expect="workers:")
    fault("grant question merges setup and deficit", lambda m: m.update(grant_question="Can a grant fund the plant?"), expect="grant question")
    fault("Places entry missing", edit_dist=lambda d: open(os.path.join(os.path.dirname(os.path.dirname(d)), "index.html"), "w").write("<p>Places</p>"), expect="entry:")
    print(f"self-test: {sum(ok_all)}/{len(ok_all)} injected faults caught")
    return 0 if all(ok_all) else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    errs, n = check(os.path.join(ROOT, "research"), os.path.join(ROOT, "site", "dist"), os.path.join(ROOT, "site", "static", "js", "market-test.js"))
    for e in errs: print(e)
    print(f"market test: {n} record(s), {len(errs)} error(s)")
    sys.exit(1 if errs else 0)
