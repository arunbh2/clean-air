"""Check what each citation on a systems-map link establishes (CA-02C.2).

Run:  python3 tools/check_edge_evidence.py [research_dir] [dist_dir]
      python3 tools/check_edge_evidence.py --self-test        (every injected fault must be caught; clean controls must pass)

Two results, reported separately (docs/edge-evidence.md):
  structural  every (edge, claim) pair in edges.csv has exactly one use row; known roles, designs, support and assessment
              states; no false support label (context or node-only records never "support" a link); no modelled record
              labelled as an observation; no reasoned hypothesis presented as measured; review events exist, belong to the
              claim and are still effective; claim and link fingerprints are current; places appear in the claim's geography;
              an AI-prepared or automated assessment is never marked editorial
  editorial   each Strong or Moderate link either has a fitting, editorially accepted supporting use or is a listed legacy case
              (edge-evidence-backlog.csv). A new shortfall blocks. The backlog may only shrink against the trusted base.
              Built map pages never say the backlog is cleared.
"""
import csv, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "research", "analysis"))
import edge_evidence as EE
import reviews as RV

CLEARED = re.compile(r"\b(all|every) (links?|connections?|edges?|citations?) (has|have|are|is) (now )?(been )?(reviewed|verified|checked|assessed)\b"
                     r"|\bbacklog (is |has been )?(cleared|complete|closed)\b", re.I)
BACKLOG = "research/systems-map/edge-evidence-backlog.csv"


def base_backlog(root):
    """Edge IDs in the backlog at the trusted base, or None when no base is available."""
    def git(*a):
        return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    ref = os.environ.get("EDGE_EVIDENCE_BASE")
    if not ref:
        if git("rev-parse", "--verify", "-q", "origin/main").returncode: return None
        head_branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        ref = git("rev-parse", "HEAD^1").stdout.strip() if head_branch == "main" else git("merge-base", "HEAD", "origin/main").stdout.strip()
    if not ref: return None
    r = git("show", f"{ref}:{BACKLOG}")
    if r.returncode: return set()   # the file did not exist at the base: this is the migration
    return {row["edge_id"] for row in csv.DictReader(r.stdout.splitlines())}


def check(res, dist=None, root=None, require_base=False):
    X = EE.load(res)
    s = EE.structural(X); ed = EE.editorial(X); e = EE.ratchet(X, ed)
    if root:
        base = base_backlog(root)
        now = {b["edge_id"] for b in X["backlog"]}
        if base is None:
            if require_base: e.append("editorial: backlog growth was NOT checked (no trusted base; fetch origin/main or set EDGE_EVIDENCE_BASE)")
        elif base:   # after migration the list may only shrink
            for x in sorted(now - base): e.append(f"editorial: {x} was added to the legacy backlog; a new shortfall needs evidence, not a backlog entry")
    if dist:
        for rel in ("systems-map/index.html", "systems-map/links.html", "systems-map/method.html", "systems-map/index.md", "systems-map/links.md"):
            p = os.path.join(dist, rel)
            if os.path.exists(p) and CLEARED.search(open(p, encoding="utf-8").read()):
                e.append(f"editorial: {rel} says the evidence backlog is cleared or that every link has been reviewed")
    return X, s, ed, e


def report(X, s, ed, e):
    cov = EE.coverage(X)
    ok = sum(v["sufficient"] for v in ed.values())
    for x in s: print("STRUCTURAL", x)
    for x in e: print("EDITORIAL", x)
    print(f"edge evidence: {cov['edges']} links, {cov['uses']} uses of {cov['claims']} claims "
          f"({', '.join(f'{k} {v}' for k, v in sorted(cov['by_assessment'].items()))}); "
          f"structural {len(s)} error(s); editorial {ok} of {len(ed)} Strong/Moderate links supported by a fitting editorial use, "
          f"{len(ed) - ok} listed for review, {len(e)} blocking")


# ---------------- self-test ----------------
def _copy():
    d = tempfile.mkdtemp(prefix="ee-")
    shutil.copytree(os.path.join(ROOT, "research"), os.path.join(d, "research"), ignore=shutil.ignore_patterns("__pycache__"))
    return d


def _uses(res): return EE._rows(os.path.join(res, "systems-map", "edge-evidence.csv"))
def _put(res, rows): EE.write_uses(os.path.join(res, "systems-map", "edge-evidence.csv"), rows)


def _edit_edge(res, eid, **kv):
    p = os.path.join(res, "systems-map", "edges.csv")
    rows = list(csv.DictReader(open(p, encoding="utf-8", newline=""))); hdr = list(rows[0].keys())
    for r in rows:
        if r["edge_id"] == eid: r.update(kv)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=hdr, lineterminator="\n"); w.writeheader(); w.writerows(rows)


def _editorial_fixture(res, eid, cid, **kv):
    """Turn one use into an editorial decision by a (fixture) human editor, stamped against current data."""
    X = EE.load(res); rows = _uses(res)
    for r in rows:
        if (r["edge_id"], r["claim_id"]) == (eid, cid):
            r.update(role="observed-link", design="survey", support="supports", place="", period="x", shows="x", limit="x",
                     assessment="editorial", assessed_by="Editor (fixture)", assessed="2026-12-23", **EE.stamp(X, eid, cid))
            r.update(kv)
    _put(res, rows)


def _append_review(res, cid, supersedes):
    p = os.path.join(res, "data", "review-events.csv")
    ev = RV.read_events(res); R = RV.registers(res)
    n = max(int(e["event_id"][2:]) for e in ev) + 1
    e = {f: "" for f in RV.FIELDS}
    prev = next(x for x in ev if x["event_id"] == supersedes)
    e.update(event_id=f"RV{n:04d}", claim_id=cid, claim_sha=RV.claim_sha(R["claims"][cid]["claim"]), scope="part: fixture",
             decision=prev["decision"], source_ids=prev["source_ids"], locator=prev["locator"] + " (fixture)", rationale="fixture",
             reviewed="2026-12-24", date_precision="day", origin="review", supersedes=supersedes)
    e["event_hash"] = RV.event_hash(e)
    RV.write_csv(p, RV.FIELDS, ev + [e])
    view = RV.resolve(res)[1]
    open(os.path.join(res, "data", "passage-reviews.csv"), "w", encoding="utf-8", newline="").write(RV.view_text(view))
    return e["event_id"]


def self_test():
    cases = []   # (name, mutate(res), expect_structural_substr or None, expect_editorial_substr or None)

    def drop_row(res):
        _put(res, [r for r in _uses(res) if (r["edge_id"], r["claim_id"]) != ("E01", "C028")])
    cases.append(("missing pair", drop_row, "missing use E01/C028", None))

    def dup_row(res):
        rows = _uses(res); _put(res, rows + [rows[0]])
    cases.append(("duplicate pair", dup_row, "duplicate use", None))

    def orphan(res):
        rows = _uses(res); r = dict(rows[0]); r["claim_id"] = "C290"; _put(res, rows + [r])
    cases.append(("orphan pair", orphan, "orphan use", None))

    def unknown_role(res):
        rows = _uses(res); rows[0]["role"] = "proves-it"; _put(res, rows)
    cases.append(("unknown role", unknown_role, "unknown role", None))

    def ctx_support(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E06", "C179"): r["support"] = "supports"
        _put(res, rows)
    cases.append(("context labelled as support", ctx_support, "false support label", None))

    def model_observed(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E62", "C289"): r["role"] = "observed-link"
        _put(res, rows)
    cases.append(("model labelled observed", model_observed, "modelled record is labelled as a direct observation", None))

    def hyp_measured(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E60", "C281"): r.update(role="observed-link", support="supports")
        _put(res, rows)
    cases.append(("hypothesis labelled measured", hyp_measured, "reasoned hypothesis is presented as measured", None))

    def wrong_geo(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E03", "C148"): r["place"] = "Delhi"
        _put(res, rows)
    cases.append(("wrong geography", wrong_geo, "wrong geography", None))

    def ai_editorial(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E61", "C288"): r["assessment"] = "editorial"
        _put(res, rows)
    cases.append(("AI draft marked editorial", ai_editorial, "cannot be marked editorial", None))

    def pending_with_label(res):
        rows = _uses(res)
        for r in rows:
            if r["assessment"] == "pending": r["support"] = "supports"; break
        _put(res, rows)
    cases.append(("pending use with a support label", pending_with_label, "a pending use has role unassessed", None))

    def bad_source(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E61", "C288"): r["source_ids"] = "S184"
        _put(res, rows)
    cases.append(("source not cited by the claim", bad_source, "is not cited by C288", None))

    # review events: E35/C036 has an effective review event
    def no_event(res): _editorial_fixture(res, "E35", "C036", review_event="")
    cases.append(("review event omitted", no_event, "record the event this assessment relied on", None))

    def wrong_event(res): _editorial_fixture(res, "E35", "C036", review_event="RV0011")
    cases.append(("wrong review event (another claim)", wrong_event, "is for C031, not C036", None))

    def missing_event(res): _editorial_fixture(res, "E35", "C036", review_event="RV9999")
    cases.append(("nonexistent review event", missing_event, "does not exist", None))

    def superseded(res):
        _editorial_fixture(res, "E35", "C036")
        head = RV.resolve(res)[0]["C036"]["event_id"]
        _append_review(res, "C036", head)
    cases.append(("supersession flags the use (never repointed)", superseded, "reassess: the review changed", None))

    for field, val in (("to", "work-exposure"), ("direction", "decrease"), ("mechanism", "Changed wording."), ("geography", "Nepal"),
                       ("relation_kind", "associative")):
        def chg(res, field=field, val=val): _edit_edge(res, "E61", **{field: val})
        cases.append((f"link {field} changed", chg, "reassess: the link's assertion changed", None))

    def claim_changed(res):
        p = os.path.join(res, "data", "claims.csv")
        b = open(p, encoding="utf-8", newline="").read()
        b = b.replace("short-lived greenhouse gas that is also an air pollutant", "short-lived greenhouse gas and air pollutant", 1)
        open(p, "w", encoding="utf-8", newline="").write(b)
    cases.append(("claim changed", claim_changed, "reassess: the claim", None))

    def conflict(res):
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E06", "C179"): r["support"] = "conflicts"
        _put(res, rows)
        p = os.path.join(res, "systems-map", "edge-evidence-backlog.csv")
        _rw_backlog(p, drop="E06")
    cases.append(("conflicting evidence triggers review", conflict, None, "conflicting evidence (C179): review triggered"))

    def ctx_only_editorial(res):
        _editorial_fixture(res, "E06", "C179", role="context", design="planned-study", support="qualifies")
        _rw_backlog(os.path.join(res, "systems-map", "edge-evidence-backlog.csv"), drop="E06")
    cases.append(("context-only editorial use is not sufficient", ctx_only_editorial, None, "E06 (Moderate) is not supported"))

    def model_not_fit(res):
        _editorial_fixture(res, "E62", "C289", role="modelled-link", design="health-impact-model", place="Global")
        _rw_backlog(os.path.join(res, "systems-map", "edge-evidence-backlog.csv"), drop="E62")
    cases.append(("global model does not fit an associative link", model_not_fit, None, "no assessed use fits a associative link"))

    def draft_only(res):
        _rw_backlog(os.path.join(res, "systems-map", "edge-evidence-backlog.csv"), drop="E61")
    cases.append(("a fitting draft is never sufficient", draft_only, None, "only in drafts awaiting the editor"))

    def geo_outside(res):
        _edit_edge(res, "E43", geography="Bihar")          # the link is narrowed first, then the use is assessed against it
        _editorial_fixture(res, "E43", "C191", design="single-case", place="Jashore")
        _rw_backlog(os.path.join(res, "systems-map", "edge-evidence-backlog.csv"), drop="E43")
    cases.append(("supporting use outside the link's places", geo_outside, None, "outside the link's stated places"))

    def new_strong(res):
        _edit_edge(res, "E60", relation_kind="causal", strength="Moderate")
    cases.append(("link upgraded without evidence", new_strong, None, "E60 (Moderate) is not supported"))

    results = []
    for name, mut, exp_s, exp_e in cases:
        d = _copy(); res = os.path.join(d, "research")
        try:
            mut(res)
            X, s, ed, e = check(res)
            hit_s = exp_s is None or any(exp_s in x for x in s)
            hit_e = exp_e is None or any(exp_e in x for x in e)
            results.append((name, hit_s and hit_e and (s or e), s[:2] + e[:2]))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    # clean controls: must pass
    controls = []
    d = _copy(); res = os.path.join(d, "research")
    try:
        X, s, ed, e = check(res); controls.append(("repository as is", not s and not e, s + e))
        # a sufficient editorial use leaves the backlog (control: correct handling, not an error)
        _editorial_fixture(res, "E22", "C052", design="cross-sectional", place="India")
        X, s, ed, e = check(res); controls.append(("editorial observed use makes E22 sufficient", not s and ed["E22"]["sufficient"], s))
        # unrelated edits do not invalidate other uses
        _edit_edge(res, "E61", strength_reason="Reworded reason.", uncertainty="Reworded uncertainty.")
        X, s, ed, e = check(res); controls.append(("rating wording and uncertainty edits do not flag uses", not s, s))
        # two uses of one claim with different roles stay independent
        rows = _uses(res)
        for r in rows:
            if (r["edge_id"], r["claim_id"]) == ("E27", "C054"): r.update(role="context", design="document-review", support="qualifies")
        _put(res, rows)
        X, s, ed, e = check(res)
        u = {(r["edge_id"], r["claim_id"]): r for r in X["uses"]}
        controls.append(("one claim, two roles on two links", not s and u[("E27", "C054")]["role"] == "context" and u[("E31", "C054")]["role"] == "observed-link", s))
        # a changed claim flags only the uses of that claim
        p = os.path.join(res, "data", "claims.csv")
        b = open(p, encoding="utf-8", newline="").read().replace("short-lived greenhouse gas that is also an air pollutant", "short-lived greenhouse gas and air pollutant", 1)
        open(p, "w", encoding="utf-8", newline="").write(b)
        X, s, ed, e = check(res)
        controls.append(("a changed claim flags only its own uses", s and all("C288" in x for x in s), s))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    bad = [r for r in results if not r[1]] + [c for c in controls if not c[1]]
    for name, ok, info in results + controls:
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {info}"))
    print(f"self-test: {sum(1 for r in results if r[1])}/{len(results)} injected faults caught; "
          f"{sum(1 for c in controls if c[1])}/{len(controls)} clean controls handled correctly")
    return 1 if bad else 0


def _rw_backlog(p, drop):
    rows = list(csv.DictReader(open(p, encoding="utf-8", newline="")))
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=EE.BACKLOG_FIELDS, lineterminator="\n"); w.writeheader()
        w.writerows([r for r in rows if r["edge_id"] != drop])


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    res = args[0] if args else os.path.join(ROOT, "research")
    dist = args[1] if len(args) > 1 else None
    X, s, ed, e = check(res, dist, root=ROOT, require_base="--require-base" in sys.argv)
    report(X, s, ed, e)
    sys.exit(1 if s or e else 0)
