# Term classification (taxonomy)

The glossary page (`crisis/glossary.html`) shows the site's terms in one place: the plain-language glossary terms and the record types that decisions cite. It also shows two worked comparisons of what each record can and cannot show.

## One classification, no copies

| File | Holds | Does not hold |
|---|---|---|
| `research/data/glossary.csv` | plain-language text of each glossary term: definition, analogy, caution, related terms, claim IDs | groups, facets, matches |
| `research/decisions/vocabulary.yml` | record types: definition, inclusions, exclusions, aliases, evidence rules (the authority for endpoint constraints) | reader groups, glossary matches |
| `research/taxonomy/taxonomy.yml` | group, facets, search aliases for glossary terms, broader concepts, typed matches, worked comparisons, status | any definition or record-type alias |

References are namespaced: `glossary:<slug>` and `record:<id>`. Existing glossary anchors stay as they are (`#exposure`). Record types use `#record-<id>`. New stable IDs are reserved for genuinely new concepts.

- **Loader:** `research/analysis/taxonomy.py`. It resolves text from the two sources at build time. `--hashes` prints the current match review hashes.
- **Check:** `tools/check_taxonomy.py`, with `--self-test`. Both run in `tools/check_all.py`.

## Rules

- **Coverage.** Every glossary slug and every record type is classified exactly once. An internal term (today only `record:problem-context`, an editorial binding role) is never published or linked from a public term. A `draft` or `superseded` term is never published.
- **Aliases.** An alias is a true synonym or a spelled-out form, used for search only. Aliases are never used in reasoning or as site-wide automatic links. They are checked for collisions with every other label and alias after Unicode NFKC normalisation, case folding and removal of punctuation. Record-type aliases live only in `vocabulary.yml`. Version 1.1 removed aliases that named a narrower or different concept:
  - "board approval" on fleet approval;
  - "court direction", "eligibility rule" and "payment rule" on scheme rule;
  - "buses deployed", "approved bus programme" and "shift exposure".
- **Broader.** A broader concept includes every case of the narrower one. Cycles are rejected. Supersession chains are rejected if they loop.
- **Matches** run from a record type to a glossary term. Each has a type, a basis, a rationale and a `reviewed_hash` of both definitions, so an edit to either definition fails the check until someone re-reads the match.

  | Type | Meaning |
  |---|---|
  | `exact` | the same concept; it also needs an `equivalence_review`, because a shared word is not equivalence |
  | `narrower` | every case of the record type is a case of the glossary term, not the reverse |
  | `broader` | the reverse of narrower |
  | `related` | navigation only; it asserts no inclusion and no equivalence |
  | `unresolved` | not yet decided; never treated as a synonym |

- **Inverse links** ("Used in") come only from published decisions' validated bindings and stages, never from word overlap. A held decision loses its comparison and every derived link on the glossary page and in `taxonomy.json`. The terms themselves stay.
- **Worked comparisons** name concepts. What the decision's records show for each row is resolved from its bindings at build time, so a held decision removes its comparison. Authored text holds no figures. It names no place outside the decision's records, and it avoids the phrases listed under `forbid`.

## The five earlier glossary links, by meaning

These five came from the `glossary_slug` field in `vocabulary.yml`. They were reconciled in CA-02B and none was assumed to be equivalence.

| Record type | Glossary term | Type | Why |
|---|---|---|---|
| fleet-approval | board-approval | related | A government fleet decision and a lender's board decision overlap only for bank-funded fleets; neither includes the other. |
| emissions-inventory | emission-inventory | related | Same method, two spellings; the record type is a share taken from an inventory, not the inventory. A narrower definition is proposed for owner review. |
| ambient-source-contribution | source-apportionment | related | A result versus the procedure that estimates it. |
| personal-exposure | exposure | narrower | Exposure can be measured or estimated (IPCS Risk Assessment Terminology, 2004, printed pages 12 and 103 to 104); this record type admits only measurement on or near the person. Dose is separate. |
| evaluated-effect | independent-evaluation | related | A result from a comparison versus who did the evaluation; independence alone does not establish attribution. |

Two new navigation-only matches were added: roadside-concentration and in-vehicle-measurement are each related to exposure, as concentrations in places rather than a person's exposure.

## Inventory and inventory share (CR018, CR019)

Before 22 December 2026, the glossary term (emission inventory) and the record type (emissions inventory share) had the same definition, which also said inventories are not built from measurements. Source S285 (US EPA EIIP Volume IX, Chapter 1, 1999) describes inventories built from emission factors applied to activity data, and from stack monitors. It also says emission factors usually come from direct source tests.

The definitions now differ:
- **Emission inventory:** what sources release in an area and period.
- **Emissions inventory share:** one source's percentage of that inventory's total for one pollutant. A caution says the share is not a share of the air at a place or of what a person breathed.

The match stays `related`, and it was re-reviewed with a new hash. No published decision uses the record type, so no decision changed.

When reading a share, check six things:
- pollutant;
- unit;
- area boundary;
- period;
- which sources the inventory includes (C066: informal units can be missing);
- the denominator (C149: a share of all pollutants by weight is not a share of PM2.5).

**Synthetic illustration, not a finding:** if an inventory totals 100 tonnes of PM2.5 for a city in a year and attributes 20 tonnes to transport, transport's inventory share is 20%. That says nothing about how much of the PM2.5 measured at a roadside came from transport, or how much a person breathed.

## Meaning locks on decisions

A change to a bound concept's meaning must not silently change a published decision. See `docs/decisions.md`, "Meaning locks".

## Rollback

- **Display:** revert the glossary template and the taxonomy commit. The glossary returns to its plain list with the same anchors.
- **Registry:** `research/taxonomy/` and `research/analysis/taxonomy.py` can be removed with their check steps. `glossary.csv` and `vocabulary.yml` stay valid on their own.

Corrections and their history are separate commits and are not affected.
