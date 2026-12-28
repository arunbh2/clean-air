# Data model

One canonical record in `research/`. Everything public is generated from it by `site/build.py` (pages) and `site/build_agent.py` (packs, mirrors, agent files, catalogue, feed). Nothing public is hand-copied.

## Canonical files

| File | Key | Holds |
|---|---|---|
| `data/claims.csv` | `claim_id` (Cnnn, append-only) | claim text, sources, locator, evidence type, place, period, status (`read`, `provisional`, `withdrawn`) |
| `data/sources.csv` | `source_id` (Snnn, append-only) | title, publisher, dates, URL, type, access status |
| `data/claim-passages.csv` | `claim_id` | passage-level verification state, excerpt, scores, date |
| `data/review-events.csv` | `event_id` | append-only history of passage reviews (one row per review event, bound to the claim text read; explicit `supersedes`). Rules in `docs/review-history.md`; changes only through `tools/review_events.py` |
| `data/passage-reviews.csv` | `claim_id` | generated view: the effective review per claim (located, partial, not_located) with notes. Same columns as before; never edited by hand |
| `data/verification.csv`, `data/source-checks.csv` | claim / source | earlier figure-level verification and reachability (kept) |
| `data/review-provenance.yml` | kind id | the six kinds of review provenance (automated passage match, AI-assisted reading, earlier reading with reviewer not recorded, documented editorial review, independent technical review, independent evaluation of an intervention), what each shows and does not show; versioned, adopted 23 December 2026 |
| `data/documented-reviews.csv` | `review_id` (DRnnnn) | documented editorial reviews and independent technical reviews only: kind, record, scope, reviewer role (never a name), dates, documentation. Empty until a real review is documented; never backdated and never an upgrade of an existing reading (`tools/check_review_provenance.py`) |
| `data/corrections.csv` | `correction_id` (CRnnn) | what changed, earlier wording, reason, date |
| `data/changelog.csv` | `change_id` | dated public changes (feed) |
| `data/organisations.csv`, `projects.csv`, `organisation-project-roles.csv`, `funding-flows.csv`, `programmes.csv`, `funders.csv` | org / J / role / FL / P / funder | the organisations and funding atlas |
| `data/interventions.csv`, `evidence-map.csv`, `evidence-gaps.csv`, `community-impacts.csv`, `countries.csv`, ... | various | evidence, communities, places |
| `site-content/*.md`, `site-content/questions/*.md`, `report/*.md` | file | narrative copy, worked questions, report |
| `data-dictionary.csv` | dataset, column | descriptions used in the catalogue and JSON Schemas |
| `decisions/decisions.yml` | `decision_id` (Dnnn) | editorial decision connections: decision kind, typed evidence bindings (claim, relation, vocabulary endpoint, place, period, setting, locator, limitation, dependency fingerprint), gaps, edges, lever, and new authored wording only. Resolved by `analysis/decisions.py`; rules in `docs/decisions.md` |
| `decisions/vocabulary.yml` | concept `id` | decision vocabulary (version 1.0): concepts with label, aliases, definition, inclusions, exclusions, near miss, basis, status and allowed evidence types; qualifiers; exact geography-to-place crosswalk. Reuses glossary entries by `glossary_slug` |
| `decisions/relations.yml` | relation `id` | typed relations (subject, object, direction, inverse wording, allowed kinds, required qualifiers, basis, what invalidates them), decision kinds and reviewed gap bindings |
| `taxonomy/taxonomy.yml` | term ref (`glossary:<slug>`, `record:<id>`) | term classification: topic group, facets, glossary search aliases, broader concepts, typed matches from record types to glossary terms (with reviewed hashes), status, worked comparisons. Text stays in `glossary.csv` and `vocabulary.yml`. Loader `analysis/taxonomy.py`; rules in `docs/taxonomy.md`; published as `downloads/data/taxonomy.json` |
| `exports/errata.yml` | export `file` | errata for dated exports: recorded sha256 (the file is never overwritten), the corrections it predates and where they appear |

## Derived fields (computed at build, never stored twice)

| Field | Rule |
|---|---|
| Verification state | from `claim-passages.csv`; `withdrawn` if the claim's status is withdrawn |
| Provenance class | `evidence_type` mapped to: primary data or research study · evaluation study · regulator or official programme · organisation or funder report (self-reported) · media account · modelled estimate · community research · testimony or court record · site inference |
| Funding stage | source wording mapped without inference: announced · approved · committed (awarded) · disbursed · legal obligation · stage not specified in source. "Expended" and "independently evaluated" are never inferred; results stay in their own field. |
| Evidence basis of an organisation | `source_class` mapped to independent test · official record · funder's record · organisation's own account · company's own account · news reporting |

## Verification states

| State | Meaning | Counts in this build |
|---|---|---|
| `passage_found` | either an automated window of up to three sentences in an accessible copy holds every figure in the claim and at least 35% of its content words (50% when the claim has no figures), or a reviewer located the passage (recorded in `data/passage-reviews.csv`) | 201 (142 automated, 40 reviewer-located, 19 main passage located with remaining figures found elsewhere in the same source) |
| `needs_manual_review` | the passage check did not confirm it, but an earlier reading recorded "supported" (who prepared it was not recorded); the passage has to be located again | 18 (each with a reviewer note saying what is missing) |
| `source_accessible_passage_not_found` | text read, no supporting passage, no earlier reading recorded support | 0 |
| `not_accessible` | no text could be obtained automatically (not the same as a dead link) | 3 |

Gate: any claim after C222 that is marked `read` must be `passage_found`, or the validator fails. Claims C001 to C222 are reported as they stand, so the 18 awaiting review are visible on the claim register, in packs and in `claims.json`. **Limitation:** the matcher works on extracted text; passages from tables can read as a jumble (for example C001), and a match on figures plus wording is strong evidence of support, not proof of correct interpretation.

## Integrity rules (`research/analysis/validate.py`)

Unknown IDs, bad ratings, unsourced roles or flows, amounts resting on snippets, sources after the cutoff (existing). Added: every claim has a passage check with a known state; a `passage_found` row has an excerpt; new claims need a located passage; statuses limited to read / provisional / withdrawn; every correction has a known type, date, record and reason; a withdrawal in `corrections.csv` matches the claim's status, and every withdrawn claim has a correction; worked questions reference only existing records and tokens.
