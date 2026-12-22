"""Load the term classification (research/taxonomy/taxonomy.yml) over the glossary and the decision vocabulary.

Nothing is copied: plain-language text comes from data/glossary.csv, record-type definitions, aliases and evidence
rules from decisions/vocabulary.yml. This file adds groups, facets, glossary aliases, broader concepts, typed matches,
destinations and the worked comparisons, and resolves inverse links only from validated, published decision uses.

load(res, decisions) -> dict(entries, groups, comparisons, errors, warnings, version)
  entries: public and internal terms, each with ref, anchor, label, lang, plain, aliases, group, facets, broader,
           related, match, matched_by, not_same_as, used_in, visibility
CLI: python3 research/analysis/taxonomy.py   (counts by namespace, facet and group; errors)
     python3 research/analysis/taxonomy.py --hashes   (current match review hashes, for a reviewer)
"""
import csv, os, re, sys, unicodedata
import yaml

MATCH_TYPES = {"exact": "means the same as", "narrower": "is narrower than", "broader": "is broader than",
               "related": "is related to, but not the same as", "unresolved": "is not yet reconciled with"}
ROLE = {"shows_observation": "shown as the observation", "cites_as_context": "cited as context", "cites_evaluation": "cited as an evaluation"}
STAGE = {"observed": "shown in a record", "unknown": "not known from the records", "proposed": "proposed"}


class _UniqueLoader(yaml.SafeLoader):
    """YAML loader that rejects duplicate keys (safe_load would keep the last one silently)."""


def _no_dupes(loader, node, deep=False):
    keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    dup = sorted({k for k in keys if keys.count(k) > 1}, key=str)
    if dup: raise yaml.constructor.ConstructorError(None, None, f"duplicate key(s) {dup}", node.start_mark)
    return loader.construct_mapping(node, deep)


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_dupes)


def _hash(*parts):
    import hashlib, json
    norm = [re.sub(r"\s+", " ", p or "").strip().rstrip(".").lower() for p in parts]
    return hashlib.sha256(json.dumps(norm).encode("utf-8")).hexdigest()[:12]


def match_hash(e, target):
    """What a match review covers: both definitions, both cautions or exclusions, as normalised text."""
    return _hash(e["plain"], "; ".join(e["includes"]), "; ".join(e["excludes"]), target["plain"], target["caution"])


def norm_key(s):
    """Collision key for labels and aliases: Unicode NFKC, case-folded, punctuation and spaces removed."""
    s = unicodedata.normalize("NFKC", s or "").casefold()
    return re.sub(r"[^\w]", "", s.replace("µ", "u").replace("μ", "u"))


def _split(s):
    return [x.strip() for x in re.split(r"[;,]", s or "") if x.strip()]


def load(res, decisions=None):
    errs, warns = [], []
    tpath = os.path.join(res, "taxonomy", "taxonomy.yml")
    try:
        tx = yaml.load(open(tpath, encoding="utf-8"), Loader=_UniqueLoader) or {}
    except yaml.YAMLError as ex:
        return dict(entries=[], by_ref={}, groups=[], comparisons=[], errors=[f"taxonomy.yml: {ex}".splitlines()[0]], warnings=[],
                    version="", match_types=MATCH_TYPES)
    gl = {g["slug"]: g for g in csv.DictReader(open(os.path.join(res, "data", "glossary.csv"), encoding="utf-8"))}
    voc = yaml.safe_load(open(os.path.join(res, "decisions", "vocabulary.yml"), encoding="utf-8")) or {}
    con = {c["id"]: c for c in voc.get("concepts") or []}
    langs = tx.get("languages") or []
    groups = {g["id"]: g for g in tx.get("groups") or []}
    facets = set(tx.get("facets") or [])
    terms = tx.get("terms") or {}

    # coverage: every glossary slug and every vocabulary concept is classified exactly once; nothing else
    want = {f"glossary:{s}" for s in gl} | {f"record:{c}" for c in con}
    for r in sorted(want - set(terms)): errs.append(f"{r}: not classified in taxonomy.yml")
    for r in sorted(set(terms) - want): errs.append(f"{r}: classified but no such glossary term or record type")

    entries = {}
    for ref, t in terms.items():
        if ref not in want: continue
        ns, key = ref.split(":", 1)
        t = t or {}
        if ns == "glossary":
            g = gl[key]
            e = dict(ref=ref, ns=ns, key=key, anchor=key, label=g["term"], plain=g["plain"], analogy=g.get("analogy", ""),
                     caution=g.get("caution", ""), claim_ids=_split(g.get("claim_ids")), aliases=list(t.get("aliases") or []),
                     related_raw=_split(g.get("related")), includes=[], excludes=[], near_miss="")
        else:
            c = con[key]
            if t.get("aliases"): errs.append(f"{ref}: record-type aliases belong in vocabulary.yml, not taxonomy.yml")
            e = dict(ref=ref, ns=ns, key=key, anchor=f"record-{key}", label=c["label"], plain=c.get("definition", ""), analogy="",
                     caution=c.get("caution", ""), claim_ids=[], aliases=list(c.get("aliases") or []), related_raw=[],
                     includes=list(c.get("includes") or []), excludes=list(c.get("excludes") or []), near_miss=c.get("near_miss") or "",
                     status=c.get("status"), glossary_slug=c.get("glossary_slug"))
        e.update(lang=t.get("lang", "en"), group=t.get("group"), facets=list(t.get("facets") or []), broader=list(t.get("broader") or []),
                 match=t.get("match"), visibility=t.get("visibility", "public"), destinations=list(t.get("destinations") or []),
                 matched_by=[], used_in=[], related=[], not_same_as=None, tstatus=t.get("status", "active"),
                 superseded_by=t.get("superseded_by"), since=str(t.get("since", tx.get("version", ""))))
        if e["tstatus"] not in ("active", "draft", "superseded"): errs.append(f"{ref}: unknown status {e['tstatus']!r}")
        if e["tstatus"] != "active": e["visibility"] = "internal"      # drafts and superseded terms never publish
        if e["tstatus"] == "superseded" and not e["superseded_by"]: errs.append(f"{ref}: superseded without superseded_by")
        if e["lang"] not in langs: errs.append(f"{ref}: language {e['lang']!r} is not declared")
        if e["group"] not in groups: errs.append(f"{ref}: unknown group {e['group']!r}")
        if not e["facets"]: errs.append(f"{ref}: no facet")
        for f in e["facets"]:
            if f not in facets: errs.append(f"{ref}: unknown facet {f!r}")
        if e["visibility"] not in ("public", "internal"): errs.append(f"{ref}: unknown visibility {e['visibility']!r}")
        if e["visibility"] == "internal" and not t.get("internal_reason"): errs.append(f"{ref}: internal without a reason")
        if ns == "record" and e.get("status") != "active": errs.append(f"{ref}: record type is {e.get('status')}, not active")
        for dst in e["destinations"]:
            if not re.fullmatch(r"[a-z0-9/_-]+\.html(#[a-z0-9-]+)?", dst.get("path", "")) or not dst.get("label"):
                errs.append(f"{ref}: destination needs a site path and a label")
        entries[ref] = e

    # related (glossary.csv, navigation only) and not-same-as (vocabulary near_miss)
    for e in entries.values():
        for r in e["related_raw"]:
            if f"glossary:{r}" in entries: e["related"].append(f"glossary:{r}")
            else: errs.append(f"{e['ref']}: related term {r!r} does not exist (glossary.csv)")
        if e["near_miss"]:
            if f"record:{e['near_miss']}" in entries:
                if entries[f"record:{e['near_miss']}"]["visibility"] == "public": e["not_same_as"] = f"record:{e['near_miss']}"
            else: errs.append(f"{e['ref']}: near_miss {e['near_miss']!r} is not a record type")

    for e in entries.values():
        if e["visibility"] != "public": continue
        for b in e["broader"] + e["related"]:
            if b in entries and entries[b]["visibility"] != "public": errs.append(f"{e['ref']}: links to non-public term {b}")
        if e.get("match") and e["match"].get("target") in entries and entries[e["match"]["target"]]["visibility"] != "public":
            errs.append(f"{e['ref']}: matched to non-public term {e['match']['target']}")
    # supersession: points to an existing term and never loops
    for e in entries.values():
        seen, cur = {e["ref"]}, e
        while cur.get("superseded_by"):
            nxt = cur["superseded_by"]
            if nxt not in entries: errs.append(f"{cur['ref']}: superseded_by {nxt} does not exist"); break
            if nxt in seen: errs.append(f"{e['ref']}: supersession cycle through {nxt}"); break
            seen.add(nxt); cur = entries[nxt]
    # broader: must exist, same namespace, no cycles
    for e in entries.values():
        for b in e["broader"]:
            if b not in entries: errs.append(f"{e['ref']}: broader concept {b} does not exist")
            elif b == e["ref"]: errs.append(f"{e['ref']}: broader than itself")
    def chain(ref, seen):
        for b in entries.get(ref, {}).get("broader", []):
            if b in seen: return True
            if chain(b, seen | {b}): return True
        return False
    for ref in entries:
        if chain(ref, {ref}): errs.append(f"{ref}: hierarchy cycle through broader")

    # typed matches: record type -> glossary term; every old glossary_slug link must be typed, never assumed equivalent
    for e in entries.values():
        m = e["match"]
        if e["ns"] == "record" and e.get("glossary_slug") and not m:
            errs.append(f"{e['ref']}: vocabulary links glossary term {e['glossary_slug']!r} but no typed match is recorded")
        if not m: continue
        if e["ns"] != "record": errs.append(f"{e['ref']}: matches run from record types to glossary terms"); continue
        tgt, ty = m.get("target"), m.get("type")
        if tgt not in entries or not tgt.startswith("glossary:"): errs.append(f"{e['ref']}: match target {tgt!r} is not a glossary term"); continue
        if ty not in MATCH_TYPES: errs.append(f"{e['ref']}: unknown match type {ty!r}")
        if not (m.get("rationale") or "").strip() or not (m.get("basis") or "").strip(): errs.append(f"{e['ref']}: match needs a basis and a rationale")
        if ty == "exact" and not (m.get("equivalence_review") or "").strip():
            errs.append(f"{e['ref']}: an exact match needs an equivalence_review; a shared word is not equivalence")
        h = match_hash(e, entries[tgt])
        if m.get("reviewed_hash") != h: errs.append(f"{e['ref']}: match to {tgt} not reviewed for the current definitions (reviewed_hash {m.get('reviewed_hash')} != {h})")
        if e.get("glossary_slug") and f"glossary:{e['glossary_slug']}" != tgt:
            errs.append(f"{e['ref']}: vocabulary glossary_slug {e['glossary_slug']!r} and taxonomy match {tgt!r} disagree")
        entries[tgt]["matched_by"].append({"ref": e["ref"], "type": ty})

    # aliases: true synonyms only; no collision with any label or alias after normalisation
    keys = {}
    for e in entries.values():
        if e["visibility"] != "public": continue
        own = set()
        for s in [e["label"], e["label"].split(" (")[0]] + e["aliases"]:
            k = norm_key(s)
            if not k: continue
            if s in e["aliases"] and k in {norm_key(e["label"]), norm_key(e["label"].split(" (")[0])}:
                errs.append(f"{e['ref']}: alias {s!r} repeats its own label")
            if k in own: continue
            own.add(k)
            if k in keys and keys[k] != e["ref"]: errs.append(f"{e['ref']}: {s!r} collides with {keys[k]} after normalisation")
            keys.setdefault(k, e["ref"])

    # inverse links from validated, published decision uses only (never word overlap)
    pub = [d for d in (decisions or []) if d.get("_published")]
    for d in pub:
        url = f"what-works/{d['intervention_id']}.html#{d['anchor']}"
        for x in d["_bindings"]:
            ref = f"record:{x['concept']['id']}"
            if ref in entries:
                entries[ref]["used_in"].append({"decision_id": d["decision_id"], "url": url, "question": d.get("question", ""),
                                                "claim_id": x["claim_id"], "role": ROLE.get(x["relation"], x["relation"])})
        for s in d["_stages"]:
            ref = f"record:{s['endpoint']}"
            if ref in entries and not s["claim_ids"]:
                entries[ref]["used_in"].append({"decision_id": d["decision_id"], "url": url, "question": d.get("question", ""),
                                                "claim_id": "", "role": STAGE.get(s["state"], s["state"])})

    # worked comparisons: shown only while their decision is published; rows resolve from its validated bindings
    comps = []
    dmap = {d["decision_id"]: d for d in decisions or []}
    for c in tx.get("comparisons") or []:
        cid = c.get("id", "?")
        if not re.fullmatch(r"compare-[a-z0-9-]+", cid): errs.append(f"{cid}: comparison id must be compare-<slug>")
        d = dmap.get(c.get("decision"))
        if not d: errs.append(f"{cid}: unknown decision {c.get('decision')}"); continue
        text = " ".join([c.get("question", ""), c.get("intro", ""), c.get("takeaway", "")])
        if re.search(r"\d", text): errs.append(f"{cid}: authored text contains a figure; figures come only from claims")
        for ph in c.get("forbid") or []:
            if ph.lower() in text.lower(): errs.append(f"{cid}: authored text says {ph!r}")
        dplaces = {d.get("target_place")} | {x["place"].get("id") for x in d.get("_bindings", [])}
        for pl in voc.get("places") or []:
            if pl["id"] in dplaces: continue
            for lab in {pl.get("label", "")} | set(pl.get("geography_values") or []):
                if lab and re.search(rf"(?<![\w-]){re.escape(lab)}(?![\w-])", text):
                    errs.append(f"{cid}: names {lab!r}, a place outside decision {d['decision_id']}'s records")
        for g in c.get("gap_ids") or []:
            if g not in (d.get("gap_ids") or []): errs.append(f"{cid}: gap {g} is not linked to {d['decision_id']}")
        rows = []
        for r in c.get("rows") or []:
            e = entries.get(r)
            if not e or e["visibility"] != "public": errs.append(f"{cid}: row {r} is not a public term"); continue
            bs = [x for x in d.get("_bindings", []) if r == f"record:{x['concept']['id']}"]
            st = next((s for s in d.get("_stages", []) if r == f"record:{s['endpoint']}"), None)
            rows.append({"ref": r, "entry": e, "bindings": bs, "stage": st})
        if not d.get("_published"): continue          # held decision: no comparison, no derived links
        comps.append(dict(c, _decision=d, _rows=rows, _url=f"what-works/{d['intervention_id']}.html#{d['anchor']}"))

    ordered = sorted(entries.values(), key=lambda e: (e["label"].lower(), e["ref"]))
    return dict(entries=ordered, by_ref=entries, groups=list(groups.values()), comparisons=comps, errors=errs, warnings=warns,
                version=str(tx.get("version", "")), match_types=MATCH_TYPES)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__)); res = os.path.dirname(here)
    sys.path.insert(0, here)
    import decisions as D
    ds, _ = D.load(res)
    if "--hashes" in sys.argv:
        T = load(res, ds)
        for e in T["entries"]:
            if e.get("match"):
                h = match_hash(e, T["by_ref"][e["match"]["target"]])
                print(e["ref"], "->", e["match"]["target"], h, "(recorded)" if h == e["match"].get("reviewed_hash") else f"(recorded {e['match'].get('reviewed_hash')})")
        sys.exit(0)
    T = load(res, ds)
    from collections import Counter
    pub = [e for e in T["entries"] if e["visibility"] == "public"]
    print("terms:", len(T["entries"]), "public:", len(pub), Counter(e["ns"] for e in T["entries"]))
    print("groups:", Counter(e["group"] for e in pub))
    print("facets:", Counter(f for e in T["entries"] for f in e["facets"]))
    print("matches:", Counter(e["match"]["type"] for e in T["entries"] if e.get("match")))
    print("comparisons:", [c["id"] for c in T["comparisons"]])
    for e in T["errors"]: print("ERROR", e)
