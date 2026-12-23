"""Edge evidence uses (CA-02C.2): what each citation on a systems-map link establishes.

research/systems-map/edges.csv stays canonical for which claims a link cites (claim_ids) and for the link itself (relation
kind, direction, strength, reason, uncertainty). research/systems-map/edge-evidence.csv holds one row per use, keyed by
(edge_id, claim_id), saying what that claim establishes for that link. Claim text, sources, passages and reviews are never
copied: they resolve from research/data through reviews.py and decisions.dep_fingerprint.

Columns of edge-evidence.csv
  edge_id, claim_id  the use; the set of pairs must equal the pairs in edges.csv exactly
  role               observed-link | modelled-link | mechanism | context | node-only | unassessed (edge-evidence-terms.yml)
  design             optional study or record design (terms list), e.g. source-apportionment, global-model, rule-text
  support            supports | qualifies | conflicts | unresolved
  place, period      where and when the evidence applies (place must appear in the claim's geography)
  shows              one plain sentence: what the record shows for this link
  limit              one plain sentence: what it does not show
  source_ids         optional subset of the claim's sources the assessment relied on; locator needs it
  locator            optional source-specific locator
  review_event       the passage review event the assessment relied on (RVnnnn), when the claim has one
  claim_fp           decisions.dep_fingerprint of the claim at assessment (claim record, passage state, review, sources)
  edge_fp            fingerprint of the link's material assertion at assessment (terms: edge_assertion_fields)
  assessment         pending | draft | editorial
  assessed_by        who prepared it, recorded truthfully (an AI-prepared row says so); empty when pending
  assessed           date (YYYY-MM-DD)

Two separate results:
  structural  rows are complete, consistent and current; a failure blocks the build
  editorial   whether a Strong or Moderate link has a fitting, editorially accepted supporting use; legacy shortfalls are
              listed in edge-evidence-backlog.csv and may only shrink; a new shortfall blocks the build

CLI: python3 research/analysis/edge_evidence.py [--fingerprints EDGE_ID ...] [--uses]
"""
import csv, hashlib, io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import yaml
import reviews as RV
import decisions as DC

FIELDS = ["edge_id", "claim_id", "role", "design", "support", "place", "period", "shows", "limit", "source_ids", "locator",
          "review_event", "claim_fp", "edge_fp", "assessment", "assessed_by", "assessed"]
BACKLOG_FIELDS = ["edge_id", "strength_at_entry", "reason"]
MODEL_DESIGNS = {"source-apportionment", "emission-inventory", "dispersion-model", "global-model", "health-impact-model"}
AI_MARK = re.compile(r"\b(AI|assistant|Claude|automated)\b", re.I)


def _rows(path):
    if not os.path.exists(path): return []
    return list(csv.DictReader(open(path, encoding="utf-8", newline="")))


def split(v): return [x.strip() for x in (v or "").split(";") if x.strip()]


def write_uses(path, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    with open(path, "w", encoding="utf-8", newline="") as fh: fh.write(buf.getvalue())


def load(res):
    SM = os.path.join(res, "systems-map"); D = os.path.join(res, "data")
    terms = yaml.safe_load(open(os.path.join(SM, "edge-evidence-terms.yml"), encoding="utf-8")) or {}
    heads, view, rv_errs = RV.resolve(res)
    X = {"res": res, "terms": terms,
         "edges": {e["edge_id"]: e for e in _rows(os.path.join(SM, "edges.csv"))},
         "uses": _rows(os.path.join(SM, "edge-evidence.csv")),
         "backlog": _rows(os.path.join(SM, "edge-evidence-backlog.csv")),
         "claims": {r["claim_id"]: r for r in _rows(os.path.join(D, "claims.csv"))},
         "sources": {r["source_id"]: r for r in _rows(os.path.join(D, "sources.csv"))},
         "passages": {r["claim_id"]: r for r in _rows(os.path.join(D, "claim-passages.csv"))},
         "view": {r["claim_id"]: r for r in view},
         "heads": heads, "events": {e["event_id"]: e for e in RV.read_events(res)}, "review_errors": rv_errs}
    return X


def pairs(X):
    return [(eid, c) for eid, e in X["edges"].items() for c in split(e["claim_ids"])]


def edge_fp(X, e):
    return DC.fingerprint(json.dumps({f: e.get(f, "") for f in X["terms"]["edge_assertion_fields"]}, sort_keys=True, ensure_ascii=False))


def claim_fp(X, cid):
    c = X["claims"][cid]
    srcs = [X["sources"][s] for s in split(c["source_ids"]) if s in X["sources"]]
    return DC.dep_fingerprint(c, X["passages"].get(cid, {}), X["view"].get(cid, {}), srcs)


def fits(X, e, u):
    """Can this use count towards the link's rating, given the link's relation kind? (terms: fit)"""
    allowed = X["terms"]["fit"].get(e["relation_kind"], [])
    role = u["role"]
    if role in allowed: return True
    if role == "modelled-link":
        if f"modelled-link:{u['design']}" in allowed: return True
        if "modelled-link:explicit" in allowed and re.search(r"\bmodell?ed\b|\bestimated?\b", e["mechanism"], re.I): return True
    return False


def place_ok(X, e, u):
    """The use's place is, or lies within, one of the link's stated places (or the link is global). terms: within."""
    eg = {g.lower() for g in split(e["geography"])}
    if not eg or "global" in eg: return True
    up_map = {k.lower(): v.lower() for k, v in (X["terms"].get("within") or {}).items()}
    for p in split(u["place"]):
        p, seen = p.lower(), set()
        while p and p not in seen:
            if p in eg: return True
            seen.add(p); p = up_map.get(p)
    return False


def structural(X):
    """Errors that block the build. Each names the use and what to do."""
    T = X["terms"]; errs = []
    roles, sup, ass, designs = set(T["roles"]), set(T["support"]), set(T["assessment"]), set(T["designs"])
    want = set(pairs(X)); seen = {}
    for i, u in enumerate(X["uses"]):
        tag = f"edge-evidence.csv:{i + 2} {u.get('edge_id', '')}/{u.get('claim_id', '')}"
        miss = [f for f in FIELDS if u.get(f) is None]
        if miss: errs.append(f"{tag}: missing columns {miss}"); continue
        key = (u["edge_id"], u["claim_id"])
        if key in seen: errs.append(f"{tag}: duplicate use (also row {seen[key]})"); continue
        seen[key] = i + 2
        e = X["edges"].get(u["edge_id"]); c = X["claims"].get(u["claim_id"])
        if not e: errs.append(f"{tag}: orphan use: no link {u['edge_id']}"); continue
        if not c: errs.append(f"{tag}: unknown claim {u['claim_id']}"); continue
        if key not in want: errs.append(f"{tag}: orphan use: {u['edge_id']} does not cite {u['claim_id']} in edges.csv"); continue
        for f, allowed in (("role", roles), ("support", sup), ("assessment", ass)):
            if u[f] not in allowed: errs.append(f"{tag}: unknown {f} {u[f]!r}")
        if u["design"] and u["design"] not in designs: errs.append(f"{tag}: unknown design {u['design']!r}")
        a = u["assessment"]
        if a == "pending":
            if u["role"] != "unassessed" or u["support"] != "unresolved":
                errs.append(f"{tag}: a pending use has role unassessed and support unresolved (got {u['role']}/{u['support']})")
            for f in ("review_event", "claim_fp", "edge_fp", "assessed_by", "shows"):
                if u[f]: errs.append(f"{tag}: a pending use records no {f}")
            continue
        if a not in ass: continue
        if u["role"] == "unassessed": errs.append(f"{tag}: an assessed use needs a role (not unassessed)")
        for f in ("shows", "limit", "assessed_by", "assessed", "claim_fp", "edge_fp"):
            if not u[f].strip(): errs.append(f"{tag}: an assessed use needs {f}")
        if u["assessed"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", u["assessed"]): errs.append(f"{tag}: assessed date must be YYYY-MM-DD")
        if a == "editorial" and AI_MARK.search(u["assessed_by"]):
            errs.append(f"{tag}: an AI-prepared or automated assessment cannot be marked editorial; keep it as draft until the editor decides")
        if u["support"] == "supports" and u["role"] in ("context", "node-only", "unassessed"):
            errs.append(f"{tag}: false support label: a {u['role']} record does not establish the link (use qualifies or unresolved)")
        if u["role"] == "observed-link" and (c["evidence_type"] == "modelled-estimate" or u["design"] in MODEL_DESIGNS):
            errs.append(f"{tag}: a modelled record is labelled as a direct observation (evidence type {c['evidence_type']}, design {u['design'] or '-'})")
        if e["relation_kind"] == "reasoned_hypothesis" and u["role"] in ("observed-link", "modelled-link") and u["support"] == "supports":
            errs.append(f"{tag}: a reasoned hypothesis is presented as measured; change the link's kind through an editorial review, not a use")
        if c["status"] == "withdrawn": errs.append(f"{tag}: the claim is withdrawn")
        cs = set(split(c["source_ids"]))
        for s in split(u["source_ids"]):
            if s not in cs: errs.append(f"{tag}: source {s} is not cited by {u['claim_id']}")
        if u["locator"] and not split(u["source_ids"]): errs.append(f"{tag}: a locator names the source it belongs to (source_ids)")
        if u["place"]:
            geo = c["geography"].lower()
            for p in split(u["place"]):
                if p.lower() not in geo and not (geo.startswith("global") and p.lower() == "global"):
                    errs.append(f"{tag}: wrong geography: place {p!r} is not in the claim's geography ({c['geography']})")
        # review event: exact event used; a changed review flags the use, never repoints it
        head = X["heads"].get(u["claim_id"])
        if u["review_event"]:
            ev = X["events"].get(u["review_event"])
            if not ev: errs.append(f"{tag}: review event {u['review_event']} does not exist")
            elif ev["claim_id"] != u["claim_id"]: errs.append(f"{tag}: review event {u['review_event']} is for {ev['claim_id']}, not {u['claim_id']}")
            elif not head or head["event_id"] != u["review_event"]:
                errs.append(f"{tag}: reassess: the review changed since this use was assessed ({u['review_event']} -> {head['event_id'] if head else 'none'})")
        elif head:
            errs.append(f"{tag}: the claim has review event {head['event_id']}; record the event this assessment relied on")
        if u["claim_fp"] and u["claim_fp"] != claim_fp(X, u["claim_id"]):
            errs.append(f"{tag}: reassess: the claim, its passage, review or sources changed since assessment (claim_fp)")
        if u["edge_fp"] and u["edge_fp"] != edge_fp(X, e):
            errs.append(f"{tag}: reassess: the link's assertion changed since assessment (edge_fp)")
    for key in sorted(want - set(seen)):
        errs.append(f"edge-evidence.csv: missing use {key[0]}/{key[1]} (every claim cited on a link needs a row, pending if not assessed)")
    # backlog rows
    bl = {}
    for i, b in enumerate(X["backlog"]):
        tag = f"edge-evidence-backlog.csv:{i + 2} {b.get('edge_id', '')}"
        if b.get("edge_id") in bl: errs.append(f"{tag}: duplicate"); continue
        bl[b.get("edge_id")] = b
        e = X["edges"].get(b.get("edge_id"))
        if not e: errs.append(f"{tag}: unknown link")
        elif e["strength"] not in ("Strong", "Moderate"): errs.append(f"{tag}: the link is rated {e['strength']}; only Strong or Moderate links belong in the backlog")
    return errs


def editorial(X):
    """Per Strong or Moderate link: sufficient, or why not. Never changes a rating."""
    out = {}
    by_edge = {}
    for u in X["uses"]: by_edge.setdefault(u["edge_id"], []).append(u)
    for eid, e in X["edges"].items():
        if e["strength"] not in ("Strong", "Moderate"): continue
        us = by_edge.get(eid, [])
        conflicts = [u["claim_id"] for u in us if u["assessment"] in ("draft", "editorial") and u["support"] == "conflicts"]
        good = [u for u in us if u["assessment"] == "editorial" and u["support"] == "supports" and fits(X, e, u) and place_ok(X, e, u)]
        drafts = [u for u in us if u["assessment"] == "draft" and u["support"] == "supports" and fits(X, e, u) and place_ok(X, e, u)]
        reasons = []
        if conflicts: reasons.append(f"conflicting evidence ({', '.join(conflicts)}): review triggered")
        if not good:
            if not any(u["assessment"] != "pending" for u in us): reasons.append("no use assessed")
            elif any(u["assessment"] == "editorial" and u["support"] == "supports" and fits(X, e, u) for u in us):
                reasons.append("the fitting editorial support lies outside the link's stated places")
            elif drafts: reasons.append(f"fitting support only in drafts awaiting the editor ({', '.join(u['claim_id'] for u in drafts)})")
            else:
                kinds = sorted({u["role"] + (f":{u['design']}" if u["design"] else "") for u in us if u["assessment"] != "pending"})
                reasons.append(f"no assessed use fits a {e['relation_kind']} link ({'; '.join(kinds)})")
        out[eid] = {"strength": e["strength"], "sufficient": bool(good) and not conflicts, "reasons": reasons,
                    "uses": len(us), "pending": sum(u["assessment"] == "pending" for u in us),
                    "draft": sum(u["assessment"] == "draft" for u in us), "editorial": sum(u["assessment"] == "editorial" for u in us)}
    return out


def ratchet(X, ed):
    """A Strong or Moderate link that is not sufficient must be a listed legacy case; new shortfalls block."""
    bl = {b["edge_id"] for b in X["backlog"]}
    return [f"editorial: {eid} ({r['strength']}) is not supported by a fitting editorial use and is not a listed legacy case: "
            + "; ".join(r["reasons"]) for eid, r in sorted(ed.items()) if not r["sufficient"] and eid not in bl]


def coverage(X):
    P = pairs(X); C = {c for _, c in P}
    by = {}
    for u in X["uses"]: by[u["assessment"]] = by.get(u["assessment"], 0) + 1
    rev = {c for c in C if c in X["heads"]}
    return {"edges": len(X["edges"]), "uses": len(P), "claims": len(C), "claims_with_review_event": len(rev),
            "uses_touching_reviewed_claims": sum(1 for _, c in P if c in rev), "by_assessment": by}


def stamp(X, eid, cid):
    """Fingerprints for a use being assessed now (for the assessor; builds never write them)."""
    return {"claim_fp": claim_fp(X, cid), "edge_fp": edge_fp(X, X["edges"][eid]),
            "review_event": X["heads"][cid]["event_id"] if cid in X["heads"] else ""}


if __name__ == "__main__":
    res = os.path.dirname(HERE)
    X = load(res)
    if "--fingerprints" in sys.argv:
        for eid in [a for a in sys.argv[1:] if re.fullmatch(r"E\d+", a)]:
            for c in split(X["edges"][eid]["claim_ids"]): print(eid, c, stamp(X, eid, c))
        sys.exit(0)
    s = structural(X); ed = editorial(X); r = ratchet(X, ed)
    print(json.dumps(coverage(X)))
    for x in s: print("STRUCTURAL", x)
    for x in r: print("EDITORIAL-BLOCK", x)
    n_ok = sum(v["sufficient"] for v in ed.values())
    print(f"structural: {len(s)} error(s); editorial: {n_ok} of {len(ed)} Strong/Moderate links supported by a fitting editorial use, "
          f"{len(ed) - n_ok} listed for review, {len(r)} new shortfall(s)")
    sys.exit(1 if s or r else 0)
