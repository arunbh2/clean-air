"""Load and validate research/decisions/decisions.yml (decision connections).

load(research_dir, cutoff_iso) -> (decisions, errors)
  decisions: list of dicts, each the YAML record plus resolved fields:
    _kind (decision-kind config), _int, _lever, _edges, _gaps, _emap (resolved records),
    _bindings (every declared evidence use, resolved: claim row, concept, place, sources, locator, limitation),
    _records (bindings shown under the records heading), _context (the rest), _sources (record sources, de-duplicated),
    _stages (stage labels), _held (reasons; a decision with any reason is not rendered), _published (bool)
  errors: list of strings (rule failures; each also holds its own decision and no other)

The selection file holds IDs, typed bindings and authored wording only. Every figure, claim text, rating and source
shown with a decision is resolved from the canonical registers here, so a corrected or withdrawn claim changes every
view. Concepts come from research/decisions/vocabulary.yml and relation rules from research/decisions/relations.yml.
Nothing is inferred: only declared bindings render, and no relation is derived by chaining others.
Deterministic rules only: semantic accuracy of authored prose still needs a person (see docs/decisions.md).

CLI: python3 research/analysis/decisions.py --fingerprints   (current dependency fingerprints, for a reviewer)
     python3 research/analysis/decisions.py --semantics      (current meaning locks, for a reviewer)
"""
import csv, hashlib, json, os, re, sys

import yaml

# Evidence types that are never an observation of anything (a synthesis of other claims).
NEVER_OBSERVATION = {"derived"}
# Words that would turn a rule, an approval or a total into receipt, or a funding judgement into an effect.
BANNED_AUTHORED = [
    (r"\u2014", "em dash"),
    (r"\b(should|must)\b", "imperative"),
    (r"\b(currently|now in force|in force today|at present)\b", "describes a rule as current"),
    (r"\b(proven|demonstrated|guarantee[sd]?|will (increase|raise|improve|ensure|reduce|lower|cut))\b", "claims an effect"),
    (r"\b(two|three|several|multiple|many) (independent )?(studies|surveys|sources|evaluations)\b", "counts sources in prose"),
    (r"\b(federations|unions) (say|attribute|report)\b", "plural attribution"),
    (r"\bconfirmed receipt\b", "asserts confirmed receipt"),
]
SIG_RE = re.compile(r"\bsig-[0-9a-f]{6,}\b")
REF_RE = re.compile(r"\[(C\d{3}|G\d+|S\d{3})\]")
STAGE_STATES = {"observed": "Observed", "unknown": "Not known from these records", "proposed": "Proposed"}
FP_FIELDS = ("claim", "status", "evidence_type", "geography", "period", "source_ids", "locator", "notes")


def _load(path):
    return list(csv.DictReader(open(path, encoding="utf-8", newline="")))


def fingerprint(text):
    """sha256 (first 12 hex) of a text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def dep_fingerprint(c, passage, review, sources):
    """Fingerprint of everything a rendered evidence use depends on: the claim record, its passage state, its review
    and each cited source's date, URL and access state. Any change holds the decision until a person re-reviews."""
    dep = {"claim": {k: c.get(k, "") for k in FP_FIELDS},
           "passage": passage.get("verification_state", ""),
           "review": [review.get("decision", ""), review.get("passage_pointer", "")],
           "sources": [[s.get("source_id", ""), s.get("pub_date", ""), s.get("url", ""), s.get("access_status", "")] for s in sources]}
    return fingerprint(json.dumps(dep, sort_keys=True, ensure_ascii=False))


# Meaning locks (CA-02B). A reviewer records, per decision, a short hash of the meaning of every concept, relation,
# qualifier and decision kind the decision uses. Only rule-bearing fields count; labels, aliases, glossary links,
# key order, spacing, case and a final full stop do not, so a layout or alias edit holds nothing and a change of
# meaning holds only the decisions that use the changed item. Builds never renew locks.
SEM_FIELDS = {
    "concept": ("definition", "includes", "excludes", "observation", "allowed_evidence_types", "requires", "forbids", "status"),
    "relation": ("subject", "object", "direction", "allowed_kinds", "endpoint_must_be_observation", "place_rule", "period_rule",
                 "requires", "only_endpoints", "may_not_use_endpoints"),
    "qualifier": ("definition",),
    "kind": ("records_endpoints", "record_relation", "allowed_endpoints", "banned_words", "cohort_must_include"),
}


def _sem_norm(v):
    if isinstance(v, str): return re.sub(r"\s+", " ", v).strip().rstrip(".").lower()
    if isinstance(v, (list, tuple)): return sorted(_sem_norm(x) for x in v)
    return v


def semantic_fingerprint(kind_of, rec):
    return fingerprint(json.dumps({f: _sem_norm((rec or {}).get(f)) for f in SEM_FIELDS[kind_of]}, sort_keys=True, ensure_ascii=False))


def semantic_uses(d, R):
    """{ref: meaning hash} for everything this decision's rules depend on (kind, relations, endpoints, stages, qualifiers)."""
    uses = {}
    k = d.get("kind")
    if k in R["kinds"]: uses[f"kind:{k}"] = semantic_fingerprint("kind", R["kinds"][k])
    for b in d.get("evidence") or []:
        rel, con = R["relations"].get(b.get("relation")), R["concepts"].get(b.get("endpoint"))
        if rel: uses[f"relation:{rel['id']}"] = semantic_fingerprint("relation", rel)
        if con: uses[f"concept:{con['id']}"] = semantic_fingerprint("concept", con)
        qs = set(b.get("qualifiers") or []) | {q for q in ((rel or {}).get("requires") or []) + ((con or {}).get("requires") or []) + ((con or {}).get("forbids") or []) if q in R["qualifiers"]}
        for q in qs:
            if q in R["qualifiers"]: uses[f"qualifier:{q}"] = semantic_fingerprint("qualifier", R["qualifiers"][q])
    for s in d.get("stages") or []:
        con = R["concepts"].get(s.get("endpoint"))
        if con: uses[f"concept:{con['id']}"] = semantic_fingerprint("concept", con)
    return dict(sorted(uses.items()))


def _split(s):
    return [x.strip() for x in re.split(r"[;,]", s or "") if x.strip()]


def years(s):
    """(first, last) year found in a period string, or None. 'c.2010' -> (2010, 2010); '2015-2023' -> (2015, 2023)."""
    ys = [int(y) for y in re.findall(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", s or "")]
    return (min(ys), max(ys)) if ys else None


def registers(res):
    D = os.path.join(res, "data"); SM = os.path.join(res, "systems-map"); DD = os.path.join(res, "decisions")
    R = {
        "claims": {r["claim_id"]: r for r in _load(os.path.join(D, "claims.csv"))},
        "sources": {r["source_id"]: r for r in _load(os.path.join(D, "sources.csv"))},
        "passages": {r["claim_id"]: r for r in _load(os.path.join(D, "claim-passages.csv"))},
        "reviews": {r["claim_id"]: r for r in _load(os.path.join(D, "passage-reviews.csv"))},
        "ints": {r["int_id"]: r for r in _load(os.path.join(D, "interventions.csv"))},
        "gaps": {r["gap_id"]: r for r in _load(os.path.join(D, "evidence-gaps.csv"))},
        "emap": {r["map_id"]: r for r in _load(os.path.join(D, "evidence-map.csv"))},
        "edges": {r["edge_id"]: r for r in _load(os.path.join(SM, "edges.csv"))},
        "levers": {r["lever_id"]: r for r in _load(os.path.join(SM, "levers.csv"))},
    }
    voc = yaml.safe_load(open(os.path.join(DD, "vocabulary.yml"), encoding="utf-8")) or {}
    rel = yaml.safe_load(open(os.path.join(DD, "relations.yml"), encoding="utf-8")) or {}
    R["concepts"] = {c["id"]: c for c in voc.get("concepts") or []}
    R["qualifiers"] = {q["id"]: q for q in voc.get("qualifiers") or []}
    R["places"] = {p["id"]: p for p in voc.get("places") or []}
    R["geo_to_place"] = {g: p["id"] for p in voc.get("places") or [] for g in p.get("geography_values") or []}
    R["relations"] = {r["id"]: r for r in rel.get("relations") or []}
    R["gap_bindings"] = rel.get("gap_bindings") or {}
    R["kinds"] = rel.get("decision_kinds") or {}
    R["vocab_version"] = voc.get("version", "")
    # effective review events (CA-02C.1): each use of a reviewed claim cites the event it was checked against
    import reviews as _rv
    if os.path.exists(os.path.join(D, "review-events.csv")):
        R["review_heads"], _, R["review_errors"] = _rv.resolve(res)
    else:
        R["review_heads"], R["review_errors"] = {}, []
    return R


def vocabulary(res):
    """Concepts and places for machine views (labels by ID)."""
    R = registers(res)
    return R["concepts"], R["places"]


def _contains(R, outer, inner):
    """True if place `inner` is `outer` or lies within it."""
    return inner == outer or outer in (R["places"].get(inner, {}).get("within") or [])


def load(res, cutoff_iso="2026-11-22"):
    path = os.path.join(res, "decisions", "decisions.yml")
    if not os.path.exists(path):
        return [], []
    R = registers(res)
    claims, sources, passages, reviews = R["claims"], R["sources"], R["passages"], R["reviews"]
    doc = yaml.safe_load(open(path, encoding="utf-8")) or {}
    out, errors = [], []
    seen, anchors = set(), set()
    for d in doc.get("decisions") or []:
        did = d.get("decision_id", "?")
        held = []
        def bad(msg):
            held.append(msg); errors.append(f"{did}: {msg}")
        if did in seen: bad("duplicate decision_id")
        seen.add(did)
        if d.get("status") not in ("published", "held"): bad(f"unknown status {d.get('status')!r}")
        kind = R["kinds"].get(d.get("kind"))
        if not kind:
            bad(f"unknown decision kind {d.get('kind')!r}"); kind = {}
        # references and direction
        i = R["ints"].get(d.get("intervention_id"))
        if not i: bad(f"unknown intervention {d.get('intervention_id')}")
        lv = R["levers"].get(d.get("lever_id"))
        if not lv: bad(f"unknown lever {d.get('lever_id')}")
        elif d.get("lever_id") != d.get("intervention_id"): bad("lever and intervention differ (levers reuse intervention IDs)")
        for e in d.get("edge_ids") or []:
            if e not in R["edges"]: bad(f"unknown edge {e}")
            elif lv and e not in _split(lv["target_edges"]): bad(f"lever {d['lever_id']} does not target {e}")
        allowed_gaps = R["gap_bindings"].get(d.get("intervention_id"), [])
        for g in d.get("gap_ids") or []:
            if g not in R["gaps"]: bad(f"unknown gap {g}")
            elif g not in allowed_gaps: bad(f"gap {g} has no reviewed binding to {d.get('intervention_id')} (links_open_gap)")
        for m in d.get("evidence_map_ids") or []:
            if m not in R["emap"]: bad(f"unknown evidence-map row {m}")
            elif R["emap"][m]["kind"] != "intervention": bad(f"{m} is not an intervention question")
        a = d.get("anchor") or ""
        if not re.fullmatch(r"[a-z][a-z0-9-]*", a): bad("anchor must be a lowercase slug")
        if a in anchors: bad(f"anchor {a} used by another decision")
        anchors.add(a)
        tp = d.get("target_place")
        if tp not in R["places"]: bad(f"unknown target place {tp!r}")
        ty = years(d.get("target_period"))
        if not ty: bad("target_period has no year")
        # evidence bindings
        bindings, bound = [], set()
        for b in d.get("evidence") or []:
            cid = b.get("claim"); c = claims.get(cid)
            tag = f"{cid} ({b.get('relation')}, {b.get('endpoint')})"
            if not c: bad(f"binding to unknown claim {cid}"); continue
            if cid in bound: bad(f"{cid} is bound twice"); continue
            bound.add(cid)
            relr = R["relations"].get(b.get("relation"))
            con = R["concepts"].get(b.get("endpoint"))
            if not relr: bad(f"{tag}: unknown relation"); continue
            if d.get("kind") not in (relr.get("allowed_kinds") or []): bad(f"{tag}: relation not allowed for kind {d.get('kind')}")
            if not con: bad(f"{tag}: endpoint is not in the vocabulary"); continue
            if con.get("status") != "active": bad(f"{tag}: endpoint {con['id']} is {con.get('status')}")
            if kind and con["id"] not in (kind.get("allowed_endpoints") or []): bad(f"{tag}: endpoint not allowed for kind {d.get('kind')}")
            if relr.get("endpoint_must_be_observation") and not con.get("observation"): bad(f"{tag}: {con['label']} is not an observation")
            if relr.get("only_endpoints") and con["id"] not in relr["only_endpoints"]: bad(f"{tag}: relation takes only {relr['only_endpoints']}")
            if con["id"] in (relr.get("may_not_use_endpoints") or []): bad(f"{tag}: a {relr['id']} binding cannot carry {con['label']}")
            # the record itself
            if c["status"] == "withdrawn": bad(f"{tag}: {cid} is withdrawn")
            if c["status"] != "read": bad(f"{tag}: {cid} is {c['status']}, not read")
            p = passages.get(cid, {}); rv = reviews.get(cid, {})
            if p.get("verification_state") != "passage_found": bad(f"{tag}: {cid} has no located passage ({p.get('verification_state', 'none')})")
            if rv.get("decision") in ("partial", "not_located"):
                bad(f"{tag}: {cid} has a {rv['decision']} review; a passage match does not override it")
            if c["evidence_type"] in NEVER_OBSERVATION: bad(f"{tag}: {cid} is a derived synthesis, not an observation")
            elif c["evidence_type"] not in (con.get("allowed_evidence_types") or []):
                bad(f"{tag}: {cid} is {c['evidence_type']}, which cannot show {con['label'].lower()}")
            srcs = []
            for sid in _split(c["source_ids"]):
                s = sources.get(sid)
                if not s: bad(f"{tag}: cites unknown source {sid}"); continue
                pd = (s.get("pub_date") or "")[:10]
                if re.match(r"\d{4}", pd) and pd > cutoff_iso and not cutoff_iso.startswith(pd): bad(f"{tag}: source {sid} is after the research cutoff")
                srcs.append(s)
            # required qualifiers
            quals = set(b.get("qualifiers") or [])
            for q in quals:
                if q not in R["qualifiers"]: bad(f"{tag}: unknown qualifier {q}")
            for f in (relr.get("requires") or []) + (con.get("requires") or []):
                if f in R["qualifiers"]:
                    if f not in quals and not b.get(f): bad(f"{tag}: missing qualifier {f}")
                elif f not in ("endpoint",) and not b.get(f): bad(f"{tag}: missing {f}")
            for q in con.get("forbids") or []:
                if q in quals: bad(f"{tag}: a {R['qualifiers'][q]['label'].lower()} cannot be {con['label'].lower()}")
            if relr["id"] == "cites_evaluation" and b.get("evaluates") != d.get("intervention_id"):
                bad(f"{tag}: evaluates {b.get('evaluates')!r}, not this intervention")
            # place: exact crosswalk, never substring
            pl = b.get("place"); geo_pl = R["geo_to_place"].get(c.get("geography") or "")
            elsewhere = False
            if pl not in R["places"]: bad(f"{tag}: unknown place {pl!r}")
            elif geo_pl is None: bad(f"{tag}: claim geography {c.get('geography')!r} has no reviewed place crosswalk")
            elif geo_pl != pl: bad(f"{tag}: bound to {pl} but the claim's geography is {geo_pl}")
            elif tp in R["places"]:
                inside = _contains(R, tp, pl); around = _contains(R, pl, tp)
                if relr.get("place_rule") == "within_target" and not inside:
                    bad(f"{tag}: place {pl} is outside the decision's target place {tp}")
                elif relr.get("place_rule") == "labelled_if_elsewhere" and not (inside or around):
                    elsewhere = True
            # period: the claim's own period, and inside the target for observations and effects
            if b.get("period") != c.get("period"): bad(f"{tag}: period {b.get('period')!r} is not the claim's period {c.get('period')!r}")
            cy = years(c.get("period"))
            if relr.get("period_rule") == "within_target" and ty and (not cy or cy[1] < ty[0] or cy[0] > ty[1]):
                bad(f"{tag}: period {c.get('period')!r} is outside the target period {d.get('target_period')!r}")
            # locator from the register
            want_loc = rv.get("passage_pointer") or c.get("locator") or ""
            if b.get("locator") != want_loc: bad(f"{tag}: locator {b.get('locator')!r} differs from the register ({want_loc!r})")
            # the review event this use was checked against: a changed effective review (scope, sources, locator or
            # claim version) holds the use even when its decision text is unchanged; never updated on build
            head = R["review_heads"].get(cid)
            if head:
                if not b.get("review_event"): bad(f"{tag}: cites no review event (effective review is {head['event_id']})")
                elif b["review_event"] != head["event_id"]:
                    bad(f"{tag}: review changed since this use was checked ({b['review_event']} -> {head['event_id']})")
                for x in R["review_errors"]:
                    if x.startswith(cid + ":"): bad(f"{tag}: {x}")
            elif b.get("review_event"): bad(f"{tag}: cites review event {b['review_event']}, but {cid} has no effective review")
            # dependency fingerprint (never renewed on build)
            fp = dep_fingerprint(c, p, rv, srcs)
            if b.get("fingerprint") != fp: bad(f"{tag}: changed since review (fingerprint {b.get('fingerprint')} != {fp})")
            lim = c.get("notes", "") if b.get("limitation") == "register" else (b.get("limitation") or "")
            bindings.append({"claim_id": cid, "c": c, "b": b, "relation": relr["id"], "concept": con, "place": R["places"].get(pl, {}),
                             "elsewhere": elsewhere, "sources": srcs, "locator": b.get("locator"), "limitation": lim,
                             "pointer": rv.get("passage_pointer", ""), "fingerprint": fp})
        rec_eps = set(kind.get("records_endpoints") or [])
        records = [x for x in bindings if x["concept"]["id"] in rec_eps and x["relation"] == kind.get("record_relation")]
        effects = [x for x in bindings if x["relation"] == "cites_evaluation"]
        if kind and not records:
            bad("no receipt observation" if d.get("kind") == "income_protection" else "no dated measurement")
        for x in records:
            if not years(x["c"].get("period")): bad(f"{x['claim_id']}: record has no dated period")
        # authored text
        for f in kind.get("authored") or []:
            t = d.get(f) or ""
            if not t: bad(f"missing {f}"); continue
            plain = REF_RE.sub("", t)
            if re.search(r"\d", plain): bad(f"{f} contains a figure; figures come only from claims")
            for pat, why in BANNED_AUTHORED:
                if re.search(pat, plain, re.I): bad(f"{f}: {why}")
            for w in kind.get("banned_words") or []:
                if re.search(rf"\b{re.escape(w)}\b", plain, re.I): bad(f"{f}: '{w}' does not belong in a {d.get('kind')} decision")
            if SIG_RE.search(t): bad(f"{f} cites a signal; signals are not evidence")
            for ref in REF_RE.findall(t):
                if ref.startswith("C") and ref not in bound: bad(f"{f} cites {ref}, which is not a declared binding")
                if ref.startswith("G") and ref not in (d.get("gap_ids") or []): bad(f"{f} cites {ref}, which is not a linked gap")
                if ref.startswith("S") and ref not in {s["source_id"] for x in bindings for s in x["sources"]}: bad(f"{f} cites {ref}, which no binding cites")
        must = kind.get("cohort_must_include")
        if must and must not in (d.get("cohort_note") or ""): bad(f"cohort_note does not include people {must}")
        if not (d.get("design_note") or "").startswith("Proposed design"): bad("design_note is not labelled as proposed")
        oq = d.get("open_question") or ""
        if not effects and re.search(r"\b(increased|improved|raised|reduced|lowered|cut)\b", oq) and not re.search(r"\bdo not (establish|tell)\b", oq):
            bad("open_question states an effect without an evaluation")
        # stages (fleet: short text labels for observed, proposed and unknown)
        stages = []
        for s in d.get("stages") or []:
            con = R["concepts"].get(s.get("endpoint")); st = s.get("state")
            if not con: bad(f"stage {s.get('endpoint')!r} is not in the vocabulary"); continue
            if st not in STAGE_STATES: bad(f"stage {con['id']}: unknown state {st!r}"); continue
            has = [x for x in bindings if x["concept"]["id"] == con["id"]]
            if st == "observed" and not has: bad(f"stage {con['id']} is marked observed but no binding shows it")
            if st == "unknown" and has: bad(f"stage {con['id']} is marked unknown but {has[0]['claim_id']} is bound to it")
            stages.append({"endpoint": con["id"], "label": con["label"], "state": st, "state_label": STAGE_STATES[st], "claim_ids": [x["claim_id"] for x in has]})
        if kind.get("stage_labels") and not stages: bad("stage labels missing")
        srcs = []
        for x in records:
            for s in x["sources"]:
                if s["source_id"] not in [y["source_id"] for y in srcs]: srcs.append(s)
        # meaning locks: a changed concept, relation, qualifier or kind holds only the decisions that use it
        locks, uses = d.get("semantics") or {}, semantic_uses(d, R)
        if not locks: bad("no reviewed meaning locks (semantics); print them with --semantics after review")
        else:
            for ref, h in uses.items():
                if ref not in locks: bad(f"{ref} has no reviewed meaning lock")
                elif locks[ref] != h: bad(f"meaning of {ref} changed since review (lock {locks[ref]} != {h})")
            for ref in locks:
                if ref not in uses: bad(f"semantics lists {ref}, which this decision does not use")
        rec = dict(d)
        rec.update(_kind=kind, _int=i, _lever=lv, _edges=[R["edges"][e] for e in d.get("edge_ids") or [] if e in R["edges"]],
                   _gaps=[R["gaps"][g] for g in d.get("gap_ids") or [] if g in R["gaps"]],
                   _emap=[R["emap"][m] for m in d.get("evidence_map_ids") or [] if m in R["emap"]],
                   _bindings=bindings, _records=records, _context=[x for x in bindings if x not in records], _effects=effects,
                   _sources=srcs, _stages=stages, _vocab_version=R["vocab_version"],
                   _held=held, _published=(d.get("status") == "published" and not held))
        out.append(rec)
    return out, errors


if __name__ == "__main__":
    res = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if "--fingerprints" in sys.argv:
        R = registers(res)
        doc = yaml.safe_load(open(os.path.join(res, "decisions", "decisions.yml"), encoding="utf-8")) or {}
        for d in doc.get("decisions") or []:
            for b in d.get("evidence") or []:
                c = R["claims"].get(b.get("claim"))
                if not c: print(d["decision_id"], b.get("claim"), "unknown claim"); continue
                srcs = [R["sources"][s] for s in _split(c["source_ids"]) if s in R["sources"]]
                fp = dep_fingerprint(c, R["passages"].get(c["claim_id"], {}), R["reviews"].get(c["claim_id"], {}), srcs)
                hd = R["review_heads"].get(c["claim_id"], {}).get("event_id", "-")
                print(d["decision_id"], c["claim_id"], fp, "(recorded)" if fp == b.get("fingerprint") else f"(recorded {b.get('fingerprint')})",
                      "review", hd, "(cited)" if hd == (b.get("review_event") or "-") else f"(cited {b.get('review_event') or '-'})")
        sys.exit(0)
    if "--semantics" in sys.argv:
        R = registers(res)
        doc = yaml.safe_load(open(os.path.join(res, "decisions", "decisions.yml"), encoding="utf-8")) or {}
        for d in doc.get("decisions") or []:
            locks = d.get("semantics") or {}
            print(f"{d['decision_id']}:\n  semantics:")
            for ref, h in semantic_uses(d, R).items():
                print(f"    {ref}: {h}" + ("" if locks.get(ref) == h else f"   # recorded {locks.get(ref)}"))
        sys.exit(0)
    ds, errs = load(res)
    for e in errs: print("ERROR", e)
    print(f"{len(ds)} decision(s), {sum(1 for d in ds if d['_published'])} published")
