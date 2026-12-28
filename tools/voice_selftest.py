"""Self-test for tools/check_voice.py (run: python3 tools/check_voice.py --self-test).

Three parts:
  1. every rule's own examples in tools/voice-rules.json: each 'fail' example fires the rule, each 'pass' example does not;
  2. a miniature build in tools/fixtures/voice/ that exercises the adapters (hidden metadata, link titles, words split by
     tags, quotations, protected historical wording, claim paraphrase, records, agent text files, signal summaries,
     missing outputs and the fixed home label);
  3. the registers: an over-broad exception and an invalid disposition are rejected, and an unused one is reported stale.
Exit code 0 only if every case behaves as expected.
"""
import csv
import io
import os
import tempfile

import check_voice as cv

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "voice")


def rule_hits(rules, text):
    out = set()
    for s in cv.sentences_of(text):
        for r, _hit in cv.match_rules(rules, s):
            out.add(r["id"])
    return out


def part_examples(cfg, rules, fail):
    n = 0
    for r in cfg["rules"]:
        ex = r.get("examples", {})
        if not ex.get("fail"):
            fail(f"rule {r['id']} has no failing example")
        for t in ex.get("fail", []):
            n += 1
            if r["id"] not in rule_hits(rules, t): fail(f"{r['id']} did not fire on its failing example: {t!r}")
        for t in ex.get("pass", []):
            n += 1
            if r["id"] in rule_hits(rules, t): fail(f"{r['id']} fired on its passing example: {t!r}")
    return n


# (case, page, rule, match or None, expected status): status None means the rule must NOT produce an open finding there
FIXTURE_CASES = [
    ("hidden meta violation", "index.html", "A-DIRECTIVE", "must", "open"),
    ("link instruction", "index.html", "A-DIRECTIVE", "should", "open"),
    ("word split by a tag", "index.html", "A-ACCUSE", "negligent", "open"),
    ("claim paraphrase is read", "index.html", "B-HARSH", None, None),
    ("exact quote, then blame outside it", "index.html", "A-ACCUSE", "refused to", "open"),
    ("protected historical wording", "index.html", "A-ACCUSE", "failed", "protected:source-or-historical-words"),
    ("person label", "index.html", "D-PERSON-LABEL", "the elderly", "open"),
    ("ranking", "index.html", "A-RANKING", None, "open"),
    ("em dash entity", "index.html", "A-EMDASH", None, "open"),
    ("injected agent text", "llms-full.txt", "A-DIRECTIVE", "must", "open"),
    ("new signal summary", "signals/signals.json", "A-PROMO", "landmark", "open"),
    ("misleading projection on observed record", "research/data/claims.csv#C902", "C-PROJECTION", None, "open"),
    ("missing required output", "feed.xml", "X-OUTPUT", None, "open"),
]

# sentences that must produce no open hold or review at all
MUST_PASS = [
    ("denial", "The trial does not prove"),
    ("legal obligation", "The rule requires operators"),
    ("official title", "Clean Blue Skies Program"),
    ("court finding", "a Jakarta court found state officials negligent"),
    ("quoted words are other people's", "The plant is a scandal"),
]


def part_fixture(cfg, rules, fail):
    fcfg = dict(cfg, required_outputs=["index.html", "llms-full.txt", "feed.xml"], min_html_pages=1)
    res = cv.scan_dist(os.path.join(FIX, "dist"), rules, fcfg, research_dir=os.path.join(FIX, "research"))
    F = res["findings"]
    n = 0
    for case, page, rule, match, status in FIXTURE_CASES:
        n += 1
        hits = [f for f in F if f["page"] == page and f["rule"] == rule and (match is None or f["match"].lower() == match.lower())]
        if status is None:
            if any(f["status"] == "open" for f in hits): fail(f"fixture '{case}': unexpected open {rule} on {page}")
        elif not any(f["status"] == status for f in hits):
            fail(f"fixture '{case}': expected {rule} {match or ''} with status {status} on {page}; got {[(f['match'], f['status']) for f in hits]}")
    # the claim paraphrase case: Clean Air's own claim text is read even though it is a record
    n += 1
    if not any(f["rule"] == "A-ACCUSE" and "kilns" in f["sentence"] and f["status"] == "open" for f in F):
        fail("fixture 'claim paraphrase is read': blame wording in Clean Air's own claim text was not flagged")
    for case, frag in MUST_PASS:
        n += 1
        bad = [f for f in F if frag in f["sentence"] and f["status"] == "open" and f["severity"] in ("hold", "review")]
        if bad: fail(f"fixture '{case}' should pass but got {[(f['rule'], f['match']) for f in bad]}")
    n += 1
    if any(f["rule"] == "A-EMDASH" and "home" in f["sentence"] for f in F):
        fail("fixture 'fixed home label': the exact accessible name 'Clean Air — home' was flagged")
    n += 1
    projections = [f for f in F if f["rule"] == "C-PROJECTION"]
    if any(f["page"].endswith("#C901") for f in projections): fail("fixture: C901 has no projection wording but was flagged")
    return n


def part_registers(cfg, rules, fail):
    n = 0
    ids = {r["id"] for r in rules}
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "exc.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["page", "rule", "match", "phrase", "reason"])
            w.writerow(["*", "A-ACCUSE", "failed", "failed to", "Too broad: this row must be rejected by the loader."])
            w.writerow(["index.html", "A-ACCUSE", "", "abc", "short"])
            w.writerow(["index.html", "A-ACCUSE", "refused to", "agency refused to publish", "A narrow, well-formed row used to prove stale detection works."])
            w.writerow(["about/x.html", "A-ACCUSE", "blamed", "nothing matches this phrase", "A row that matches no finding and must be reported as stale."])
        exc, problems = cv.load_exceptions(p, ids)
        n += 1
        if not any("too broad" in x for x in problems): fail("registers: a '*' page scope was not rejected")
        n += 1
        if not any("no exact matched wording" in x for x in problems) or not any("too short" in x for x in problems):
            fail("registers: an exception without wording, phrase or reason was not rejected")
        fcfg = dict(cfg, required_outputs=[], min_html_pages=1)
        res = cv.scan_dist(os.path.join(FIX, "dist"), rules, fcfg, exc=exc[2:], research_dir=os.path.join(FIX, "research"))
        _block, stale = cv.blocking(res, exc[2:], [])
        n += 1
        if not any(f["status"] == "excepted" and f["match"] == "refused to" for f in res["findings"]):
            fail("registers: a narrow exception did not apply")
        n += 1
        if not any(e["page"] == "about/x.html" for e in stale): fail("registers: an unused exception was not reported stale")
        p2 = os.path.join(d, "disp.csv")
        with open(p2, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["rule", "page", "match", "sentence_sha", "disposition", "reason", "prepared_by", "recorded_on"])
            w.writerow(["B-CERTAINTY", "index.html", "proves", "abc", "approved", "Invalid disposition word.", "test", "2026-01-01"])
        _disp, dproblems = cv.load_dispositions(p2)
        n += 1
        if not dproblems: fail("registers: an invalid disposition was accepted")
    n += 1
    a = cv.sha("Fertilizer companies received Rs 1,500 [C303].")
    b = cv.sha("- [C303] Fertilizer companies received Rs 1,500")
    if a != b: fail("registers: sentence fingerprint differs between HTML and Markdown forms of one sentence")
    return n


def part_documented(rules, fail):
    """A human or independent review claim passes only with a registered review of an allowed kind."""
    n = 0
    cases = [
        ("unregistered id still fails", "An independent technical review confirmed the figure (DR0001).", True),
        ("registered independent review passes", "An independent technical review confirmed the figure (DR9001).", False),
        ("editorial review cannot be called independent", "The figures were independently verified (DR9002).", True),
        ("no id at all fails", "The figures were independently verified.", True),
        ("registry removed: the same sentence fails", None, True),
    ]
    for name, text, should_fire in cases:
        n += 1
        if text is None:
            saved = dict(cv.DOCUMENTED); cv.DOCUMENTED = {}
            fired = "A-REVIEW-CLAIM" in rule_hits(rules, "An independent technical review confirmed the figure (DR9001).")
            cv.DOCUMENTED = saved
        else:
            fired = "A-REVIEW-CLAIM" in rule_hits(rules, text)
        if fired != should_fire: fail(f"documented review case '{name}': fired={fired}, expected {should_fire}")
    return n


def run():
    errors = []
    cfg, rules = cv.load_rules()
    # Rule examples that cite a documented review use the synthetic fixture register (DR9xxx ids are reserved for fixtures).
    real_documented = dict(cv.DOCUMENTED)
    cv.DOCUMENTED = cv.load_documented(os.path.join(FIX, "research"))
    total = part_examples(cfg, rules, errors.append)
    total += part_documented(rules, errors.append)
    cv.DOCUMENTED = real_documented
    total += part_fixture(cfg, rules, errors.append)
    total += part_registers(cfg, rules, errors.append)
    for e in errors: print("FAIL", e)
    print(f"voice self-test: {total - len(errors)}/{total} cases behaved as expected (rules version {cfg['version']})")
    return 1 if errors else 0
