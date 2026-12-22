"""Dated exports and their errata (research/exports/errata.yml).

Run:  python3 tools/check_export_errata.py [research_dir] [dist_dir]
      python3 tools/check_export_errata.py --self-test

Rules:
  - every dated export listed in errata.yml is unchanged byte for byte (sha256 matches the recorded value);
  - every correction and claim an erratum cites exists (and the claim is the current, corrected record);
  - any export (Markdown, or PDF text via pdftotext when available) that still contains the old text of a
    claim correction that changed meaning (change_type corrected or withdrawn) has an erratum citing that
    correction, so a stale copy is never left silent. Voice-only rewordings recorded as "Meaning unchanged"
    (change_type reworded, e.g. CR008-CR010) are out of scope: the dated copy does not mislead on them;
  - the erratum sits beside every public link to the file: downloads page, decision brief page, their Markdown
    mirrors and llms-full.txt, with working links to the correction and the claim;
  - the data catalogue lists each erratum with the recorded hash;
  - no erratum says the dated copy was corrected.
"""
import csv, hashlib, json, os, re, shutil, subprocess, sys, tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _text(path):
    if path.endswith(".md"):
        return open(path, encoding="utf-8").read()
    if path.endswith(".pdf") and shutil.which("pdftotext"):
        return subprocess.run(["pdftotext", "-q", path, "-"], capture_output=True, text=True).stdout
    return None


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def check(res, dist):
    errs = []
    ex = os.path.join(res, "exports")
    p = os.path.join(ex, "errata.yml")
    doc = yaml.safe_load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    errata = {e["file"]: e for e in (doc or {}).get("errata") or []}
    note = (doc or {}).get("note", "")
    corr = {r["correction_id"]: r for r in csv.DictReader(open(os.path.join(res, "data", "corrections.csv"), encoding="utf-8"))}
    claims = {r["claim_id"]: r for r in csv.DictReader(open(os.path.join(res, "data", "claims.csv"), encoding="utf-8"))}
    BAD = r"\b(corrected|updated|fixed) (copy|file|version)\b|\bthis (copy|file) (was|has been) corrected\b"
    for nt in [note] + [e.get("note") or "" for e in errata.values()]:   # an entry's own note overrides the shared one
        if re.search(BAD, nt, re.I): errs.append("erratum note says the dated copy was corrected"); break
    for f, e in errata.items():
        fp = os.path.join(ex, f)
        if not os.path.exists(fp): errs.append(f"{f}: listed in errata.yml but missing"); continue
        h = hashlib.sha256(open(fp, "rb").read()).hexdigest()
        if h != e.get("sha256"): errs.append(f"{f}: dated export changed (sha256 {h[:12]} != recorded {str(e.get('sha256'))[:12]})")
        for c in e.get("correction_ids") or []:
            if c not in corr: errs.append(f"{f}: erratum cites unknown correction {c}")
        for c in e.get("claim_ids") or []:
            if c not in claims: errs.append(f"{f}: erratum cites unknown claim {c}")
            elif claims[c]["status"] == "withdrawn": errs.append(f"{f}: erratum points to withdrawn claim {c} as current")
    # stale copies: an export still holding a corrected claim's old text needs an erratum citing that correction
    for f in sorted(os.listdir(ex)):
        if not f.endswith((".md", ".pdf")): continue
        t = _text(os.path.join(ex, f))
        if t is None: continue
        t = norm(t)
        for cid, r in corr.items():
            if r["record_type"] != "claim" or r["change_type"] not in ("corrected", "withdrawn") or not r.get("old_text") or len(r["old_text"]) < 40: continue
            if norm(r["old_text"]) in t or norm(r["old_text"])[:80] in t:
                if cid not in (errata.get(f, {}).get("correction_ids") or []):
                    errs.append(f"{f}: still contains the old text of {r['record_id']} ({cid}) with no erratum")
    if dist and os.path.isdir(dist):
        full = norm(open(os.path.join(dist, "llms-full.txt"), encoding="utf-8").read()) if os.path.exists(os.path.join(dist, "llms-full.txt")) else ""
        for f, e in errata.items():
            enote = e.get("note") or note
            if not os.path.exists(os.path.join(dist, "downloads", f)): errs.append(f"{f}: not published in downloads/"); continue
            pages = [("support/downloads.html", True)] + ([("support/brief.html", True)] if "decision-brief" in f and f.endswith(".pdf") else [])
            for page, _ in pages:
                hp = os.path.join(dist, page)
                h = open(hp, encoding="utf-8").read() if os.path.exists(hp) else ""
                if f"downloads/{f}" not in h: errs.append(f"{page}: no link to {f}"); continue
                m = re.search(rf'href="[^"]*downloads/{re.escape(f)}"[^>]*>.*?</a>(.{{0,1600}})', h, re.S)
                near = m.group(1) if m else ""
                if "Erratum:" not in near: errs.append(f"{page}: link to {f} has no erratum beside it")
                for c in e.get("correction_ids") or []:
                    if f'corrections.html#{c}"' not in near: errs.append(f"{page}: erratum for {f} does not link to {c}")
                    cp = os.path.join(dist, "about", "corrections.html")
                    if os.path.exists(cp) and f'id="{c}"' not in open(cp, encoding="utf-8").read(): errs.append(f"corrections page has no anchor {c}")
                md = hp[:-5] + ".md"
                if os.path.exists(md) and norm(enote) not in norm(open(md, encoding="utf-8").read()): errs.append(f"{page[:-5]}.md: erratum missing from the Markdown mirror")
            if norm(enote) not in full: errs.append("llms-full.txt: erratum missing")
        cat = os.path.join(dist, "downloads", "data", "catalogue.json")
        listed = {x["file"]: x for x in json.load(open(cat, encoding="utf-8")).get("export_errata", [])} if os.path.exists(cat) else {}
        for f, e in errata.items():
            if f not in listed: errs.append(f"catalogue.json: no export_errata entry for {f}")
            elif listed[f]["sha256"] != e["sha256"]: errs.append(f"catalogue.json: hash for {f} differs from errata.yml")
    return errs


def self_test():
    fails = 0
    dist0 = os.path.join(ROOT, "site", "dist")
    def case(label, mutate, want, need_dist=False):
        nonlocal fails
        tmp = tempfile.mkdtemp(prefix="ca-err-")
        res = os.path.join(tmp, "research"); dist = os.path.join(tmp, "dist")
        try:
            os.makedirs(os.path.join(res, "data"))
            for f in ("corrections.csv", "claims.csv"): shutil.copy(os.path.join(ROOT, "research", "data", f), os.path.join(res, "data", f))
            shutil.copytree(os.path.join(ROOT, "research", "exports"), os.path.join(res, "exports"))
            if need_dist:
                os.makedirs(os.path.join(dist, "support")); os.makedirs(os.path.join(dist, "downloads", "data")); os.makedirs(os.path.join(dist, "about"))
                for rel in ("support/downloads.html", "support/downloads.md", "support/brief.html", "support/brief.md", "llms-full.txt",
                            "downloads/data/catalogue.json", "about/corrections.html"):
                    shutil.copy(os.path.join(dist0, rel), os.path.join(dist, rel))
                for f in os.listdir(os.path.join(res, "exports")):
                    if f.endswith((".md", ".pdf")): open(os.path.join(dist, "downloads", f), "w").write("x")
            mutate(res, dist)
            e = check(res, dist if need_dist else None)
            ok = any(want in x for x in e)
            print(("ok   " if ok else "MISS ") + label + ("" if ok else f"  (errors: {e[:3]})")); fails += not ok
        finally:
            shutil.rmtree(tmp)
    def edit_yaml(res, fn):
        p = os.path.join(res, "exports", "errata.yml"); d = yaml.safe_load(open(p, encoding="utf-8")); fn(d)
        yaml.safe_dump(d, open(p, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
    md = "clean-air-research-report_cutoff-2026-11-22.md"
    case("dated export overwritten", lambda r, d: open(os.path.join(r, "exports", md), "a").write("\nedited"), "dated export changed")
    case("stale copy left without an erratum", lambda r, d: edit_yaml(r, lambda x: x.update(errata=[e for e in x["errata"] if e["file"] != md])), "with no erratum")
    case("erratum cites an unknown correction", lambda r, d: edit_yaml(r, lambda x: x["errata"][0].update(correction_ids=["CR999"])), "unknown correction")
    case("erratum calls the archive corrected", lambda r, d: edit_yaml(r, lambda x: x.update(note="This corrected copy replaces the earlier one.")), "says the dated copy was corrected")
    def drop_page(r, d):
        p = os.path.join(d, "support", "downloads.html"); s = open(p, encoding="utf-8").read()
        open(p, "w", encoding="utf-8").write(re.sub(r'<span class="label-note erratum">.*?</span>', "", s, flags=re.S))
    case("erratum missing beside the download link", drop_page, "no erratum beside it", True)
    def drop_cat(r, d):
        p = os.path.join(d, "downloads", "data", "catalogue.json"); j = json.load(open(p, encoding="utf-8")); j["export_errata"] = []
        json.dump(j, open(p, "w", encoding="utf-8"))
    case("erratum missing from the data catalogue", drop_cat, "no export_errata entry", True)
    def drop_full(r, d):
        p = os.path.join(d, "llms-full.txt"); n = yaml.safe_load(open(os.path.join(r, "exports", "errata.yml"), encoding="utf-8"))["note"]
        s = norm(open(p, encoding="utf-8").read()); open(p, "w", encoding="utf-8").write(s.replace(norm(n), ""))
    case("erratum missing from llms-full.txt", drop_full, "llms-full.txt: erratum missing", True)
    print(f"export errata self-test: {7 - fails} of 7 injected faults caught")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv: sys.exit(self_test())
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    res = args[0] if args else os.environ.get("CLEAN_AIR_RESEARCH", os.path.join(ROOT, "research"))
    dist = args[1] if len(args) > 1 else os.environ.get("CLEAN_AIR_DIST", os.path.join(ROOT, "site", "dist"))
    e = check(res, dist)
    for x in e: print("ERROR", x)
    print(f"export errata: {len(e)} errors")
    sys.exit(1 if e else 0)
