"""Append-only passage review history (CA-02C.1).

research/data/review-events.csv is the single source of review records. research/data/passage-reviews.csv is a
generated compatibility view: one effective row per reviewed claim, same columns, order and meaning as before, so
every existing reader (passages.py, validate.py, decisions.py, review_packets.py) keeps working unchanged.

An event is an editorial act (a person or delegated reviewer read a source against one version of a claim). It is
never an independent study and never counts as one.

Effective review: per claim, events form chains through an explicit `supersedes` link. Exactly one event per claim
is not superseded by another; that is the effective event. File order and dates never decide precedence. The
effective event must be for the claim's current text (claim_sha), or the review is stale.

Columns
  event_id        RVnnnn, never reused, strictly increasing in file order (append-only)
  claim_id        claims.csv
  claim_sha       sha256[:16] of the whitespace-normalised claim text the reviewer read. Resolves losslessly to the
                  current text or to an old_text/new_text of a correction for the same claim (corrections.csv)
  scope           "claim" (the whole claim text) or "part: <what was checked>"
  decision        located | partial | not_located (same meaning as before)
  source_ids      sources read; each in sources.csv
  locator         where in the source (the old passage_pointer)
  rationale       public-safe reason (no private notes, identities or long extracts)
  reviewed        date of the review; date_precision says how exact (day | month)
  origin          imported  - a row already in passage-reviews.csv when the ledger began (recorded_in = commit)
                  recovered - an earlier version recovered from Git history (recorded_in = commit)
                  carried   - a determination that an earlier review covers a reworded claim (needs a `reworded`
                              correction; same decision, locator and sources; the view keeps the original review)
                  review    - a new review made in the ledger
  recorded_in     commit that first recorded an imported or recovered row; empty for new events
  supersedes      event_id of the same claim's earlier event, or empty
  correction_id   corrections.csv row linking the claim versions, where the text changed
  event_hash      sha256[:16] of the other fields; detects an accidental edit without Git history

CLI: python3 research/analysis/reviews.py [C102 ...]   (validate; show the chain for each claim given)
"""
import csv, hashlib, io, os, re, sys

FIELDS = ["event_id", "claim_id", "claim_sha", "scope", "decision", "source_ids", "locator", "rationale", "reviewed",
          "date_precision", "origin", "recorded_in", "supersedes", "correction_id", "event_hash"]
VIEW_FIELDS = ["claim_id", "decision", "source_ids", "passage_pointer", "reviewer_note", "reviewed"]
DECISIONS = ("located", "partial", "not_located")
ORIGINS = ("imported", "recovered", "carried", "review")
LEDGER = os.path.join("data", "review-events.csv")
VIEW = os.path.join("data", "passage-reviews.csv")


def norm_text(s):
    return re.sub(r"\s+", " ", s or "").strip()


def claim_sha(text):
    return hashlib.sha256(norm_text(text).encode("utf-8")).hexdigest()[:16]


def event_hash(e):
    return hashlib.sha256("\x1f".join(e.get(f, "") for f in FIELDS if f != "event_hash").encode("utf-8")).hexdigest()[:16]


def _rows(path):
    if not os.path.exists(path): return []
    return list(csv.DictReader(open(path, encoding="utf-8", newline="")))


def read_events(res):
    return _rows(os.path.join(res, LEDGER))


def write_csv(path, fields, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    with open(path, "w", encoding="utf-8", newline="") as fh: fh.write(buf.getvalue())


def view_text(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=VIEW_FIELDS, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    return buf.getvalue()


def registers(res):
    D = os.path.join(res, "data")
    return {"claims": {r["claim_id"]: r for r in _rows(os.path.join(D, "claims.csv"))},
            "sources": {r["source_id"]: r for r in _rows(os.path.join(D, "sources.csv"))},
            "corrections": _rows(os.path.join(D, "corrections.csv")),
            "passages": {r["claim_id"]: r for r in _rows(os.path.join(D, "claim-passages.csv"))}}


def claim_versions(R, cid):
    """Every verifiable text of a claim: current, and each correction's old and new text. sha -> where it comes from."""
    out = {}
    for c in R["corrections"]:
        if c["record_type"] == "claim" and c["record_id"] == cid:
            if c.get("old_text"): out.setdefault(claim_sha(c["old_text"]), f"{c['correction_id']} old_text")
            if c.get("new_text"): out.setdefault(claim_sha(c["new_text"]), f"{c['correction_id']} new_text")
    if cid in R["claims"]: out[claim_sha(R["claims"][cid]["claim"])] = "current"
    return out


def resolve(res, events=None, R=None):
    """Validate the ledger and return (effective {claim_id: event}, view rows, errors)."""
    R = R or registers(res)
    ev = read_events(res) if events is None else events
    errs = []
    by_id, order = {}, {}
    last_n = 0
    for i, e in enumerate(ev):
        tag = f"review-events.csv:{i + 2} {e.get('event_id', '')}"
        missing = [f for f in FIELDS if f not in e or e[f] is None]
        if missing: errs.append(f"{tag}: missing columns {missing}"); continue
        m = re.fullmatch(r"RV(\d{4})", e["event_id"])
        if not m: errs.append(f"{tag}: event_id must look like RV0001")
        elif e["event_id"] in by_id: errs.append(f"{tag}: duplicate event_id"); continue
        else:
            n = int(m.group(1))
            if n <= last_n: errs.append(f"{tag}: event_id out of order (events are appended, never inserted)")
            last_n = max(last_n, n)
        by_id[e["event_id"]] = e; order[e["event_id"]] = i
        if e["event_hash"] != event_hash(e): errs.append(f"{tag}: event_hash does not match its fields (an accepted event was edited)")
        cid = e["claim_id"]
        if cid not in R["claims"]: errs.append(f"{tag}: unknown claim {cid}"); continue
        if e["decision"] not in DECISIONS: errs.append(f"{tag}: bad decision {e['decision']!r}")
        if e["origin"] not in ORIGINS: errs.append(f"{tag}: bad origin {e['origin']!r}")
        if e["origin"] in ("imported", "recovered") and not re.fullmatch(r"[0-9a-f]{7,40}", e["recorded_in"]):
            errs.append(f"{tag}: {e['origin']} event needs the commit that recorded it (recorded_in)")
        if e["origin"] in ("carried", "review") and e["recorded_in"]:
            errs.append(f"{tag}: recorded_in is only for imported or recovered events")
        if not (e["scope"] == "claim" or e["scope"].startswith("part: ")): errs.append(f"{tag}: scope must be 'claim' or 'part: ...'")
        if not e["rationale"].strip(): errs.append(f"{tag}: no rationale")
        if e["date_precision"] not in ("day", "month"): errs.append(f"{tag}: date_precision must be day or month")
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}" if e["date_precision"] == "day" else r"\d{4}-\d{2}", e["reviewed"]):
            errs.append(f"{tag}: date {e['reviewed']!r} does not match precision {e['date_precision']}")
        sids = [s for s in e["source_ids"].split(";") if s]
        if not sids: errs.append(f"{tag}: no source")
        for s in sids:
            if s not in R["sources"]: errs.append(f"{tag}: unknown source {s}")
        if e["claim_sha"] not in claim_versions(R, cid):
            errs.append(f"{tag}: claim_sha {e['claim_sha']} is neither the current text of {cid} nor a text recorded in its corrections")
        if e["correction_id"]:
            cr = next((c for c in R["corrections"] if c["correction_id"] == e["correction_id"]), None)
            if not cr or cr["record_id"] != cid: errs.append(f"{tag}: correction {e['correction_id']} is not a correction of {cid}")
    # supersession: same claim, earlier in the file, no forks, no cycles
    superseded_by = {}
    for eid, e in by_id.items():
        p = e["supersedes"]
        if not p: continue
        tag = f"review-events.csv {eid}"
        if p not in by_id: errs.append(f"{tag}: supersedes {p}, which does not exist"); continue
        pe = by_id[p]
        if pe["claim_id"] != e["claim_id"]: errs.append(f"{tag}: supersedes {p}, an event for another claim ({pe['claim_id']})"); continue
        if order[p] >= order[eid]: errs.append(f"{tag}: supersedes {p}, which comes later (cycle or insertion)"); continue
        if p in superseded_by: errs.append(f"{tag}: fork: {p} is already superseded by {superseded_by[p]}"); continue
        superseded_by[p] = eid
        if pe["date_precision"] == e["date_precision"] == "day" and e["reviewed"] < pe["reviewed"]:
            errs.append(f"{tag}: dated {e['reviewed']}, before the review it supersedes ({pe['reviewed']})")
        if e["claim_sha"] != pe["claim_sha"]:
            cr = next((c for c in R["corrections"] if c["correction_id"] == e["correction_id"]), None)
            if not cr or claim_sha(cr.get("old_text", "")) != pe["claim_sha"] or claim_sha(cr.get("new_text", "")) != e["claim_sha"]:
                errs.append(f"{tag}: claim text changed from {p} without a correction linking the two versions")
        if e["origin"] == "carried":
            cr = next((c for c in R["corrections"] if c["correction_id"] == e["correction_id"]), None)
            if not cr or cr["change_type"] != "reworded": errs.append(f"{tag}: a carried review needs a 'reworded' correction (a changed meaning needs a new review)")
            for f in ("decision", "locator", "source_ids", "scope"):
                if e[f] != pe[f]: errs.append(f"{tag}: a carried review keeps the {f} of {p}")
    for eid, e in by_id.items():
        if e["origin"] == "carried" and not e["supersedes"]: errs.append(f"review-events.csv {eid}: a carried review must supersede the review it carries")
    # one effective event per claim
    heads = {}
    for eid, e in by_id.items():
        if eid in superseded_by: continue
        if e["claim_id"] in heads: errs.append(f"{e['claim_id']}: two effective reviews ({heads[e['claim_id']]['event_id']} and {eid}); one must supersede the other")
        else: heads[e["claim_id"]] = e
    # effective event: current claim text, current sources
    for cid, e in heads.items():
        c = R["claims"].get(cid)
        if not c: continue
        if e["claim_sha"] != claim_sha(c["claim"]):
            errs.append(f"{cid}: effective review {e['event_id']} is for an earlier version of the claim ({claim_versions(R, cid).get(e['claim_sha'], 'unknown')}); a new review is needed")
        cs = set(c["source_ids"].split(";"))
        for s in e["source_ids"].split(";"):
            if s and s not in cs: errs.append(f"{cid}: effective review {e['event_id']} relies on {s}, which the claim no longer cites")
            if s and R["sources"].get(s, {}).get("access_status") == "unreachable":
                errs.append(f"{cid}: effective review {e['event_id']} relies on {s}, now recorded as unreachable; re-review")
    # view: one row per claim, ordered by the first event of each chain (the order the ledger began with)
    def walk(e, cond):  # follow supersedes links; stops on a repeat, so a malformed cycle cannot loop
        seen = set()
        while cond(e) and e["supersedes"] in by_id and e["event_id"] not in seen:
            seen.add(e["event_id"]); e = by_id[e["supersedes"]]
        return e
    root = lambda e: walk(e, lambda x: bool(x["supersedes"]))
    reading = lambda e: walk(e, lambda x: x["origin"] == "carried")   # a carried event keeps the original reading
    view = []
    for cid, e in sorted(heads.items(), key=lambda kv: order[root(kv[1])["event_id"]]):
        r = reading(e)
        view.append({"claim_id": cid, "decision": e["decision"], "source_ids": e["source_ids"], "passage_pointer": e["locator"],
                     "reviewer_note": r["rationale"], "reviewed": r["reviewed"]})
    # the passage register must not claim more than the effective review allows
    for cid, e in heads.items():
        meth = R["passages"].get(cid, {}).get("method", "")
        if meth.startswith("manual review: reviewer located") and e["decision"] != "located":
            errs.append(f"{cid}: claim-passages.csv relies on a located review, but the effective review is {e['decision']}")
        if meth.startswith("manual review: main passage located") and e["decision"] != "partial":
            errs.append(f"{cid}: claim-passages.csv relies on a partial review, but the effective review is {e['decision']}")
    return heads, view, errs


def chain(res, cid):
    ev = {e["event_id"]: e for e in read_events(res)}
    heads, _, _ = resolve(res)
    out, seen = [], set()
    e = heads.get(cid)
    while e and e["event_id"] not in seen:
        seen.add(e["event_id"]); out.append(e); e = ev.get(e["supersedes"])
    return list(reversed(out))


if __name__ == "__main__":
    res = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    heads, view, errs = resolve(res)
    for a in [x for x in sys.argv[1:] if re.fullmatch(r"C\d{3}", x)]:
        for e in chain(res, a):
            eff = " (effective)" if heads.get(a, {}).get("event_id") == e["event_id"] else ""
            print(f"{e['event_id']} {e['claim_id']} {e['reviewed']} {e['decision']:<11} {e['origin']:<9} claim {e['claim_sha']} "
                  f"supersedes={e['supersedes'] or '-'} correction={e['correction_id'] or '-'}{eff}\n    scope: {e['scope']}\n    locator: {e['locator']}\n    rationale: {e['rationale']}")
    for x in errs: print("ERROR", x)
    print(f"review events: {len(read_events(res))} events, {len(heads)} effective reviews, {len(errs)} errors")
    sys.exit(1 if errs else 0)
