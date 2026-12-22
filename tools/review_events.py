#!/usr/bin/env python3
"""The one route for passage review records (research/data/review-events.csv). See docs/review-history.md.

  python3 tools/review_events.py validate            ledger rules, and the committed view matches the ledger (no writes)
  python3 tools/review_events.py show C102 [C042]     every event for a claim, oldest first, and which one is effective
  python3 tools/review_events.py view C102            the claim's row in the compatibility view, from the ledger
  python3 tools/review_events.py preview --claim C042 --decision located --sources S017 --locator "..." \
          --rationale "..." [--scope "part: ..."] [--correction CR014] [--origin review|carried] [--date YYYY-MM-DD]
                                                     the event that apply would append and the view change; no writes
  python3 tools/review_events.py apply  (same flags)  append the event (superseding the current effective one) and
                                                     regenerate research/data/passage-reviews.csv
  python3 tools/review_events.py check-base [--base REF]
                                                     every event in the trusted base is still present, unchanged and
                                                     in order (append-only). REF defaults to the merge base with
                                                     origin/main, or the first parent when HEAD is main. Fails when no
                                                     base can be read (for example a shallow clone); it never skips.
  python3 tools/review_events.py import               one-time migration from passage-reviews.csv and Git history;
                                                     does nothing once the ledger exists
  python3 tools/review_events.py --self-test          injected faults must fail and valid changes must pass

Rollback is a new event that supersedes the one being withdrawn; events are never edited or deleted.
"""
import argparse, csv, datetime, io, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import reviews as RV  # noqa: E402

RES = os.path.join(ROOT, "research")


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd or ROOT, capture_output=True, text=True)


def validate(res=RES, quiet=False):
    heads, view, errs = RV.resolve(res)
    cur = open(os.path.join(res, RV.VIEW), encoding="utf-8", newline="").read() if os.path.exists(os.path.join(res, RV.VIEW)) else ""
    if RV.view_text(view) != cur:
        errs.append("passage-reviews.csv differs from the view generated from review-events.csv "
                    "(edit reviews only through tools/review_events.py apply; it regenerates the view)")
    if not quiet:
        for e in errs: print("ERROR", e)
        print(f"review history: {len(RV.read_events(res))} events, {len(heads)} effective reviews, {len(errs)} errors")
    return errs


def next_id(ev):
    return f"RV{max([int(e['event_id'][2:]) for e in ev] + [0]) + 1:04d}"


def make_event(res, a):
    R = RV.registers(res)
    if a.claim not in R["claims"]: sys.exit(f"unknown claim {a.claim}")
    ev = RV.read_events(res)
    heads, _, _ = RV.resolve(res, ev, R)
    prev = heads.get(a.claim)
    e = {"event_id": next_id(ev), "claim_id": a.claim, "claim_sha": RV.claim_sha(R["claims"][a.claim]["claim"]),
         "scope": a.scope, "decision": a.decision, "source_ids": a.sources, "locator": a.locator, "rationale": a.rationale,
         "reviewed": a.date or datetime.date.today().isoformat(), "date_precision": "day", "origin": a.origin, "recorded_in": "",
         "supersedes": prev["event_id"] if prev else "", "correction_id": a.correction or ""}
    e["event_hash"] = RV.event_hash(e)
    return ev, e


def preview_or_apply(res, a, apply):
    ev, e = make_event(res, a)
    _, _, before = RV.resolve(res, ev)
    heads, view, after = RV.resolve(res, ev + [e])
    # refuse errors this event introduces or leaves on its own claim; earlier problems elsewhere are reported, not blocking
    errs = [x for x in after if x not in before or x.startswith(a.claim + ":")]
    for x in after:
        if x not in errs: print("NOTE (unrelated, existing):", x)
    old = {r["claim_id"]: r for r in csv.DictReader(open(os.path.join(res, RV.VIEW), encoding="utf-8"))}
    new = {r["claim_id"]: r for r in view}
    print("event:", {k: v for k, v in e.items()})
    print("view before:", old.get(a.claim)); print("view after: ", new.get(a.claim))
    for x in errs: print("ERROR", x)
    if errs: return 1
    if apply:
        RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev + [e])
        with open(os.path.join(res, RV.VIEW), "w", encoding="utf-8", newline="") as fh: fh.write(RV.view_text(view))
        print(f"appended {e['event_id']}; view regenerated")
    return 0


def resolve_base(base):
    if base: return base
    if os.environ.get("REVIEW_EVENTS_BASE"): return os.environ["REVIEW_EVENTS_BASE"]
    head = git("rev-parse", "HEAD").stdout.strip()
    main = git("rev-parse", "--verify", "-q", "origin/main").stdout.strip()
    if main and main != head:
        mb = git("merge-base", "HEAD", "origin/main").stdout.strip()
        if mb and mb != head: return mb
    return "HEAD^1"   # on main (or with no main ref): the previous commit on the first-parent line


def check_base(res=RES, base=None):
    ref = resolve_base(base)
    sha = git("rev-parse", "--verify", "-q", ref + "^{commit}").stdout.strip()
    if not sha:
        print(f"ERROR review history: trusted base {ref!r} is not available (shallow clone or no Git history); "
              f"append-only was NOT checked. Fetch history (fetch-depth: 0) or pass --base.")
        return 1
    rel = os.path.relpath(os.path.join(res, RV.LEDGER), ROOT)
    old = git("show", f"{sha}:{rel}")
    if old.returncode != 0:
        print(f"review history: base {sha[:7]} has no ledger yet; nothing to protect"); return 0
    before = list(csv.DictReader(io.StringIO(old.stdout)))
    now = RV.read_events(res)
    errs = []
    if len(now) < len(before): errs.append(f"{len(before) - len(now)} accepted events deleted since {sha[:7]}")
    for i, b in enumerate(before):
        if i >= len(now): break
        if now[i] != b: errs.append(f"accepted event {b['event_id']} edited, moved or replaced since {sha[:7]} (now {now[i].get('event_id')})")
    for x in errs: print("ERROR", x)
    print(f"review history append-only against {ref} ({sha[:7]}): {len(before)} accepted, {len(now) - len(before)} appended, {len(errs)} errors")
    return 1 if errs else 0


def do_import(res=RES):
    """One-time migration. Every row in passage-reviews.csv becomes an 'imported' event; any earlier distinct version
    of a row found in Git history becomes a 'recovered' event that the later one supersedes. Each event's claim_sha
    is the claim text at the commit that recorded the row. Nothing is inferred from dates alone."""
    if os.path.exists(os.path.join(res, RV.LEDGER)):
        print("ledger exists: import already done, 0 events added"); return 0
    rel = os.path.relpath(os.path.join(res, RV.VIEW), ROOT)
    commits = [l.split()[0] for l in git("log", "--format=%H", "--reverse", "--", rel).stdout.split("\n") if l]
    hist = {}
    for h in commits:
        rows = list(csv.DictReader(io.StringIO(git("show", f"{h}:{rel}").stdout)))
        claims = {r["claim_id"]: r["claim"] for r in csv.DictReader(io.StringIO(git("show", f"{h}:research/data/claims.csv").stdout))}
        for r in rows:
            vs = hist.setdefault(r["claim_id"], [])
            if not vs or vs[-1][0] != r: vs.append((r, h, claims.get(r["claim_id"], "")))
    R = RV.registers(res)
    cur = list(csv.DictReader(open(os.path.join(res, RV.VIEW), encoding="utf-8")))
    ev, n = [], 0
    for r in cur:
        vs = hist.get(r["claim_id"]) or []
        if not vs or vs[-1][0] != r: sys.exit(f"{r['claim_id']}: current row not found in history; commit it before importing")
        prev = None
        for j, (row, h, text) in enumerate(vs):
            n += 1
            sha = RV.claim_sha(text)
            cr = ""
            if prev and prev["claim_sha"] != sha:
                cr = next((c["correction_id"] for c in R["corrections"] if c["record_id"] == r["claim_id"]
                           and RV.claim_sha(c["old_text"]) == prev["claim_sha"] and RV.claim_sha(c["new_text"]) == sha), "")
            e = {"event_id": f"RV{n:04d}", "claim_id": row["claim_id"], "claim_sha": sha, "scope": "claim",
                 "decision": row["decision"], "source_ids": row["source_ids"], "locator": row["passage_pointer"],
                 "rationale": row["reviewer_note"], "reviewed": row["reviewed"], "date_precision": "day",
                 "origin": "imported" if j == len(vs) - 1 else "recovered", "recorded_in": h[:7],
                 "supersedes": prev["event_id"] if prev else "", "correction_id": cr}
            e["event_hash"] = RV.event_hash(e)
            ev.append(e); prev = e
    RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev)
    print(f"imported {sum(e['origin'] == 'imported' for e in ev)} rows and recovered {sum(e['origin'] == 'recovered' for e in ev)} earlier versions")
    return 0


# ---------------------------------------------------------------- self-test
def _copy():
    tmp = tempfile.mkdtemp(prefix="ca-rev-")
    res = os.path.join(tmp, "research")
    shutil.copytree(RES, res, ignore=shutil.ignore_patterns("exports", "signals", "report", "themes", "breath-of-change", "__pycache__"))
    return tmp, res


def _ev(res):
    return RV.read_events(res)


def _put(res, ev, rehash=True):
    if rehash:
        for e in ev: e["event_hash"] = RV.event_hash(e)
    RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev)


def _append(res, **kw):
    ev = _ev(res); R = RV.registers(res)
    heads, _, _ = RV.resolve(res, ev, R)
    cid = kw.get("claim_id", "C042"); prev = heads[cid]
    e = dict(prev); e.update(event_id=next_id(ev), origin="review", recorded_in="", supersedes=prev["event_id"],
                             claim_sha=RV.claim_sha(R["claims"][cid]["claim"]), reviewed="2026-12-22", correction_id="")
    e.update(kw); e["event_hash"] = RV.event_hash(e)
    _put(res, ev + [e], rehash=False)
    return e


def _regen(res):
    _, view, _ = RV.resolve(res)
    with open(os.path.join(res, RV.VIEW), "w", encoding="utf-8", newline="") as fh: fh.write(RV.view_text(view))


def _csv(res, name, key, kid, **kw):
    p = os.path.join(res, "data", name); rows = list(csv.DictReader(open(p, encoding="utf-8"))); f = list(rows[0])
    for r in rows:
        if r[key] == kid: r.update(kw)
    RV.write_csv(p, f, rows)


def self_test():
    import importlib
    DEC = importlib.import_module("decisions")
    fails = total = 0
    def report(ok, label, extra=""):
        nonlocal fails, total
        total += 1; fails += not ok
        print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  {extra}"))
    def errs_of(res): return validate(res, quiet=True)
    def case(label, mutate, want=None, ok_if=None):
        tmp, res = _copy()
        try:
            mutate(res); e = errs_of(res)
            if want is None:
                good = not e and (ok_if(res) if ok_if else True)
                report(good, label, e[:3])
            else:
                report(any(want in x for x in e), label, e[:3])
        finally:
            shutil.rmtree(tmp)
    base_view = open(os.path.join(RES, RV.VIEW), encoding="utf-8").read()
    case("current ledger is valid and reproduces the committed view", lambda r: None)
    # import is once only
    def reimport(res):
        out = io.StringIO(); old = sys.stdout; sys.stdout = out
        try: do_import(res)
        finally: sys.stdout = old
        assert "0 events added" in out.getvalue()
    case("import run again adds nothing", reimport)
    # view stable under harmless permutation of unrelated columns? rows: reorder the view file -> drift
    def permute_view(res):
        p = os.path.join(res, RV.VIEW); lines = open(p, encoding="utf-8").read().splitlines(True); lines[1], lines[2] = lines[2], lines[1]
        open(p, "w", encoding="utf-8").write("".join(lines))
    case("hand edit of the view (rows swapped) is caught as drift", permute_view, "differs from the view generated")
    def permute_ledger_rows(res):
        ev = _ev(res); i = next(k for k, e in enumerate(ev) if e["claim_id"] == "C102")
        ev[i], ev[i + 1] = ev[i + 1], ev[i]; _put(res, ev, rehash=False)
    case("reordering accepted events is caught (append-only order)", permute_ledger_rows, "out of order")
    case("same-date valid succession: a new review the same day supersedes cleanly",
         lambda r: (_append(r, claim_id="C212", reviewed="2026-12-22", rationale="Same-day fixture re-read.", origin="review",
                            correction_id="CR012" if False else ""), _regen(r)), None)
    case("editing an accepted event is caught without Git history", lambda r: (_put(r, [dict(e, rationale=e["rationale"] + " x") if e["claim_id"] == "C004" else e for e in _ev(r)], rehash=False)), "event_hash does not match")
    case("deleting an accepted event breaks the chain (C102 loses its earlier review)",
         lambda r: _put(r, [e for e in _ev(r) if not (e["claim_id"] == "C102" and e["origin"] == "recovered")], rehash=False), "supersedes RV")
    case("fork: two events supersede the same review", lambda r: (_append(r, claim_id="C004", rationale="a"), _append(r, claim_id="C004", rationale="b", supersedes=next(e["supersedes"] for e in reversed(_ev(r)) if e["claim_id"] == "C004"))), "fork")
    case("two effective reviews for one claim (no supersedes)", lambda r: _append(r, claim_id="C004", supersedes=""), "two effective reviews")
    case("cross-claim supersession", lambda r: _append(r, claim_id="C004", supersedes=next(e["event_id"] for e in _ev(r) if e["claim_id"] == "C008")), "another claim")
    case("dangling predecessor", lambda r: _append(r, claim_id="C004", supersedes="RV9999"), "does not exist")
    def cycle(res):
        ev = _ev(res); ids = [e["event_id"] for e in ev if e["claim_id"] == "C102"]
        _put(res, [dict(e, supersedes=ids[1]) if e["event_id"] == ids[0] else e for e in ev])
    case("cycle: C102's earlier event made to supersede its later one", cycle, "comes later")
    case("duplicate event ID", lambda r: _put(r, _ev(r) + [dict(_ev(r)[0])], rehash=False), "duplicate event_id")
    case("unknown claim", lambda r: _put(r, _ev(r) + [dict(_ev(r)[0], event_id="RV9000", claim_id="C999", supersedes="")]), "unknown claim")
    case("unknown source", lambda r: _append(r, claim_id="C004", source_ids="S999"), "unknown source")
    case("stale: the claim text changes and no new review follows", lambda r: _csv(r, "claims.csv", "claim_id", "C004", claim="A changed claim text for the fixture."), "earlier version of the claim")
    case("stale: the effective review relies on a source the claim no longer cites", lambda r: _csv(r, "claims.csv", "claim_id", "C042", source_ids="S018"), "no longer cites")
    case("withdrawn or unreachable source behind an effective review", lambda r: _csv(r, "sources.csv", "source_id", "S017", access_status="unreachable"), "unreachable")
    case("text change through supersession without a linking correction", lambda r: (_csv(r, "claims.csv", "claim_id", "C004", claim="Changed text."), _append(r, claim_id="C004", claim_sha=RV.claim_sha("Changed text."))), "without a correction")
    case("carried review without a 'reworded' correction (meaning changed)", lambda r: _append(r, claim_id="C042", origin="carried", correction_id="CR014"), "needs a 'reworded' correction")
    case("partial review cannot override a reviewer-located passage", lambda r: (_append(r, claim_id="C004", decision="partial"), _regen(r)) if RV.registers(r)["passages"]["C004"]["method"].startswith("manual review: reviewer located") else _append(r, claim_id=next(c for c, p in RV.registers(r)["passages"].items() if p["method"].startswith("manual review: reviewer located") and c != "C042"), decision="partial"), "relies on a located review")
    case("old-version leakage: the recovered C102 review never becomes the view row", lambda r: None,
         ok_if=lambda r: (lambda row, old: row["decision"] == "located" and row["passage_pointer"] and old["rationale"] not in open(os.path.join(r, RV.VIEW), encoding="utf-8").read())(
             next(x for x in csv.DictReader(open(os.path.join(r, RV.VIEW), encoding="utf-8")) if x["claim_id"] == "C102"),
             next(e for e in _ev(r) if e["claim_id"] == "C102" and e["origin"] == "recovered")))
    # rollback by a corrective event: restore the earlier decision without deleting anything
    def rollback(res):
        ev = _ev(res); heads, _, _ = RV.resolve(res)
        h = heads["C004"]
        _append(res, claim_id="C004", decision="not_located", rationale="Fixture: wrong."); _regen(res)
        _append(res, claim_id="C004", decision=h["decision"], rationale=h["rationale"], reviewed=h["reviewed"] if h["reviewed"] > "2026-12-22" else "2026-12-22"); _regen(res)
    case("rollback by a corrective event restores the decision; history grows, nothing deleted", rollback, None,
         ok_if=lambda r: [x for x in open(os.path.join(r, RV.VIEW), encoding="utf-8") if x.startswith("C004,")][0].split(",")[1] ==
         [x for x in base_view.splitlines() if x.startswith("C004,")][0].split(",")[1] and len(_ev(r)) == len(RV.read_events(RES)) + 2)
    # decisions: a changed effective review holds the decision that cites it, and only that one
    for label, kw in [("scope-only change (same decision and locator)", dict(scope="part: survey counts only", rationale="Scope fixture.")),
                      ("same decision, different sources read", dict(rationale="Source fixture.")),
                      ("locator change", dict(locator="Another section", rationale="Locator fixture."))]:
        tmp, res = _copy()
        try:
            p = os.path.join(res, "decisions", "decisions.yml")
            import yaml
            doc = yaml.safe_load(open(p, encoding="utf-8"))
            for d in doc["decisions"]: d["status"] = "published"
            with open(p, "w", encoding="utf-8") as fh: yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)
            before = [d["_published"] for d in DEC.load(res)[0]]
            _append(res, claim_id="C042", **kw); _regen(res)
            ds = DEC.load(res)[0]
            report(before == [True, True] and not ds[0]["_published"] and ds[1]["_published"] and not errs_of(res),
                   f"{label} on C042 holds D001 and leaves D002", [d["_published"] for d in ds])
        finally:
            shutil.rmtree(tmp)
    # fresh rebuild without Git history or private files reproduces the view
    tmp = tempfile.mkdtemp(prefix="ca-rev-fresh-")
    try:
        res = os.path.join(tmp, "research"); shutil.copytree(RES, res, ignore=shutil.ignore_patterns("exports", "signals", "__pycache__"))
        os.remove(os.path.join(res, RV.VIEW)); _regen(res)
        same = open(os.path.join(res, RV.VIEW), encoding="utf-8").read() == base_view
        report(same and not os.path.exists(os.path.join(tmp, ".git")), "view rebuilt in a copy without Git history matches the committed view")
    finally:
        shutil.rmtree(tmp)
    # append-only against a base: an edit of an accepted event fails, an appended event passes
    tmp = tempfile.mkdtemp(prefix="ca-rev-git-")
    try:
        repo = os.path.join(tmp, "r"); os.makedirs(os.path.join(repo, "research", "data"))
        shutil.copy(os.path.join(RES, RV.LEDGER), os.path.join(repo, "research", "data"))
        for c in (["init", "-q"], ["add", "."], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"]): git(*c, cwd=repo)
        global ROOT
        old_root = ROOT; ROOT = repo
        try:
            res = os.path.join(repo, "research")
            out = io.StringIO(); so = sys.stdout; sys.stdout = out
            try:
                ok_same = check_base(res, "HEAD") == 0
                ev = _ev(res); ev[3] = dict(ev[3], rationale="edited"); RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev)
                bad_edit = check_base(res, "HEAD") == 1
                ev = RV.read_events(os.path.join(RES)); RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev[:-1])
                bad_del = check_base(res, "HEAD") == 1
                RV.write_csv(os.path.join(res, RV.LEDGER), RV.FIELDS, ev + [dict(ev[-1], event_id="RV9999")])
                ok_app = check_base(res, "HEAD") == 0
                no_base = check_base(res, "no-such-ref") == 1
            finally:
                sys.stdout = so
            report(ok_same and bad_edit and bad_del and ok_app and no_base,
                   "append-only against the trusted base: edit and deletion fail, append passes, a missing base fails loudly",
                   [ok_same, bad_edit, bad_del, ok_app, no_base])
        finally:
            ROOT = old_root
    finally:
        shutil.rmtree(tmp)
    print(f"review history self-test: {total - fails} of {total} cases behaved as expected")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["validate", "show", "view", "preview", "apply", "check-base", "import"])
    ap.add_argument("claims", nargs="*")
    ap.add_argument("--base"); ap.add_argument("--claim"); ap.add_argument("--decision", choices=RV.DECISIONS)
    ap.add_argument("--sources"); ap.add_argument("--locator", default=""); ap.add_argument("--rationale")
    ap.add_argument("--scope", default="claim"); ap.add_argument("--correction"); ap.add_argument("--date")
    ap.add_argument("--origin", default="review", choices=["review", "carried"])
    a = ap.parse_args()
    if a.cmd == "validate": sys.exit(1 if validate() else 0)
    if a.cmd == "import": sys.exit(do_import())
    if a.cmd == "check-base": sys.exit(check_base(base=a.base))
    if a.cmd == "show":
        heads, _, _ = RV.resolve(RES)
        for c in a.claims:
            for e in RV.chain(RES, c):
                eff = "  <- effective" if heads.get(c, {}).get("event_id") == e["event_id"] else ""
                print(f"{e['event_id']}  {e['claim_id']}  {e['reviewed']}  {e['decision']:<11}  {e['origin']:<9}  claim text {e['claim_sha']}  "
                      f"supersedes {e['supersedes'] or '-'}  correction {e['correction_id'] or '-'}{eff}\n    scope: {e['scope']}\n    locator: {e['locator']}\n    rationale: {e['rationale']}")
        sys.exit(0)
    if a.cmd == "view":
        _, view, _ = RV.resolve(RES)
        print(",".join(RV.VIEW_FIELDS))
        for r in view:
            if not a.claims or r["claim_id"] in a.claims: print(RV.view_text([r]).splitlines()[1])
        sys.exit(0)
    if not (a.claim and a.decision and a.sources and a.rationale): sys.exit("preview/apply need --claim, --decision, --sources and --rationale")
    sys.exit(preview_or_apply(RES, a, a.cmd == "apply"))
