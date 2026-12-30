# Editorial voice: the Clean Air publishing standard

Clean Air speaks to street vendors, district health officers, union organisers, parents, reporters, researchers and foundation trustees. They disagree about regulation, jobs, industry and spending. The site gives them common facts, real options and an honest account of uncertainty, without telling anyone what to do or who to blame, and without softening a documented finding or hiding evidence of harm.

This handbook is the single reference for how Clean Air writes. It shares its editorial philosophy with Common Shade (see [Lineage](#lineage-and-intentional-differences-from-common-shade)) and is enforced by `tools/check_voice.py` with the versioned rule configuration `tools/voice-rules.json`. Both run in `python3 tools/check_all.py`, and CI runs that before every deployment.

## 1. Scope

The standard applies to **everything Clean Air publishes in its own voice**, now and for every future addition:

- pages, headings, ledes, report chapters, cards, tables, labels, tooltips, alt text, link titles, form placeholders, empty and error states;
- page metadata: titles, descriptions, social cards and JSON-LD;
- systems-map evidence statements, loops, levers and journeys;
- decision pathways and decision records;
- country editions, thematic research sections and their method pages;
- calculators, worked examples and stress tests;
- latest signals: summaries, review notes ("why it may matter") and feed entries;
- machine-readable outputs: Markdown mirrors, `llms.txt`, `llms-full.txt`, `for-ai.json`, `for-ai.txt`, packs, data downloads, the catalogue and feeds.

It does **not** apply to other people's words or to the historical record: source titles, quotations, located source passages, statute and court text, and the earlier wording kept in the corrections register. The checker recognises these from the canonical records (see [How the check reads text](#3-how-the-check-reads-text)), not from quotation marks alone.

## 2. The rules

`tools/voice-rules.json` is authoritative: each rule has an ID, a family, a layer, a severity, a rationale, a pattern and examples that must pass and fail in the self-test. The table summarises version 2.1.0.

**Severities.** *Hold*: blocks the build until it is reworded or covered by a narrow, documented exception. *Review*: blocks until it is reworded or a disposition is recorded. *Cue*: listed for the periodic editorial reading; never blocks.

| ID | Severity | What it covers | Write instead |
|---|---|---|---|
| A-EMDASH | hold | Em dashes (and the entity, the horizontal bar, spaced double hyphens) in site prose | A full stop, comma, colon or brackets |
| A-CHATTER | hold | Production chatter: internal phase names, build notes, owner-decision labels, reviewer identities, placeholders | Say what was done ("the full source check") without internal labels |
| A-DIRECTIVE | hold | "should", "must", "need to" and similar in the site's own voice | Report a duty with its source: "the rule requires", "the court directed" |
| A-REVIEW-CLAIM | hold | Any statement that a person, an editor, an expert or an independent body reviewed or verified a record, unless it cites a registered documented review (DRnnnn) of a kind that supports the claim | Name the state: "supporting passage located", "an earlier reading recorded it as supported", "not yet re-checked" |
| A-REVIEW-EVAL | hold | A review, reading or check presented as showing that an intervention works | Say what the review recorded about the record; cite an evaluation for effects |
| A-AI-SELF | hold | Wording that describes the site's own work as done with AI tools, or names an AI product in its process (owner decision, 30 December 2026) | Describe the record and its source; report other organisations' AI work only in their words, with their source |
| A-SUSPICION | hold | Words that plant wrongdoing (alleged, fraud, scam), even in a denial | Describe what the records show and do not show |
| A-ACCUSE | hold | Accusatory labels (failed, blamed, negligent, refused to) | "had not issued", "said local authorities had allowed", "attributed it to". A court's finding stays, reported with the court in the same clause |
| A-PROMO | hold | Promotional superlatives (landmark, flagship, game-changing) | Describe what was done and what is known |
| A-RANKING | hold | League tables and superlatives about places, organisations or technologies ("the worst air in the world") | Units, dates and limits. A ranking published by a named body may be reported, attributed and dated |
| B-HARSH | hold | Verbs that impugn intent or scold | The documented delay, gap or finding, with its source |
| B-ADVOCACY | hold | Calls to action and substitutes for should/must | A description of the option and its evidence |
| B-LOADED | hold | Campaign metaphors and presupposition (gas chamber, airpocalypse, waste mafia) | The measurement, with its unit and period |
| B-CERTAINTY | review | Strong certainty or causal words (proves, proven, guarantees) without a record in the same sentence | Cite the claim or source, or state the design: "tested in a randomised trial" |
| C-POLITICAL | hold | Political characterisation of governments or parties | The institution and the measure |
| C-PERSON-NAME | review | An honorific followed by a name in site narrative | The institution or role |
| C-PROJECTION | review | A forecast or modelled outcome in a claim whose evidence type is observed | Label it a target, commitment or attributed projection, or correct the evidence type |
| C-JUDGEMENT-NEAR-ACTOR, C-ALARM | cue | Evaluative or alarm words near a public actor | Kept where a source uses the word for a defined event; otherwise the measurement |
| D-PERSON-LABEL | hold | Reductive labels: the elderly, slums, scavengers, the poor, victims, wheelchair users | Older persons; low-income settlements; waste pickers; people on low incomes; persons who use wheelchairs |
| D-PREFERRED-FORM | hold | "people with disabilities", "older people" | "persons with disabilities", "older persons" |
| D-PERSON-CUE | review | Labels that are often, not always, reductive (vulnerable groups, elderly) | Name who is affected; keep the source's term inside its attribution ("groups the advisory names as vulnerable") |
| D-SPELLING | hold | US spelling in editorial prose | British spelling. Official names, statutes and titles keep their own spelling (the `protected_names` list) |
| D-UNREVIEWED-LANGUAGE | review | Text in another script | Published only with a disposition (a name given beside its English form) or after a speaker's review |
| X-OUTPUT | hold | A required output is missing, unparseable or the build is too small to check | Fix the build; zero findings on a missing page mean nothing |

Two further checks run on every page: every evidence badge carries its text label (A-LABEL), and abbreviations such as PM2.5, AQI and GRAP are expanded or linked on first use (a warning).

## 3. How the check reads text

- **Every surface.** Visible text (with words split across tags joined back), titles, meta descriptions, JSON-LD, `title`, `aria-label`, `alt` and `placeholder` attributes, Markdown, JSON and CSV values, XML feeds, SVG text and JavaScript strings. Only the brand link's fixed accessible name "Clean Air — home" is exempt.
- **Whose words.** Text in curly quotes, `<cite>`, `<blockquote>`, `<q>`, `[data-voice="verbatim"]` and code is not read as the site's voice. Beyond that, a matched phrase is checked against the canonical records: if the surrounding words come from a source title, a located passage, a passage pointer, a review-event locator, an edge-evidence locator or the earlier wording in the corrections register, the finding is classified *protected*. A word quoted inside a correction's reason ("'must' replaced by 'the rule requires'") is *mentioned*, not used. Clean Air's own claim text is always read, even when a source uses the same words.
- **Attribution.** A certainty word inside a sourced claim is classified *attributed*; a court finding reported with the court, and a ranking reported as a named body's description or estimate, do not fire.
- **Exceptions** (`tools/voice-exceptions.csv`) cover holds. Each row names the exact pages (no wildcards at the start, no whole-site scopes), the rule, the exact matched wording, a context phrase of at least six characters and a reason of at least twenty. An exception that matches nothing is stale and fails the check.
- **Dispositions** (`tools/voice-dispositions.csv`) cover reviews: `keep`, `keep-protected`, `reword-pending` or `not-applicable`, tied to a sentence fingerprint that is the same in HTML, Markdown and JSON. Each records who prepared it and when. A disposition prepared by the AI assistant says so ("AI-prepared, pending editor confirmation") and is not an editorial approval.
- **Detailed reports** (`--audit`, `--json PATH`) never go inside `site/` and never into CI artefacts.

```bash
python3 tools/check_voice.py
```

```bash
python3 tools/check_voice.py --audit --json /path/outside/the/repo/voice-audit.json
```

```bash
python3 tools/check_voice.py --self-test
```

## 4. Evidence distinctions the wording has to keep

1. **Located is not reviewed, and a reading is not a verification.** Six kinds of review provenance are kept apart (`research/data/review-provenance.yml`):

   | Kind | What it shows | How the site may describe it |
   |---|---|---|
   | Automated passage match | The figures and wording appear in one passage of an accessible copy | "Supporting passage located" |
   | AI-assisted reading | A reading prepared by an AI assistant for the editor was recorded | "An earlier reading recorded it as supported" (never as human or independent review) |
   | Earlier reading, reviewer not recorded | A reading was recorded on a date; who made it is unknown | "An earlier reading recorded it as supported" |
   | Documented editorial review | A person acting for Clean Air checked a stated scope on a stated date | "A documented editorial review (DRnnnn) recorded ..." |
   | Independent technical review | A reviewer outside Clean Air checked a stated scope | "An independent technical review (DRnnnn) found ..." |
   | Independent evaluation of an intervention | A study measured an intervention's outcomes | Cited as a source with evidence type `evaluation`; it is not a review of a record |

   A sentence may claim a human or independent review only by citing its `review_id` in `research/data/documented-reviews.csv` (rule A-REVIEW-CLAIM); "independent" wording needs an independent technical review. The register is empty until a real review is documented. No existing match, reading or review event is ever relabelled as a documented or independent review: a new review is a new row, dated on or after the day it took place (`tools/check_review_provenance.py`). Public text names no reviewer. A review of a record never shows that an intervention works (rule A-REVIEW-EVAL). Nothing published describes the site's own drafting, reading, reviewing or summarising as done with AI tools, and the internal provenance kinds are not listed on public pages (rule A-AI-SELF; owner decision, 30 December 2026).
2. **Approved, committed, disbursed and evaluated are separate.** An approval is not a disbursement, and spending is not a result.
3. **Modelled is not measured.** Model shares, inventory shares and projections are labelled as such, with the model, place and period.
4. **Time-bound is not standing.** A real-time ranking or a single reading keeps its date and time ("on the afternoon of 31 March 2025").
5. **Absence of evidence is not evidence of no effect.** "No adequate evidence found" means unstudied or inconclusive.
6. **An account is not a finding.** "The supervisor told one newspaper" is not "the cause was". Implementer and company figures are labelled as reported by them.
7. **Interpretation is labelled.** A loop, a lever or a hypothesis is an interpretation unless it was studied end to end.

## 5. Rights-based and dignified language

- Persons with disabilities; older persons; persons who use wheelchairs.
- Waste pickers, sanitation workers, informal workers: name the work, not a stigma.
- Low-income settlements or neighbourhoods, unless a city's administrative category is the subject (Pune's subsidy for "slum households" is the city's term and is reported as such).
- "Groups the advisory names as vulnerable" rather than adopting "vulnerable groups" as the site's own label.
- Group labels change; the identifiers (`group_id`, URLs) do not.

## 6. Attribution and diplomacy

- Report speech as speech: "the minister said local authorities had allowed", not "the minister blamed local authorities".
- A lawsuit is described by what it concerns ("over their response to seasonal haze"), not by adopting the plaintiffs' charge.
- A court's finding is reported as the court's, with the court named in the same clause.
- A model share describes how pollution moves between places; it is not a judgement about any government.

## 7. Directives, decision tests and method steps

The site does not instruct cities, funders or readers. A decision table states the test ("The renewal test: does the contract name a fallback destination and a payment period?"), not an order ("Renew only if…"). Numbered steps in a clearly labelled method checklist (how to trace a methane baseline, how to use a calculator) may use the imperative, because they describe a procedure rather than a policy choice.

## 8. British spelling

Programme, organisation, fertiliser, subsidised, totalling, centre, labour. Official names, statutes, source titles and quotations keep their own spelling: the Fertilizer (Management) Act, the Clean Blue Skies Program, the Center for Atmospheric Pollution Studies. Add a name to `protected_names` in `tools/voice-rules.json` rather than respelling it.

## 9. Before and after: examples from this site

| Before | After | Why |
|---|---|---|
| "24-hour values must be met 98% of the time" (C002) | "the standard requires 24-hour values to be met 98% of the time" | Legal duty kept, reported as the rule's |
| "most urban local bodies failed to issue cards" (C107) | "most urban local bodies had not issued cards … according to the waste pickers' federation" | No blame; attribution kept |
| "the environment minister blamed local authorities for allowing garbage to accumulate" (C354) | "the environment minister said local authorities had allowed garbage to accumulate" | Reported speech |
| "for failing to address seasonal haze" (C214) | "over their response to seasonal haze" | The charge is the plaintiffs', not the site's |
| "made Kathmandu's air quality the worst in the world" (C410) | "made Kathmandu's air hazardous" | No ranking; the source supports "hazardous" |
| "the Kathmandu Valley ranked as the world's most polluted city" (C415) | "On the afternoon of 31 March 2025 … ranked as the world's most polluted city, according to the Kathmandu Post" | A momentary ranking keeps its time and attribution |
| "truck drivers and scavengers among the missing" (C353) | "truck drivers and waste pickers among the missing" | Name the work |
| "many previously unserviced slums" (C331) | "many low-income settlements that previously had no collection" | Dignity, meaning unchanged |
| "Outdoor smog towers do not [work]" (home) | "An outdoor smog tower cut particles by about half within 20 metres but far less further away, and Delhi's pollution board told the tribunal the towers were ineffective" | Precision: the evaluation found a local effect |
| "an earlier human review said supported" (claim register) | "an earlier reading of the source recorded it as supported" | Never claim human review |
| "Renew only if the contract names a fallback destination" (markets) | "The renewal test: does the contract name a fallback destination and a payment period?" | A test, not an order |
| "Phase 2 re-checked every source" (report) | "A full source check re-read every source" | No production chatter |
| "Enforcement and anti-corruption controls" (interventions) | "Enforcement and independently audited test results" | Describe the control, not the suspicion |
| "Model shares … do not assign blame to any government" | "Model shares describe how pollution moves between places; they are not a judgement about any government" | No blame frame, even in denial |

## 10. Corrections, reviews and fingerprints

- Rewording a claim's text is logged in `research/data/corrections.csv` as `reworded`, with the earlier wording in `old_text` and a reason that says the meaning is unchanged (or what precision was added and why). Claims are never deleted.
- A claim with a recorded review (`research/data/review-events.csv`) is not reworded without a new review: rewording changes its fingerprint and voids the review. Such claims keep their wording under a documented exception until a controlled rewording with a new review is made (C087 and C147 are queued; 'older persons' is the preferred term).
- A claim or edge fingerprinted by an evidence-use draft (`research/systems-map/edge-evidence.csv`) waits for the next edge review; so does a claim bound to a decision record.
- Never regenerate a fingerprint to force a pass, rewrite a quotation, edit a dated download or overwrite a historical correction.

## 11. Checklist for any new page, record, signal or export

1. Plain first answer; one point per paragraph; terms expanded on first use.
2. No should/must, no orders, no blame, no rankings, no hype, no em dashes, British spelling.
3. Every factual statement traces to a claim or source with a date; modelled, reported and measured are labelled.
4. People are named by their work or situation, with rights-based forms.
5. Nothing says who reviewed a record, or presents an automated match as a verification.
6. Metadata, alt text, link titles and machine-readable copies say the same as the page.
7. `python3 tools/check_all.py` passes, with no new exception unless it is narrow and explained.

## 12. Maintaining the rules

- To add or change a rule, edit `tools/voice-rules.json`, add at least one failing and one passing example, bump `version`, and run the self-test. Never widen an exception or add a blanket bypass to pass a check.
- To add a fixture case for a new surface, extend `tools/fixtures/voice/` and `tools/voice_selftest.py`.
- Review cues (C-ALARM, C-JUDGEMENT-NEAR-ACTOR) and the dispositions at each research edition.
- Older tools read the legacy rule names (`em-dash`, `prescriptive`, `blame`, `hype`, `ranking`) through `check_voice.RULES`.

## Lineage and intentional differences from Common Shade

Clean Air shares Common Shade's editorial philosophy: diplomatic sensitivity, intellectual discipline and respect for the reader. Its rules were read from `arunbh2/beattheheat-asia` (`data/schema/tone.json`, `tools/check-voice.js`, `scripts/editorial-lint.mjs`, revision `9273cd0a560b`). Clean Air keeps its own build, evidence standards and identity. Intentional differences:

- Clean Air adds rights-based language and British spelling checks, which Common Shade does not run.
- Clean Air classifies provenance from its canonical records (source titles, located passages, corrections), because its pages quote sources heavily; Common Shade relies more on its attribution pattern.
- Clean Air adds the review-provenance rules (A-REVIEW-CLAIM, A-REVIEW-EVAL, with the six kinds in `research/data/review-provenance.yml`) and the projection check on claim records.
- Clean Air keeps its four evidence labels and funding classes; tone rules never change a rating.

## Fixed strings

The brand link's accessible name is exactly "Clean Air — home" (`CLAUDE.md`). It is the one place an em dash appears in site text, and the checker exempts only that attribute.
