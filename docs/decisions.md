# Decision connections

A decision connection answers one funder question on an existing intervention page by pointing at records that already exist. It adds no claim, rating, amount or relationship of its own.

- **Canonical files:**
  - `research/decisions/decisions.yml`: stable IDs, typed evidence bindings and new authored wording.
  - `research/decisions/vocabulary.yml`: the concepts a binding can name (its "endpoint"), the qualifiers and an exact place crosswalk.
  - `research/decisions/relations.yml`: the typed relations, the decision kinds and the reviewed gap bindings.
  - `research/taxonomy/taxonomy.yml`: how these record types and the glossary terms are grouped and matched for readers (`docs/taxonomy.md`).
- **Loader:** `research/analysis/decisions.py`. It resolves claim text, sources, provenance, places and locators from the registers at build time. Source IDs come from the claims and are listed once each. Nothing is inferred: only declared bindings render, and no relation is derived by chaining others.
- **Rendering:**
  - `site/templates/_decision.html`, inside **Evidence** on the bound intervention page and before the collapsed claims. Headings, stage labels and the funding section come from the decision kind;
  - a return link on a reviewed gap row (`evidence/gaps.html#Gn`) and on the lever page (navigation only; it asserts nothing);
  - a `decisions` entry in each evidence pack that includes the intervention. Every evidence use is typed (`evidence_uses`), and editorial next steps stay under `editorial_next_steps`.
- **Checks:** `tools/check_decisions.py` (in `tools/check_all.py`), with `--self-test` for injected faults.

## Decision kinds

| Kind | Needs | Never carries |
|---|---|---|
| `income_protection` (D001) | a dated observation of receipt or non-receipt (`shows_observation`, endpoint `survey-reported-receipt` or `confirmed-receipt`); a cohort that includes people without active registration | an agency total, a rule or an approval shown as receipt; a secondary report shown as independent confirmation |
| `fleet_exposure` (D002) | a dated measurement (`cites_as_context`, endpoint `in-vehicle-measurement`, `roadside-concentration` or `personal-exposure`); stage labels for observed, unknown and proposed steps; the missing note | payment records or payment words; an inventory, apportionment share, model or approval shown as exposure or delivery |

An unknown kind holds the decision.

## Bindings

Each evidence use names:
- the claim;
- a relation: `shows_observation`, `cites_as_context` or `cites_evaluation`;
- an endpoint from the vocabulary;
- a place ID;
- the claim's own period;
- a setting;
- the register's locator (the review's passage pointer, else the claim's locator);
- a limitation (`register` uses the claim's notes);
- qualifiers where the endpoint needs them;
- a dependency fingerprint.

Every `[Cnnn]` inside authored text needs a binding too.

| Relation | Endpoint | Place | Period |
|---|---|---|---|
| `shows_observation` | an observation concept | inside the target place | overlaps the target period |
| `cites_as_context` | any non-effect concept | another place is allowed, with a visible "Context from ..." label | the record's own period, shown with it |
| `cites_evaluation` | `evaluated-effect` only, with `evaluates` equal to this intervention and a `comparator` | inside the target place | overlaps the target period |

The claim's evidence type has to be one the endpoint allows. That is how a board total is stopped from becoming receipt, an inventory from becoming exposure, an approval from becoming delivery and a model from becoming an observation.

Places come only from the exact crosswalk in `vocabulary.yml` (claim geography value to place ID). Substring matching is not used. A geography value with no crosswalk entry cannot be bound.

Gaps link only through `gap_bindings` in `relations.yml`. A shared claim ID never creates a link. G13 is deliberately not bound to fleet renewal: it asks about programme results across countries, not about a route evaluation.

## Held, not deleted

A decision that fails any rule is **held**. It is not rendered on any page, mirror, pack or corpus, and other decisions stay published.

The fingerprint covers:
- the claim's text, status, evidence type, geography, period, sources, locator and notes;
- its passage state and review;
- each source's date, URL and access state.

So a decision is also held when a bound claim is withdrawn, stops being `read`, loses its passage, gains a partial review, or changes any of those fields.

To release a held decision, a person re-reads the changed record and the decision's wording. Then print the current values:

```
python3 research/analysis/decisions.py --fingerprints
```

Copy the reviewed value into the binding and rebuild. Builds never renew fingerprints.

## Review events

A binding to a claim that has an effective passage review also records `review_event`, the review event (`research/data/review-events.csv`) it was checked against. A changed effective review holds the decision that cites it, even if the decision word and locator are unchanged. See `docs/review-history.md`. `python3 research/analysis/decisions.py --fingerprints` prints each binding's fingerprint and review event, and whether each is the one recorded.

## Meaning locks

Each decision records `semantics`: a short hash of the meaning of every concept, relation, qualifier and decision kind it uses. Only rule-bearing fields count:
- concept: definition, includes, excludes, observation flag, allowed evidence types, required and forbidden qualifiers, status;
- relation: direction, allowed kinds, place and period rules, required fields, endpoint limits;
- qualifier: definition;
- kind: record endpoints, record relation, allowed endpoints, banned words, required cohort.

Labels, aliases, glossary links, key order, spacing, case and a final full stop do not count.

A changed meaning holds only the decisions that use the changed item. For example, a new evidence type for personal exposure holds D002 and leaves D001. After review, print the current values with `python3 research/analysis/decisions.py --semantics` and copy them in. Builds never renew locks.

## Errata for dated exports

The dated report and brief in `research/exports/` are never overwritten. `research/exports/errata.yml` records:
- each file's sha256;
- the corrections that changed meaning after the file was made (CR014 for C042).

An erratum sits beside every link to the file, in the Markdown mirrors, in `llms-full.txt` and in `downloads/data/catalogue.json`. `tools/check_export_errata.py` checks all of this.

## What the checks cannot do

They are structural. A person still judges:
- whether the authored question and notes are a fair reading of the records;
- whether a record's population, place and period are described correctly;
- whether a proposed check is ethical and feasible;
- whether readers understand the stage labels.

No reader testing has been done.

## Rollback

- **One decision:** set `status: held` on it (or delete its entry) and rebuild. The other decision, the claims, corrections, gaps, edges and ratings are untouched. Checks stay green with a decision held.
- **The typed schema (vocabulary, relations, kinds):** revert the commit that introduced it. That restores the role-list loader with D001 only. CR014, CR015 and later corrections are separate commits and stay.
