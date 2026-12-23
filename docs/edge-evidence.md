# Edge evidence: what each citation on a link establishes

A link on the systems map cites claims (`claim_ids` in `research/systems-map/edges.csv`). Until CA-02C.2 the map did not say what each
citation shows for that link: a direct observation, a model, a mechanism or only background. A located passage shows that a source
says what the claim says. It does not show that the claim establishes the link, and one located passage is a screening minimum, never
proof that the rating is right.

## Files

| File | Role |
|---|---|
| `research/systems-map/edges.csv` | Canonical for the link and for which claims it cites. Unchanged. |
| `research/systems-map/edge-evidence.csv` | One row per use, keyed by (`edge_id`, `claim_id`). The set of pairs equals the pairs in `edges.csv` exactly. |
| `research/systems-map/edge-evidence-terms.yml` | Namespaced vocabulary (`edge_evidence`): roles, support, assessment states, designs, fit rules, assertion fields, places. Kept apart from the decision vocabulary, whose concepts type decision endpoints. |
| `research/systems-map/edge-evidence-backlog.csv` | Strong and Moderate links without a fitting editorial use at migration. May only shrink. |
| `research/analysis/edge_evidence.py` | Loader and rules. Resolves claims, sources, passages and reviews through `reviews.py` and `decisions.dep_fingerprint`; copies no claim text. |
| `tools/check_edge_evidence.py` | Check and fault-injection self-test (in `tools/check_all.py`). |

Column meanings are in the docstring of `edge_evidence.py`.

## A use

- **Role:** `observed-link`, `modelled-link`, `mechanism`, `context`, `node-only` (the record is about one end of the link only) or `unassessed`.
- **Design:** for example `source-apportionment`, `emission-inventory`, `global-model`, `health-impact-model`, `cross-sectional`, `document-review`, `rule-text`.
- **Support:** `supports`, `qualifies`, `conflicts` or `unresolved`. Context and node-only records never "support" a link.
- **Place and period,** a one-line `shows` and a one-line `limit`.
- **Review event:** the passage review the assessment relied on, when the claim has one. A later event never repoints the use; it flags it.
- **Fingerprints:** `claim_fp` (claim record, passage state, review, sources) and `edge_fp` (from, to, mechanism, direction, relation kind,
  geography). Changing the rating wording, uncertainty or the link's other claims does not flag a use.
- **Assessment:** `pending` (not assessed), `draft` (prepared for the editor, never counted) or `editorial` (the editor's decision).
  `assessed_by` records who prepared the row truthfully. An AI-prepared or automated row cannot be marked editorial.

## Two results, reported separately

**Structural** (blocks the build): missing, duplicate or orphaned uses; unknown terms; a false support label; a modelled record labelled
as an observation; a reasoned hypothesis presented as measured; a missing, wrong or superseded review event; a stale fingerprint; a place
outside the claim's geography; a source the claim does not cite; an AI-prepared row marked editorial. Pending rows are allowed.

**Editorial** (per Strong or Moderate link): supported when at least one editorial use supports it, fits the link's kind and lies within
its places, and no assessed use conflicts. Fit by kind:

| Link kind | Uses that can count |
|---|---|
| causal | direct observation; source apportionment of measured samples; a model only when the link's own wording says it is modelled |
| associative | direct observation; a model only when the link's own wording says it is modelled |
| mechanism | mechanism; direct observation |
| reasoned hypothesis | none needed (never Strong or Moderate) |

A conflict triggers review even where another record supports the link. An emission inventory share is a share of emissions, not of the
air, so it does not count for a causal link about concentrations. A global model never establishes a local change.

Links that are not supported are listed in the backlog. A new shortfall (a new Strong or Moderate link, an upgraded rating, or a listed
link removed while still unsupported) blocks the build. Ratings are never changed by these checks. Map pages never say the backlog is cleared.

## Readers

Public link details show "What the evidence shows" only for editorial uses, with the claim link and the limit, plus how many cited records
are not yet assessed ("not assessed is not evidence against the link"). At migration no use is editorial, so public pages are unchanged.
A private preview shows drafts, marked as drafts:

```bash
CLEAN_AIR_EDGE_EVIDENCE_PREVIEW=1 CLEAN_AIR_DIST=/tmp/ee-preview python3 site/build.py
```

## Migration (23 December 2026)

- 63 links, 124 uses of 90 claims, no duplicate pairs. 39 claims have a review event; they touch 58 uses. Neither count means a link was verified.
- All 124 uses were created as pending. 24 drafts were then prepared for the editor on the priority links (E58, E61, E62, E03, E06, E09,
  E22, E27, E31, E43, E47) and the hypothesis controls (E60, E63, E64), each read against its source. Uses whose source text could not be
  retrieved stayed pending.
- 37 Strong or Moderate links entered the backlog. No rating, verdict, decision, export or published page changed.

## Workflow

1. Read the source passage and its qualifications for the use.
2. Get fingerprints for the use: `python3 research/analysis/edge_evidence.py --fingerprints E61`.
3. Fill the row: role, design, support, place, period, shows, limit, source, locator, review event, fingerprints, assessment, assessed_by, date.
4. Only the editor sets `editorial`. When a link becomes supported, remove it from the backlog in the same change.
5. A passage review belongs in `tools/review_events.py`; do not re-review an unchanged claim just to log a new use.
6. Run `python3 tools/check_all.py`.

## Rollback

Remove the two steps from `tools/check_all.py`, the include in `site/templates/_sm_edge.html` and the block in `site/build_map.py`. The data
files stay as records. Public output is identical with or without them while no use is editorial.
