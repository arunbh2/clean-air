"""Editorial voice check for Clean Air: every published surface, one rule configuration.

Run:  python3 tools/check_voice.py [dist_dir]          gate: exit 1 on any hold, undisposed review, stale entry or missing output
      python3 tools/check_voice.py --audit [dist_dir]  same scan, never fails; prints counts by rule, layer and surface
      python3 tools/check_voice.py --json PATH         also write every finding (with its traced source) as JSON to PATH
                                                       (keep detailed reports private: PATH may not be inside site/dist)
      python3 tools/check_voice.py --self-test         every rule and output adapter against fixtures; must pass

Rules live in tools/voice-rules.json (stable ids, layers A-D, severity, rationale, examples). docs/editorial-voice.md
is the handbook. Severity: hold = reword or record a narrow exception (tools/voice-exceptions.csv); review = an editor
records a disposition for that exact occurrence (tools/voice-dispositions.csv); cue = listed for the periodic review.

What is read (the built site, so every generated occurrence is seen where readers and agents see it):
  HTML      all visible text in <head> and <body> (header, navigation, footer, main, noscript, SVG title/desc/text),
            <title>, meta description, Open Graph and Twitter text, JSON-LD text, and the attributes read aloud or shown
            (title, aria-label, alt, placeholder, aria-description, button values)
  Markdown  every mirror; llms.txt, llms-full.txt, for-ai.txt
  JSON      every public JSON file (own-voice string fields; titles, headlines, excerpts and earlier wording skipped)
  CSV       public data downloads (own-voice text columns)
  XML       site feed and signal feeds (entry titles of signal feeds are third-party headlines and are skipped)
  JS        reader-facing string literals in the client scripts
Not read, by design (recorded in the report): dated cutoff downloads (immutable snapshots), PDFs (dated exports
checked by tools/check_export_errata.py), YAML registries, sitemaps, robots.txt, images.
Other people's words are skipped wherever they are marked: <cite>, <q>, <blockquote>, <code>, <pre>,
[data-voice="verbatim"], text in curly quotation marks, and elements whose lang is not English (those are reported
under D-UNREVIEWED-LANGUAGE for a disposition). Only the marked fragment is skipped; the rest of the sentence is read.
"""
import csv, fnmatch, glob, hashlib, io, json, os, re, sys, unicodedata
import warnings
from bs4 import BeautifulSoup, Comment, NavigableString, XMLParsedAsHTMLWarning
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RULES_FILE = os.path.join(HERE, "voice-rules.json")
EXC_FILE = os.path.join(HERE, "voice-exceptions.csv")
DISP_FILE = os.path.join(HERE, "voice-dispositions.csv")
FIX = os.path.join(HERE, "fixtures", "voice")

LEGACY = {"em-dash": "A-EMDASH", "prescriptive": "A-DIRECTIVE", "blame": "A-ACCUSE", "hype": "A-PROMO", "ranking": "A-RANKING"}
SKIP_TAGS = ["script", "style", "code", "pre", "cite", "blockquote", "q", "template"]
BLOCKS = {"p", "li", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "dd", "dt", "caption", "summary", "figcaption", "label",
          "button", "option", "legend", "div", "section", "article", "aside", "header", "footer", "nav", "main", "form",
          "fieldset", "details", "figure", "body", "title", "desc", "text", "noscript", "table", "tr", "ul", "ol", "dl", "span"}
INLINE_BLOCKISH = {"span"}  # a span is its own block only when it sits outside any other block
ATTRS = ["title", "aria-label", "alt", "placeholder", "aria-description"]
META_NAMES = {"description", "og:title", "og:description", "twitter:title", "twitter:description", "og:site_name", "og:image:alt"}
JSONLD_KEYS = {"name", "headline", "description", "text", "abstract", "alternativeHeadline", "disambiguatingDescription"}
JSON_SKIP = re.compile(r"^(.*excerpt|url|urls|source_url|canonical_url|previous_urls|href|link|links|doi|id|ids|.*_id|.*_ids|title|titles|title_original|"
                       r"source_title|headline|headlines|excerpt|excerpts|supporting_excerpt|passage|passages|quote|quotes|old_text|"
                       r"earlier_wording|locator|publisher|author|authors|name|names|name_local|original|as_published|verbatim|"
                       r"markdown|html|svg|path|file|filename|sha|sha256|hash|fingerprint|date|.*_at|.*_on|published|updated|"
                       r"inclusion_reason|country_basis|feed_run_id|journal|source|term|terms|slug|email|image|icon|label_original)$", re.I)
EV_CLASSES = {"strong", "moderate", "limited", "none", "negative"}
ABBR = {"PM2.5": "fine particles", "PM10": "particles", "AQI": "air quality index", "NCAP": "National Clean Air Programme",
        "CPCB": "Central Pollution Control Board", "CSR": "corporate social responsibility"}


# ---------------------------------------------------------------- configuration

# Documented human and independent reviews (research/data/documented-reviews.csv). A sentence that claims such a review
# passes rule A-REVIEW-CLAIM only if it cites a registered review_id of an allowed kind. Empty by default.
DOCUMENTED = {}


def load_documented(research_dir):
    """Return {review_id: kind} from research_dir/data/documented-reviews.csv (empty if the file is absent)."""
    path = os.path.join(research_dir, "data", "documented-reviews.csv")
    if not os.path.exists(path): return {}
    return {r["review_id"].strip(): r["kind"].strip() for r in csv.DictReader(open(path, encoding="utf-8")) if r.get("review_id")}


def load_rules(path=RULES_FILE):
    cfg = json.load(open(path, encoding="utf-8"))
    rules = []
    for r in cfg["rules"]:
        flags = 0 if r.get("case_sensitive") else re.I
        if "pairs" in r:
            words = sorted(r["pairs"], key=len, reverse=True)
            rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in words) + r")(?![\w-])", re.I)
        elif "terms" in r:
            rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in r["terms"]) + r")(?![\w-])", flags)
        else:
            rx = re.compile(r["pattern"], flags)
        rules.append(dict(r, rx=rx,
                          unless=[re.compile(u, re.I) for u in r.get("unless", [])],
                          unless_clause=[(re.compile(u["hit"], re.I), re.compile(u["clause"], re.I)) for u in r.get("unless_clause", [])],
                          doc_rx=re.compile(r["unless_documented"]["id"]) if r.get("unless_documented") else None,
                          doc_kinds=set(r["unless_documented"]["kinds"]) if r.get("unless_documented") else set(),
                          doc_independent_kinds=set(r["unless_documented"].get("independent_kinds", [])) if r.get("unless_documented") else set(),
                          near=re.compile(r["near"], re.I) if r.get("near") else None,
                          attribution=re.compile(r["attribution"]) if r.get("attribution") else None,
                          negation=re.compile(r["negation"], re.I) if r.get("negation") else None,
                          protected=[re.compile(re.escape(p), re.I) for p in r.get("protected_names", [])]))
    return cfg, rules


def load_exceptions(path=EXC_FILE, rule_ids=()):
    """Exceptions must name an exact scope, rule, matched wording, a context phrase and a reason. No blanket bypass."""
    problems = []
    if not os.path.exists(path): return [], problems
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for i, r in enumerate(rows, 2):
        r["_used"] = 0
        r["rule"] = LEGACY.get(r.get("rule", ""), r.get("rule", ""))
        page, match, phrase, reason = (r.get(k, "") or "" for k in ("page", "match", "phrase", "reason"))
        if rule_ids and r["rule"] not in rule_ids: problems.append(f"line {i}: unknown rule '{r['rule']}'")
        for g in page.split(";"):
            g = g.strip()
            if g in ("", "*", "**", "**/*", "*.*", "*.html", "*.md", "*.json", "*.csv") or g.startswith("*") or g.endswith("/**"):
                problems.append(f"line {i}: page scope '{g}' is too broad (name the page, pages or one folder pattern)")
        if not match.strip(): problems.append(f"line {i}: no exact matched wording")
        if len(phrase.strip()) < 6: problems.append(f"line {i}: context phrase too short to be a narrow exception")
        if len(reason.strip()) < 20: problems.append(f"line {i}: reason missing or too short")
    return rows, problems


def load_dispositions(path=DISP_FILE):
    problems = []
    if not os.path.exists(path): return [], problems
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for i, r in enumerate(rows, 2):
        r["_used"] = 0
        for k in ("rule", "page", "match", "sentence_sha", "disposition", "reason", "prepared_by", "recorded_on"):
            if not (r.get(k) or "").strip(): problems.append(f"line {i}: '{k}' is empty")
        if (r.get("disposition") or "") not in ("keep", "keep-protected", "reword-pending", "not-applicable"):
            problems.append(f"line {i}: disposition must be keep, keep-protected, reword-pending or not-applicable")
    return rows, problems


# ---------------------------------------------------------------- text normalisation

def norm(s):
    """Unicode-normalise: NFKC, straight apostrophes, one hyphen, no soft hyphens or zero-width characters, one space."""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u02bc", "'")
    s = re.sub("[\u2010\u2011\u2012\u2212]", "-", s)
    s = re.sub("[\u00ad\u200b\u200c\u200d\u2060\ufeff]", "", s)
    s = re.sub(r"[\s\u00a0\u2009\u202f]+", " ", s)
    return s.strip()


def strip_quotes(s):
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\u201c[^\u201d]{0,600}\u201d", " \u2033 ", s)   # quoted words are other people's; the rest is read
    return s


def sentences_of(text):
    text = strip_quotes(norm(text))
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\s\|\s|\n+", text) if len(s.strip()) > 1]


def sha(s):
    """Sentence fingerprint for dispositions: letters and digits only, record IDs and link markup removed,
    so the same sentence gets one fingerprint in HTML, Markdown, JSON and plain text."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", norm(s))
    s = re.sub(r"\b[CSGEDXL]\d{2,3}\b", "", s)
    s = re.sub(r"[^a-z0-9]+", "", s.lower())
    return hashlib.sha256(s.encode()).hexdigest()[:12]


# ---------------------------------------------------------------- adapters: each yields (surface, locator, text, raw)

def _block_of(node):
    for p in node.parents:
        if p.name in BLOCKS and not (p.name in INLINE_BLOCKISH and p.find_parent([b for b in BLOCKS if b not in INLINE_BLOCKISH])):
            return p
    return None


def html_units(markup, rel, findings_extra):
    soup = BeautifulSoup(markup, "html.parser")
    units = []
    # head metadata (hidden surfaces)
    if soup.title and soup.title.string: units.append(("html:title", "title", soup.title.get_text("")))
    for m in soup.find_all("meta"):
        key = m.get("name") or m.get("property")
        if key in META_NAMES and m.get("content"): units.append(("html:meta", key, m["content"]))
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            for k, v in walk_json(json.loads(s.string or "{}")):
                if k in JSONLD_KEYS: units.append(("html:jsonld", k, v))
        except ValueError:
            findings_extra.append(("hold", "X-OUTPUT", rel, "json-ld", "unparseable JSON-LD", "JSON-LD block does not parse"))
    body = soup.body or soup
    for c in body.find_all(string=lambda t: isinstance(t, Comment)): c.extract()
    for t in body.find_all(SKIP_TAGS): t.decompose()
    for t in body.select('[data-voice="verbatim"]'): t.decompose()
    for t in body.find_all(attrs={"lang": True}):
        if not t["lang"].lower().startswith("en") and t.name != "html":
            txt = t.get_text(" ", strip=True)
            findings_extra.append(("review", "D-UNREVIEWED-LANGUAGE", rel, f"lang={t['lang']}", txt[:40], norm(txt)[:200]))
            t.decompose()
    for br in body.find_all("br"): br.replace_with(" ")
    # attributes read aloud or shown
    for el in body.find_all(True):
        for a in ATTRS:
            v = el.get(a)
            if not v: continue
            if a == "aria-label" and el.name == "a" and "brand" in (el.get("class") or []) and v == "Clean Air \u2014 home":
                continue  # fixed accessible name (CLAUDE.md rule 5), scoped to the header home link only
            units.append((f"html:@{a}", el.name, v))
        if el.name == "input" and el.get("type") in ("button", "submit", "reset") and el.get("value"):
            units.append(("html:@value", "input", el["value"]))
    # visible text grouped by its nearest block (inline markup joined without a space, so split words are caught)
    buf, order = {}, []
    for node in body.find_all(string=True):
        if not isinstance(node, NavigableString) or isinstance(node, Comment): continue
        b = _block_of(node) or body
        if id(b) not in buf: buf[id(b)] = [b, []]; order.append(id(b))
        buf[id(b)][1].append(str(node))
    for k in order:
        b, parts = buf[k]
        txt = "".join(parts)
        if txt.strip(): units.append((f"html:{'svg' if b.name in ('title', 'desc', 'text') else 'text'}", b.name, txt))
    return soup, body, units


def walk_json(o, k=""):
    if isinstance(o, dict):
        for kk, v in o.items(): yield from walk_json(v, kk)
    elif isinstance(o, list):
        for v in o: yield from walk_json(v, k)
    elif isinstance(o, str):
        yield k, o


def json_units(obj):
    out = []
    def rec(o, k):
        if isinstance(o, dict):
            for kk, v in o.items():
                if not JSON_SKIP.match(str(kk)): rec(v, kk)
        elif isinstance(o, list):
            for v in o: rec(v, k)
        elif isinstance(o, str) and re.search(r"[A-Za-z]{2,}[ ,][A-Za-z]{2,}", o) and not re.match(r"^(https?:|/|\.\./)", o):
            if re.search(r"<[a-z][^>]*>", o):
                o = BeautifulSoup(o, "html.parser")
                for t in o.find_all(SKIP_TAGS): t.decompose()
                o = o.get_text("")
            out.append(("json", k, o))
    rec(obj, "")
    return out


def md_units(text):
    out, in_code = [], False
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"): in_code = not in_code; continue
        if in_code or line.startswith(">") or line.startswith("<!--"): continue
        if i < 40 and re.match(r"^(---|\w[\w_-]*: )", line) and not line.startswith(("description:", "summary:", "title:")): continue
        line = re.sub(r"`[^`]*`", " ", line)
        line = re.sub(r"(?<![\\\w])_[^_]+_(?!\w)", " ", line)    # _Source title_ = <cite> in mirrors
        line = re.sub(r"<cite>.*?</cite>|<q>.*?</q>", " ", line)
        line = re.sub(r"\]\([^)]*\)", "]", line)
        out.append(("md", f"line {i}", line))
    return out


def csv_units(text):
    out = []
    rd = csv.DictReader(io.StringIO(text))
    for i, row in enumerate(rd, 2):
        for k, v in row.items():
            if k and v and not JSON_SKIP.match(k) and re.search(r"[A-Za-z]{2,} [A-Za-z]{2,} [A-Za-z]{2,}", v):
                out.append(("csv", f"row {i} {k}", v))
    return out


def xml_units(text, rel):
    soup = BeautifulSoup(text, "html.parser")
    out = []
    third_party_titles = rel.startswith("signals/")
    for el in soup.find_all(["title", "subtitle", "summary", "content", "description", "rights"]):
        if el.name == "title" and (third_party_titles and el.find_parent("entry") or el.find_parent("source")): continue
        txt = el.get_text("")
        if "<" in txt: txt = BeautifulSoup(txt, "html.parser").get_text("")
        out.append(("xml", el.name, txt))
    return out


def js_units(text):
    out = []
    for m in re.finditer(r"(?<![\w$])(['\"`])((?:\\.|(?!\1).){8,400}?)\1", text):
        s = m.group(2)
        if re.search(r"[A-Za-z]{2,} [A-Za-z]{2,} ", s) and not re.search(r"[{};=]|\$\{|querySelector|https?:", s):
            out.append(("js", f"offset {m.start()}", re.sub(r"<[^>]+>", "", s)))
    return out


# ---------------------------------------------------------------- matching

def exception_for(exc, rel, rid, family, hit, sentence):
    for e in exc:
        if e["rule"] in (rid, family) and any(fnmatch.fnmatch(rel, g.strip()) for g in e["page"].split(";")) and norm(e.get("match") or "").lower() == norm(hit).lower() \
                and norm(e.get("phrase") or "\x00") in norm(sentence):
            e["_used"] += 1; return e
    return None


def disposition_for(disp, rel, rid, hit, sentence):
    h = sha(sentence)
    for d in disp:
        if d["rule"] == rid and any(fnmatch.fnmatch(rel, g.strip()) for g in d["page"].split(";")) and norm(d["match"]).lower() == norm(hit).lower() and h in [x.strip() for x in d["sentence_sha"].split(";")]:
            d["_used"] += 1; return d
    return None


def match_rules(rules, sentence, raw_sentence=None):
    """Yield (rule, matched text) for every rule that fires on one normalised sentence."""
    for r in rules:
        text = sentence
        if r.get("protected"):
            for p in r["protected"]: text = p.sub(" \u2042 ", text)
        src = raw_sentence if (r.get("raw") and raw_sentence is not None) else text
        for m in r["rx"].finditer(src):
            hit = m.group(0)
            ctx = src[max(0, m.start() - 40): m.end() + 40]
            if any(u.search(ctx) for u in r["unless"]): continue
            if any(h.fullmatch(hit) and c.search(src) for h, c in r["unless_clause"]): continue
            if r.get("doc_rx") is not None:
                kinds = r["doc_independent_kinds"] if re.search(r"independen", hit, re.I) else r["doc_kinds"]
                if any(DOCUMENTED.get(d) in kinds for d in r["doc_rx"].findall(raw_sentence or src)): continue
            if r["near"] is not None and not r["near"].search(text): continue
            if r["attribution"] is not None and (r["attribution"].search(text) or r["negation"].search(text)): continue
            yield r, hit
            break


def scan_units(rel, surface_units, rules, ctx):
    for surface, loc, txt in surface_units:
        for s in sentences_of(txt):
            for r, hit in match_rules(rules, s, raw_sentence=None):
                ctx["record"](r, rel, surface, loc, hit, s)


def check_badges(rel, root, ctx):
    for b in root.select(".badge"):
        cls = set(b.get("class", [])) & EV_CLASSES
        if cls and not b.get_text(strip=True):
            ctx["extra"].append(("hold", "A-LABEL", rel, "html:badge", ",".join(cls), "evidence badge without a text label"))


def check_abbr(rel, root, ctx):
    text = root.get_text(" ", strip=True)
    for ab, expansion in ABBR.items():
        i = text.find(ab)
        if i < 0: continue
        window = text[max(0, i - 120): i + 160].lower()
        linked = any(a.get_text(strip=True).startswith(ab) for a in root.select("a.term, abbr"))
        if not linked and expansion.lower() not in window:
            ctx["warnings"].append((rel, ab))


def check_records(research_dir, rules, ctx):
    """Layer C on canonical records: a record whose text forecasts or models cannot carry an observed evidence type."""
    path = os.path.join(research_dir, "data", "claims.csv")
    if not os.path.exists(path): return
    observed = {"journalism", "official-document", "official-dataset", "evaluation", "programme-description", "community-research", "testimony"}
    fx = re.compile(r"\b(projected|projection|forecasts?|by 20[3-9]\d|will (?:avoid|prevent|save|reduce|cut)|would (?:avoid|prevent|save)|scenarios?|modell?ed|simulat\w+|avoided deaths)\b", re.I)
    pr = {"id": "C-PROJECTION", "family": "projection-status", "layer": "C", "severity": "review"}
    for row in csv.DictReader(open(path, encoding="utf-8")):
        if row.get("status") == "withdrawn": continue
        m = fx.search(row.get("claim", ""))
        if m and row.get("evidence_type") in observed:
            ctx["record"](pr, f"research/data/claims.csv#{row['claim_id']}", "record", row["evidence_type"], m.group(0), norm(row["claim"])[:300])


# ---------------------------------------------------------------- provenance: whose words are these?

class Provenance:
    """Field semantics, not quotation marks: source titles, located passages, earlier wording kept in the corrections
    register and original-language names are other people's (or historical) words. Claim text is Clean Air's own
    paraphrase, so a fragment found in a claim is always read, even if a source passage uses the same words."""
    PROTECTED = [("data/sources.csv", ["title"]), ("data/claim-passages.csv", ["locator_excerpt"]),
                 ("data/passage-reviews.csv", ["passage_pointer"]), ("data/corrections.csv", ["old_text"]),
                 ("data/review-events.csv", ["locator", "rationale"]), ("systems-map/edge-evidence.csv", ["locator"])]

    def __init__(self, research_dir):
        self.protected, self.claims, self.sourced = [], [], []
        if not research_dir or not os.path.isdir(research_dir): return
        for rel, cols in self.PROTECTED:
            p = os.path.join(research_dir, rel)
            if not os.path.exists(p): continue
            for row in csv.DictReader(open(p, encoding="utf-8")):
                for c in cols:
                    if row.get(c): self.protected.append(self.n(row[c]))
        p = os.path.join(research_dir, "data", "claims.csv")
        if os.path.exists(p):
            for row in csv.DictReader(open(p, encoding="utf-8")):
                txt = self.n(row.get("claim", ""))
                self.claims.append(txt)
                if row.get("source_ids", "").strip(): self.sourced.append(txt)
        self.reasons = []
        p = os.path.join(research_dir, "data", "corrections.csv")
        if os.path.exists(p):
            self.reasons = [self.n(r.get("reason", "")) for r in csv.DictReader(open(p, encoding="utf-8"))]
        self.reasons_blob = "\x00".join(self.reasons)
        self.protected_blob = "\x00".join(self.protected)
        self.claims_blob = "\x00".join(self.claims)
        self.sourced_blob = "\x00".join(self.sourced)

    @staticmethod
    def n(s):
        s = re.sub(r"\[[CS]\d{3}\]|\b[CS]\d{3}\b", " ", s)
        return re.sub(r"[^a-z0-9]+", " ", norm(s).lower()).strip()

    def window(self, sentence, hit, w=16):
        n, h = self.n(sentence), self.n(hit)
        i = n.find(h) if h else -1
        if i < 0: return n[:2 * w] if len(n) >= 20 else ""
        return n[max(0, i - w): i + len(h) + w].strip()

    def classify(self, f):
        """Return a status override for a finding, or None to keep it open."""
        if not self.claims: return None
        win = self.window(f["sentence"], f["match"])
        if len(win) < 18: return None
        # trim to word boundaries so a partial word at either edge does not defeat the match
        parts = win.split(" ")
        win2 = " ".join(parts[1:-1]) if len(parts) > 3 else win
        if win2 in self.claims_blob:
            if f["rule"] == "B-CERTAINTY" and win2 in self.sourced_blob: return "attributed:claim-record"
            return None
        if win2 in self.protected_blob: return "protected:source-or-historical-words"
        # one-sided windows, for a hit at the edge of a protected passage (still at least three whole words)
        n, h = self.n(f["sentence"]), self.n(f["match"])
        i = n.find(h) if h else -1
        if i >= 0:
            for side in (n[i: i + len(h) + 24], n[max(0, i - 24): i + len(h)]):
                ws = side.split(" ")
                ws = ws[:-1] if side.startswith(h) and len(ws) > 3 else ws[1:] if len(ws) > 3 else ws
                s1 = " ".join(ws)
                if len(ws) >= 3 and len(s1) >= 18 and s1 not in self.claims_blob and s1 in self.protected_blob:
                    return "protected:source-or-historical-words"
        # a word quoted in a correction's reason is mentioned, not used ('must' replaced by 'the rule requires')
        s = norm(f["sentence"]).replace("\u2018", "'").replace("\u2019", "'")
        quoted = any(f["match"].lower() in q.lower() for q in re.findall(r"(?<![\w])'([^']{1,90})'(?![\w])", s))
        if quoted and win2 in self.reasons_blob: return "protected:word-mentioned-in-correction"
        return None


# ---------------------------------------------------------------- tracing to the authoring source

class Tracer:
    def __init__(self, roots):
        self.files = {}
        for root in roots:
            for p in glob.glob(os.path.join(root, "**", "*"), recursive=True):
                if os.path.isfile(p) and p.endswith((".csv", ".md", ".yml", ".yaml", ".json", ".html", ".py", ".js", ".txt")) \
                        and "/dist/" not in p and "/fixtures/" not in p and "/node_modules/" not in p and "/qa/report" not in p:
                    try: self.files[os.path.relpath(p, ROOT)] = self._n(open(p, encoding="utf-8").read())
                    except (UnicodeDecodeError, OSError): pass
        rank = lambda p: (3 if "/exports/" in p else 2 if p.startswith("site/") else 1 if "/analysis/" in p else 0, p)
        self.files = dict(sorted(self.files.items(), key=lambda kv: rank(kv[0])))
        self.cache = {}

    @staticmethod
    def _n(s):
        s = re.sub(r"<[^>]+>|\{\{.*?\}\}|\{%.*?%\}", " ", s)
        return re.sub(r"[^a-z0-9]+", " ", norm(s).lower())

    def trace(self, sentence, hit):
        n = self._n(sentence); h = self._n(hit).strip()
        i = n.find(h) if h else -1
        for width in (60, 36, 22):
            if i < 0: snip = n[:width]
            else: snip = n[max(0, i - width // 2): i + len(h) + width // 2]
            snip = snip.strip()
            if len(snip) < 12: continue
            if snip in self.cache: return self.cache[snip]
            for p, t in self.files.items():
                if snip in t:
                    self.cache[snip] = p; return p
        return "untraced (composed in a template or builder)"


# ---------------------------------------------------------------- the scan

SURFACE_EXCLUDED = []


def scan_dist(dist, rules, cfg, exc=(), disp=(), research_dir=None, check_outputs=True):
    global DOCUMENTED
    if research_dir: DOCUMENTED = load_documented(research_dir)
    findings, extra, warnings = [], [], []
    def record(r, rel, surface, loc, hit, sentence):
        findings.append({"rule": r["id"], "family": r.get("family", ""), "layer": r.get("layer", ""), "severity": r["severity"],
                         "page": rel, "surface": surface, "locator": loc, "match": hit, "sentence": sentence[:300]})
    ctx = {"record": record, "extra": extra, "warnings": warnings}
    excluded, scanned = [], {"html": 0, "md": 0, "txt": 0, "json": 0, "csv": 0, "xml": 0, "js": 0}
    if check_outputs:
        if not os.path.isdir(dist):
            extra.append(("hold", "X-OUTPUT", dist, "build", "missing", "build output directory is missing: zero findings would be meaningless"))
        for req in cfg.get("required_outputs", []):
            if not os.path.exists(os.path.join(dist, req)):
                extra.append(("hold", "X-OUTPUT", req, "build", "missing", f"required output {req} is missing"))
    for path in sorted(glob.glob(os.path.join(dist, "**", "*"), recursive=True)):
        if not os.path.isfile(path): continue
        rel = os.path.relpath(path, dist).replace(os.sep, "/")
        ext = rel.rsplit(".", 1)[-1].lower() if "." in rel else ""
        if "_cutoff-" in rel:
            excluded.append((rel, "dated cutoff export: immutable historical snapshot (errata checked by check_export_errata.py)")); continue
        try:
            if ext == "html":
                soup, body, units = html_units(open(path, encoding="utf-8").read(), rel, extra)
                scan_units(rel, units, rules, ctx); check_badges(rel, body, ctx); check_abbr(rel, body, ctx); scanned["html"] += 1
            elif ext == "md" or rel in ("llms.txt", "llms-full.txt", "for-ai.txt"):
                scan_units(rel, md_units(open(path, encoding="utf-8").read()), rules, ctx); scanned["md" if ext == "md" else "txt"] += 1
            elif ext == "json":
                scan_units(rel, json_units(json.load(open(path, encoding="utf-8"))), rules, ctx); scanned["json"] += 1
            elif ext == "csv":
                scan_units(rel, csv_units(open(path, encoding="utf-8").read()), rules, ctx); scanned["csv"] += 1
            elif ext == "xml" and not rel.startswith("sitemap"):
                scan_units(rel, xml_units(open(path, encoding="utf-8").read(), rel), rules, ctx); scanned["xml"] += 1
            elif ext == "js":
                scan_units(rel, js_units(open(path, encoding="utf-8").read()), rules, ctx); scanned["js"] += 1
            elif ext == "svg":
                scan_units(rel, xml_units(open(path, encoding="utf-8").read(), rel) + [("svg", t.name, t.get_text("")) for t in BeautifulSoup(open(path, encoding="utf-8").read(), "html.parser").find_all(["title", "desc", "text"])], rules, ctx)
            else:
                excluded.append((rel, f"format .{ext or '(none)'} not parsed: {'registry/data file' if ext in ('yml', 'yaml') else 'not reader prose' if ext in ('txt', 'xml', 'css', 'png', 'ico', 'webmanifest') else 'checked elsewhere or binary'}"))
        except (ValueError, UnicodeDecodeError) as e:
            extra.append(("hold", "X-OUTPUT", rel, "parse", "unparseable", f"could not parse: {e}"))
    if check_outputs and scanned["html"] < cfg.get("min_html_pages", 1):
        extra.append(("hold", "X-OUTPUT", dist, "build", f"{scanned['html']} pages", f"only {scanned['html']} HTML pages scanned; expected at least {cfg.get('min_html_pages')}"))
    if research_dir: check_records(research_dir, rules, ctx)
    for sev, rid, rel, surface, hit, sentence in extra:
        findings.append({"rule": rid, "family": "", "layer": rid[0], "severity": sev, "page": rel, "surface": surface, "locator": "", "match": hit, "sentence": sentence})
    # resolve provenance, exceptions and dispositions
    fam = {r["id"]: r.get("family", "") for r in rules}
    prov = Provenance(research_dir)
    for f in findings:
        f["status"] = "open"
        if f["rule"] not in ("X-OUTPUT", "C-PROJECTION", "A-LABEL"):
            ov = prov.classify(f)
            if ov: f["status"] = ov; continue
        if f["severity"] == "hold" and f["rule"] != "X-OUTPUT":
            e = exception_for(exc, f["page"], f["rule"], fam.get(f["rule"], ""), f["match"], f["sentence"])
            if e: f["status"] = "excepted"; f["reason"] = e["reason"]
        elif f["severity"] == "review":
            d = disposition_for(disp, f["page"], f["rule"], f["match"], f["sentence"])
            if d: f["status"] = "disposed:" + d["disposition"]; f["reason"] = d["reason"]
    return {"findings": findings, "warnings": warnings, "excluded": excluded, "scanned": scanned}


def blocking(result, exc, disp):
    b = [f for f in result["findings"] if f["status"] == "open" and f["severity"] in ("hold", "review")]
    stale = [e for e in exc if e["_used"] == 0] + [d for d in disp if d["_used"] == 0]
    return b, stale


def summarise(result):
    from collections import Counter
    f = result["findings"]
    by_rule = Counter((x["rule"], x["severity"], x["status"].split(":")[0]) for x in f)
    by_surface = Counter(x["surface"].split(":")[0] for x in f if x["status"] == "open")
    by_section = Counter(x["page"].split("/")[0] for x in f if x["status"] == "open")
    return by_rule, by_surface, by_section


def _legacy_rules():
    """Backward-compatible view for older tools (tools/test_formats.py): (legacy name, compiled pattern, 'error')."""
    _cfg, rules = load_rules()
    by_id = {r["id"]: r for r in rules}
    return [(old, by_id[new]["rx"], "error") for old, new in LEGACY.items() if new in by_id]


RULES = _legacy_rules()


def main(argv):
    audit = "--audit" in argv
    jpath = argv[argv.index("--json") + 1] if "--json" in argv else None
    pos = [a for i, a in enumerate(argv) if not a.startswith("-") and (i == 0 or argv[i - 1] != "--json")]
    dist = pos[0] if pos else os.path.join(ROOT, "site", "dist")
    cfg, rules = load_rules()
    ids = {r["id"] for r in rules} | {"A-LABEL", "C-PROJECTION"}
    exc, exc_problems = load_exceptions(rule_ids=ids)
    disp, disp_problems = load_dispositions()
    res = scan_dist(dist, rules, cfg, exc, disp, research_dir=os.path.join(ROOT, "research"))
    block, stale = blocking(res, exc, disp)
    tracer = Tracer([os.path.join(ROOT, "research"), os.path.join(ROOT, "site")]) if (jpath or audit or block) else None
    if tracer:
        for f in res["findings"]:
            if f["status"] == "open" or jpath: f["source"] = f["page"] if f["page"].startswith("research/") else tracer.trace(f["sentence"], f["match"])
    for f in block[:300]:
        print(f"{'ERROR' if f['severity'] == 'hold' else 'REVIEW'} {f['page']} [{f['rule']}] {f['surface']} '{f['match']}' :: {f['sentence'][:150]}"
              + (f"  <- {f['source']}" if f.get("source") else ""))
    if len(block) > 300: print(f"... and {len(block) - 300} more")
    for e in stale:
        print(f"ERROR stale {'exception' if 'phrase' in e else 'disposition'} ({e['rule']}, {e['page']}, '{e.get('match', '')}') matches nothing")
    for p in exc_problems: print(f"ERROR tools/voice-exceptions.csv {p}")
    for p in disp_problems: print(f"ERROR tools/voice-dispositions.csv {p}")
    pages_w = sorted({w[0] for w in res["warnings"]})
    if pages_w: print(f"warning [abbreviation] {len(pages_w)} pages, e.g. {pages_w[0]}")
    by_rule, by_surface, by_section = summarise(res)
    if audit:
        print("\nby rule (rule, severity, status): count")
        for k, v in sorted(by_rule.items()): print(f"  {k}: {v}")
        print("open by surface:", dict(by_surface)); print("open by section:", dict(by_section.most_common()))
        print("scanned:", res["scanned"], "excluded files:", len(res["excluded"]))
    if jpath:
        if os.path.abspath(jpath).startswith(os.path.abspath(os.path.join(ROOT, "site"))):
            print("ERROR --json path is inside the public site tree; write detailed reports somewhere private"); return 1
        json.dump({"rules_version": cfg["version"], "dist": dist, "scanned": res["scanned"], "excluded": res["excluded"],
                   "findings": res["findings"], "abbreviation_warnings": res["warnings"]}, open(jpath, "w"), indent=1, ensure_ascii=False)
    holds = sum(1 for f in block if f["severity"] == "hold"); reviews = len(block) - holds
    used = sum(1 for e in exc if e["_used"]); dused = sum(1 for d in disp if d["_used"])
    print(f"voice: {holds} holds, {reviews} undisposed reviews, {len(stale)} stale entries, {len(exc_problems) + len(disp_problems)} register problems, "
          f"{len(pages_w)} abbreviation warnings; {sum(res['scanned'].values())} files read; {used} exceptions and {dused} dispositions used"
          + (" (audit mode: not failing)" if audit else ""))
    if audit: return 0
    return 1 if (block or stale or exc_problems or disp_problems) else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.path.insert(0, HERE)
        from voice_selftest import run
        sys.exit(run())
    sys.exit(main(sys.argv[1:]))
