"""Load and validate research/decisions/decisions.yml (decision connections).

load(research_dir, cutoff_iso) -> (decisions, errors)
  decisions: list of dicts, each the YAML record plus resolved fields:
    _int, _lever, _edges, _gaps, _emap (resolved records), _claims (role -> [claim rows]), _sources (derived, de-duplicated),
    _held (list of reasons; a decision with any reason is not rendered), _published (bool)
  errors: list of strings (rule failures; each also holds its decision)

The selection file holds IDs and authored wording only. Every figure, claim text, rating and source shown with a
decision is resolved from the canonical registers here, so a corrected or withdrawn claim changes every view.
Deterministic rules only: semantic accuracy of authored prose still needs a person (see docs/decisions.md).
"""
import csv, hashlib, os, re

import yaml

ROLES = ("problem_claim_ids", "rule_claim_ids", "reported_payment_claim_ids", "receipt_claim_ids", "evaluated_effect_claim_ids")
AUTHORED = ("question", "records_note", "scope_note", "open_question", "funding_note", "proposed_check", "cohort_note", "design_note", "inverse_prompt")
# A receipt is a direct observation of who was paid in a defined group. These evidence types cannot be one.
NOT_OBSERVATION = {"derived", "modelled-estimate", "official-document", "organisational-report"}
RECEIPT_TYPES = {"community-research", "primary-study", "evaluation-study"}
EVALUATION_TYPES = {"evaluation-study"}
# Words that would turn a rule, an approval or a total into receipt, or a funding judgement into an effect.
BANNED_AUTHORED = [
    (r"\u2014", "em dash"),
    (r"\b(should|must)\b", "imperative"),
    (r"\b(currently|now in force|in force today|at present)\b", "describes a rule as current"),
    (r"\b(proven|demonstrated|guarantee[sd]?|will (increase|raise|improve|ensure))\b", "claims an effect"),
    (r"\b(two|three|several|multiple|many) (independent )?(studies|surveys|sources|evaluations)\b", "counts sources in prose"),
    (r"\b(federations|unions) (say|attribute|report)\b", "plural attribution"),
    (r"\bconfirmed receipt\b", "asserts confirmed receipt"),
]
SIG_RE = re.compile(r"\bsig-[0-9a-f]{6,}\b")
REF_RE = re.compile(r"\[(C\d{3}|G\d+|S\d{3})\]")


def _load(path):
    return list(csv.DictReader(open(path, encoding="utf-8", newline="")))


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _split(s):
    return [x.strip() for x in re.split(r"[;,]", s or "") if x.strip()]


def load(res, cutoff_iso="2026-11-22"):
    path = os.path.join(res, "decisions", "decisions.yml")
    if not os.path.exists(path):
        return [], []
    D = os.path.join(res, "data"); SM = os.path.join(res, "systems-map")
    claims = {r["claim_id"]: r for r in _load(os.path.join(D, "claims.csv"))}
    sources = {r["source_id"]: r for r in _load(os.path.join(D, "sources.csv"))}
    passages = {r["claim_id"]: r for r in _load(os.path.join(D, "claim-passages.csv"))}
    reviews = {r["claim_id"]: r for r in _load(os.path.join(D, "passage-reviews.csv"))}
    ints = {r["int_id"]: r for r in _load(os.path.join(D, "interventions.csv"))}
    gaps = {r["gap_id"]: r for r in _load(os.path.join(D, "evidence-gaps.csv"))}
    emap = {r["map_id"]: r for r in _load(os.path.join(D, "evidence-map.csv"))}
    edges = {r["edge_id"]: r for r in _load(os.path.join(SM, "edges.csv"))}
    levers = {r["lever_id"]: r for r in _load(os.path.join(SM, "levers.csv"))}
    doc = yaml.safe_load(open(path, encoding="utf-8")) or {}
    out, errors = [], []
    seen = set()
    for d in doc.get("decisions") or []:
        did = d.get("decision_id", "?")
        held = []
        def bad(msg):
            held.append(msg); errors.append(f"{did}: {msg}")
        if did in seen: bad("duplicate decision_id")
        seen.add(did)
        if d.get("status") not in ("published", "held"): bad(f"unknown status {d.get('status')!r}")
        # references and direction
        i = ints.get(d.get("intervention_id"))
        if not i: bad(f"unknown intervention {d.get('intervention_id')}")
        lv = levers.get(d.get("lever_id"))
        if not lv: bad(f"unknown lever {d.get('lever_id')}")
        elif d.get("lever_id") != d.get("intervention_id"): bad("lever and intervention differ (levers reuse intervention IDs)")
        for e in d.get("edge_ids") or []:
            if e not in edges: bad(f"unknown edge {e}")
            elif lv and e not in _split(lv["target_edges"]): bad(f"lever {d['lever_id']} does not target {e}")
        for g in d.get("gap_ids") or []:
            if g not in gaps: bad(f"unknown gap {g}")
        for m in d.get("evidence_map_ids") or []:
            if m not in emap: bad(f"unknown evidence-map row {m}")
            elif emap[m]["kind"] != "intervention": bad(f"{m} is not an intervention question")
        if not re.fullmatch(r"[a-z][a-z0-9-]*", d.get("anchor") or ""): bad("anchor must be a lowercase slug")
        # claims by role
        resolved = {}
        for role in ROLES:
            rows = []
            for cid in d.get(role) or []:
                c = claims.get(cid)
                if not c: bad(f"{role}: unknown claim {cid}"); continue
                if c["status"] == "withdrawn": bad(f"{role}: {cid} is withdrawn")
                if c["status"] != "read": bad(f"{role}: {cid} is {c['status']}, not read")
                p = passages.get(cid, {}); rv = reviews.get(cid, {})
                if p.get("verification_state") != "passage_found": bad(f"{role}: {cid} has no located passage ({p.get('verification_state', 'none')})")
                if rv.get("decision") in ("partial", "not_located"):
                    bad(f"{role}: {cid} has a {rv['decision']} review; a passage match does not override it")
                for sid in _split(c["source_ids"]):
                    s = sources.get(sid)
                    if not s: bad(f"{role}: {cid} cites unknown source {sid}")
                    elif (s.get("pub_date") or "")[:10] > cutoff_iso and re.match(r"\d{4}", s.get("pub_date") or ""):
                        if not cutoff_iso.startswith((s.get("pub_date") or "")[:10]): bad(f"{role}: {cid} source {sid} is after the research cutoff")
                if role in ("problem_claim_ids", "receipt_claim_ids") and c["evidence_type"] == "derived":
                    bad(f"{role}: {cid} is a derived synthesis, not an observation")
                if role == "receipt_claim_ids":
                    if c["evidence_type"] not in RECEIPT_TYPES: bad(f"receipt: {cid} is {c['evidence_type']}, not a direct observation of receipt")
                    if not re.search(r"\d{4}", c.get("period") or ""): bad(f"receipt: {cid} has no dated period")
                    fp = (d.get("fingerprints") or {}).get(cid)
                    if not fp: bad(f"receipt: {cid} has no fingerprint")
                    elif fp != fingerprint(c["claim"]): bad(f"receipt: {cid} changed since review (fingerprint {fp} != {fingerprint(c['claim'])})")
                if role == "evaluated_effect_claim_ids" and c["evidence_type"] not in EVALUATION_TYPES:
                    bad(f"evaluated effect: {cid} is {c['evidence_type']}, not an evaluation")
                if i and role in ("problem_claim_ids", "rule_claim_ids", "receipt_claim_ids", "reported_payment_claim_ids"):
                    geo = (c.get("geography") or "").lower()
                    place = (d.get("scope_note") or "").lower()
                    if geo and not any(w in place for w in re.split(r"[^a-z]+", geo) if len(w) > 3):
                        bad(f"{role}: {cid} geography '{c['geography']}' is outside the decision's scope")
                rows.append(c)
            resolved[role] = rows
        if not resolved.get("receipt_claim_ids"): bad("no receipt observation")
        overlap = set(d.get("receipt_claim_ids") or []) & (set(d.get("reported_payment_claim_ids") or []) | set(d.get("rule_claim_ids") or []))
        if overlap: bad(f"claims {sorted(overlap)} used both as receipt and as rule or reported payment")
        # authored text
        for f in AUTHORED:
            t = d.get(f) or ""
            if not t: bad(f"missing {f}"); continue
            plain = REF_RE.sub("", t)
            if re.search(r"\d", plain): bad(f"{f} contains a figure; figures come only from claims")
            for pat, why in BANNED_AUTHORED:
                if re.search(pat, plain, re.I): bad(f"{f}: {why}")
            if SIG_RE.search(t): bad(f"{f} cites a signal; signals are not evidence")
            for ref in REF_RE.findall(t):
                if ref.startswith("C") and (ref not in claims or claims[ref]["status"] == "withdrawn"): bad(f"{f} cites unknown or withdrawn {ref}")
                if ref.startswith("G") and ref not in gaps: bad(f"{f} cites unknown {ref}")
        if "without active registration" not in (d.get("cohort_note") or ""): bad("cohort_note does not include people without active registration")
        if not (d.get("design_note") or "").startswith("Proposed design"): bad("design_note is not labelled as proposed")
        if not (d.get("evaluated_effect_claim_ids") or []) and re.search(r"\b(increased|improved|raised)\b", d.get("open_question") or "") and "do not establish" not in (d.get("open_question") or ""):
            bad("open_question states an effect without an evaluation")
        srcs = []
        for role in ("receipt_claim_ids",):
            for c in resolved.get(role, []):
                for sid in _split(c["source_ids"]):
                    if sid in sources and sid not in [s["source_id"] for s in srcs]: srcs.append(sources[sid])
        rec = dict(d)
        rec.update(_int=i, _lever=lv, _edges=[edges[e] for e in d.get("edge_ids") or [] if e in edges],
                   _gaps=[gaps[g] for g in d.get("gap_ids") or [] if g in gaps], _emap=[emap[m] for m in d.get("evidence_map_ids") or [] if m in emap],
                   _claims=resolved, _sources=srcs, _pointers={c['claim_id']: reviews.get(c['claim_id'], {}).get('passage_pointer', '') for v in resolved.values() for c in v}, _held=held, _published=(d.get("status") == "published" and not held))
        out.append(rec)
    return out, errors
