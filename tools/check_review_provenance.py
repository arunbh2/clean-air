#!/usr/bin/env python3
"""Review provenance: six kinds kept apart, and no record upgraded after the fact.

Reads research/data/review-provenance.yml (the vocabulary) and research/data/documented-reviews.csv (the register of
documented human editorial reviews and independent technical reviews; empty until a real review is documented).

Rules checked:
  vocabulary   exactly the six kinds, each saying what it shows and does not show; only the two documented kinds
               may be described as a human review, and only independent kinds as independent.
  register     review_id DRnnnn (DR9xxx is reserved for synthetic fixtures), kind is one of the two documented kinds,
               record exists, scope, reviewer_role and documentation are filled in, dates are real ISO dates.
  no backdating reviewed_on and recorded_on are on or after the vocabulary's adoption date, recorded_on is not before
               reviewed_on, and neither is in the future.
  no upgrade   a documented review is a new row: its documentation never points at an existing review event (RVnnnn),
               an earlier verification row or an automated passage match, which are other kinds.
  no names     reviewer_role is a role, not a person: no honorifics and no capitalised two-word names.

Run: python3 tools/check_review_provenance.py [research_dir]   (self-test: --self-test)
"""
import csv
import datetime
import os
import re
import shutil
import sys
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ["automated-passage-match", "ai-assisted-reading", "historical-reading-unknown-provenance",
         "documented-human-editorial-review", "independent-technical-review", "independent-evaluation-of-intervention"]
DOCUMENTED = {"documented-human-editorial-review", "independent-technical-review"}
HUMAN_OK = DOCUMENTED
INDEPENDENT_OK = {"independent-technical-review", "independent-evaluation-of-intervention"}
COLS = ["review_id", "kind", "record_type", "record_id", "scope", "reviewer_role", "reviewed_on", "documentation", "recorded_on"]
RECORD_FILES = {"claim": ("claims.csv", "claim_id"), "source": ("sources.csv", "source_id")}
UPGRADE = re.compile(r"\bRV\d{4}\b|verification\.csv|claim-passages|passage[_ ]found|automated|earlier reading", re.I)
NAMEY = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|Professor|Shri|Smt)\b\.?|\b[A-Z][a-z]+ [A-Z][a-z]+\b")


def ids_in(research_dir, rtype):
    if rtype == "edge":
        p = os.path.join(research_dir, "systems-map", "edges.csv")
        return {r["edge_id"] for r in csv.DictReader(open(p, encoding="utf-8"))} if os.path.exists(p) else set()
    if rtype not in RECORD_FILES: return None
    f, k = RECORD_FILES[rtype]
    p = os.path.join(research_dir, "data", f)
    return {r[k] for r in csv.DictReader(open(p, encoding="utf-8", newline=""))} if os.path.exists(p) else set()


def date(s):
    try: return datetime.date.fromisoformat(s.strip())
    except Exception: return None


def check(research_dir, today=None):
    errs = []
    today = today or datetime.date.today()
    vp = os.path.join(research_dir, "data", "review-provenance.yml")
    if not os.path.exists(vp): return [f"missing {vp}"]
    voc = yaml.safe_load(open(vp, encoding="utf-8")) or {}
    adopted = date(str(voc.get("adopted_on", "")))
    if not adopted: errs.append("vocabulary: adopted_on is not an ISO date")
    got = [k.get("id") for k in voc.get("kinds") or []]
    if got != KINDS: errs.append(f"vocabulary: kinds must be exactly {KINDS}, found {got}")
    for k in voc.get("kinds") or []:
        for f in ("label", "meaning", "shows", "does_not_show"):
            if not str(k.get(f, "")).strip(): errs.append(f"vocabulary: {k.get('id')} has no {f}")
        if bool(k.get("may_be_described_as_human_review")) != (k.get("id") in HUMAN_OK):
            errs.append(f"vocabulary: {k.get('id')} may_be_described_as_human_review must be {k.get('id') in HUMAN_OK}")
        if bool(k.get("may_be_described_as_independent")) != (k.get("id") in INDEPENDENT_OK):
            errs.append(f"vocabulary: {k.get('id')} may_be_described_as_independent must be {k.get('id') in INDEPENDENT_OK}")
    rp = os.path.join(research_dir, "data", "documented-reviews.csv")
    if not os.path.exists(rp): return errs + [f"missing {rp}"]
    rd = csv.DictReader(open(rp, encoding="utf-8", newline=""))
    if rd.fieldnames != COLS: errs.append(f"register: columns must be {COLS}, found {rd.fieldnames}")
    seen = set()
    for i, r in enumerate(rd, 2):
        rid = (r.get("review_id") or "").strip(); where = f"register line {i} ({rid or 'no id'})"
        if not re.fullmatch(r"DR\d{4}", rid): errs.append(f"{where}: review_id must be DRnnnn")
        elif rid.startswith("DR9"): errs.append(f"{where}: DR9xxx ids are reserved for synthetic fixtures")
        if rid in seen: errs.append(f"{where}: duplicate review_id")
        seen.add(rid)
        if r.get("kind") not in DOCUMENTED:
            errs.append(f"{where}: kind '{r.get('kind')}' cannot be registered here (only {sorted(DOCUMENTED)}); other kinds live in their own records")
        known = ids_in(research_dir, r.get("record_type", ""))
        if known is None: errs.append(f"{where}: record_type must be claim, source or edge")
        elif r.get("record_id") not in known: errs.append(f"{where}: record {r.get('record_id')} not found")
        for f in ("scope", "reviewer_role", "documentation"):
            if not (r.get(f) or "").strip(): errs.append(f"{where}: {f} is empty")
        if NAMEY.search(r.get("reviewer_role") or ""): errs.append(f"{where}: reviewer_role names a person; record a role only")
        if UPGRADE.search(r.get("documentation") or ""):
            errs.append(f"{where}: documentation points at an existing reading, match or review event; a documented review is a new review, not an upgrade")
        rv, rc = date(r.get("reviewed_on") or ""), date(r.get("recorded_on") or "")
        if not rv or not rc: errs.append(f"{where}: reviewed_on and recorded_on must be ISO dates"); continue
        if adopted and (rv < adopted or rc < adopted): errs.append(f"{where}: dated before the vocabulary was adopted ({adopted}); no backdating")
        if rc < rv: errs.append(f"{where}: recorded_on is before reviewed_on")
        if rv > today or rc > today: errs.append(f"{where}: dated in the future")
    return errs


def self_test():
    base = os.path.join(ROOT, "research")
    good_row = {"review_id": "DR0001", "kind": "documented-human-editorial-review", "record_type": "claim", "record_id": "C001",
                "scope": "Passage and figures of the claim", "reviewer_role": "editor", "reviewed_on": "2027-01-05",
                "documentation": "Editorial log entry 2027-01-05", "recorded_on": "2027-01-05"}
    today = datetime.date(2027, 2, 1)
    cases = [
        ("empty register passes", [], 0),
        ("one documented review passes", [good_row], 0),
        ("backdated before adoption", [dict(good_row, reviewed_on="2026-11-30", recorded_on="2026-11-30")], 1),
        ("historical reading upgraded", [dict(good_row, documentation="Upgrade of RV0044")], 1),
        ("automated match upgraded", [dict(good_row, documentation="passage_found in claim-passages")], 1),
        ("AI-assisted kind registered as a review", [dict(good_row, kind="ai-assisted-reading")], 1),
        ("unknown kind", [dict(good_row, kind="human-verified")], 1),
        ("fixture id in the real register", [dict(good_row, review_id="DR9001")], 1),
        ("reviewer named", [dict(good_row, reviewer_role="Dr Asha Rao")], 1),
        ("record missing", [dict(good_row, record_id="C9999")], 1),
        ("future date", [dict(good_row, reviewed_on="2027-06-01", recorded_on="2027-06-01")], 1),
        ("recorded before reviewed", [dict(good_row, recorded_on="2027-01-04")], 1),
        ("duplicate id", [good_row, good_row], 1),
    ]
    ok_all = True
    for name, rows, want_errs in cases:
        tmp = tempfile.mkdtemp(prefix="provenance-test-")
        try:
            os.makedirs(os.path.join(tmp, "data"))
            shutil.copy(os.path.join(base, "data", "review-provenance.yml"), os.path.join(tmp, "data"))
            shutil.copy(os.path.join(base, "data", "claims.csv"), os.path.join(tmp, "data"))
            shutil.copy(os.path.join(base, "data", "sources.csv"), os.path.join(tmp, "data"))
            with open(os.path.join(tmp, "data", "documented-reviews.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(rows)
            errs = check(tmp, today=today)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        ok = bool(errs) == bool(want_errs)
        ok_all &= ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f" ({errs[0]})" if errs and ok else ""))
    # the vocabulary itself: removing a kind or letting an AI reading count as human review must fail
    for name, mut in [("kind removed", lambda t: t.replace("  - id: ai-assisted-reading", "  - id: ai-reading")),
                      ("AI reading allowed as human review", lambda t: t.replace("does_not_show: Human editorial review or independent verification.\n    may_be_described_as_human_review: false",
                                                                                    "does_not_show: Human editorial review or independent verification.\n    may_be_described_as_human_review: true"))]:
        tmp = tempfile.mkdtemp(prefix="provenance-test-")
        try:
            os.makedirs(os.path.join(tmp, "data"))
            t = open(os.path.join(base, "data", "review-provenance.yml"), encoding="utf-8").read()
            m = mut(t); assert m != t, name
            open(os.path.join(tmp, "data", "review-provenance.yml"), "w", encoding="utf-8").write(m)
            shutil.copy(os.path.join(base, "data", "documented-reviews.csv"), os.path.join(tmp, "data"))
            errs = check(tmp, today=today)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        ok = bool(errs); ok_all &= ok
        print(f"  {'ok  ' if ok else 'FAIL'} vocabulary: {name}")
    print("review provenance self-test:", "all cases behaved as expected" if ok_all else "FAILED")
    return 0 if ok_all else 1


def main(argv):
    if "--self-test" in argv: return self_test()
    research_dir = argv[0] if argv else os.path.join(ROOT, "research")
    errs = check(research_dir)
    for e in errs: print("ERROR", e)
    n = sum(1 for _ in csv.DictReader(open(os.path.join(research_dir, "data", "documented-reviews.csv"), encoding="utf-8"))) if not errs else "?"
    print(f"review provenance: {len(errs)} problem(s); six kinds defined; {n} documented review(s) registered")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
