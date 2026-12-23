# Review history

A passage review is an editorial act: someone read a source against one version of a claim and recorded whether a supporting passage was there. It is not an independent study, and an earlier review never counts as extra evidence.

Until CA-02C.1, `research/data/passage-reviews.csv` held one row per claim, so every new review overwrote the last one. Now:

| File | Role |
|---|---|
| `research/data/review-events.csv` | The single source. Rows are only appended; none is edited or deleted. |
| `research/data/passage-reviews.csv` | Generated compatibility view: one effective row per reviewed claim, with the same columns and meaning as before. Every earlier reader works unchanged. Never edit it by hand. |
| `research/analysis/reviews.py` | Resolver: rules, effective review, view. |
| `tools/review_events.py` | The one route for changes: `validate`, `show`, `view`, `preview`, `apply`, `check-base`, `import`, `--self-test`. |

The column meanings are in `research/data-dictionary.csv`, and the published schema is generated from them.

## Which review counts

Each event may name the earlier event it `supersedes`, for the same claim only. The one event per claim that nothing supersedes is the **effective review**. File order and dates never decide precedence.

The checks reject the following:
- two effective reviews for one claim;
- a fork, where two events supersede the same one;
- a cycle;
- a link to a missing event or to another claim's event;
- a superseding event dated before the event it replaces (the same date is allowed);
- duplicate or out-of-order IDs;
- an edited row (`event_hash`);
- an unknown claim or source.

Every event records `claim_sha`, the hash of the claim text the reviewer read. It must be the claim's current text, or an old or new text recorded in `corrections.csv`, so each review binds losslessly to the version it covered. If the text changed between two events, a correction must link the two versions.

The effective review must meet three conditions:
- it is for the current text;
- it cites only sources the claim still cites;
- none of its sources is now recorded as unreachable.

Otherwise the review is stale and the check fails until a new event is added.

### Carrying a review across a rewording

A `carried` event records an editorial judgement that an earlier review still covers a reworded claim. It needs a `reworded` correction. It keeps the earlier decision, locator, sources and scope, and its rationale says the source was not re-read. Any other text change needs a new review.

The view keeps the note and date of the reading itself, not of the carry-over.

### Agreement with the passage register

`claim-passages.csv` must not claim more than the effective review allows. A passage marked "manual review: reviewer located" needs an effective `located` review, and "main passage located" needs `partial`. An automated passage match stands on its own.

## How decisions cite a review

Each decision binding to a reviewed claim records `review_event`, the event that use was checked against. This is in addition to its dependency `fingerprint`. If the effective review changes, the decision citing the claim is held, even when the decision word and locator stay the same. Examples:
- a new event with a different scope;
- different sources;
- a different claim version.

Decisions that do not cite that claim are not held. Builds never update `review_event` or `fingerprint`.

Systems-map link citations cite their review the same way, by event ID (`docs/edge-evidence.md`): a later event flags the use for reassessment and never repoints it.

## Append-only in CI

`review_events.py check-base` compares the ledger with the trusted base. Every accepted event must still be present, unchanged and in the same position; only appends pass.

| Situation | Base used |
|---|---|
| Branch | merge base with `origin/main` |
| `main` itself | first parent of HEAD |
| Override | `--base REF` or `REVIEW_EVENTS_BASE` |

The deploy workflow fetches full history (`fetch-depth: 0`). In a shallow clone or a copy without Git history the check **fails** with "append-only was NOT checked". It never passes silently. The view and every other rule still rebuild and validate without history.

## Migration (22 December 2026)

`import` ran once; running it again adds nothing.
- The 101 rows then in `passage-reviews.csv` became `imported` events, with the commit that first recorded each one.
- Git history held one earlier distinct row, C102's 23 November review, which became a `recovered` event. Its claim text is CR016's old text.
- No event was inferred from dates.

Two imported reviews were for earlier claim texts, and each got one new event the same day:
- **C212 (RV0103, carried):** CR012 removed "by the cutoff". The facts reviewed are unchanged, and the sources were not re-read.
- **C042 (RV0104, review):** S017 was re-read against the narrowed text (CR014). The decision and locator are unchanged.

The view kept every claim, decision, locator and status total. Two things changed in it:
- C042's note and date changed, as above;
- 17 rows lost unnecessary CSV quotes, with parsed values identical.

Decision fingerprints did not change. Three bindings now cite their review events: D001 C040 (RV0017), D001 C042 (RV0104) and D002 C031 (RV0011).

## Inspect and change

Show every event for C102, oldest first, and which one is effective:

```bash
python3 tools/review_events.py show C102
```

Show C102's current row in the view:

```bash
python3 tools/review_events.py view C102
```

See what an event would do, then append it:

```bash
python3 tools/review_events.py preview --claim C042 --decision located --sources S017 --locator "Survey findings" --rationale "..."
```

`apply` with the same flags appends the event, superseding the current effective review, and regenerates the view.

**Rollback** is a new event that supersedes the wrong one and restores the earlier decision. Nothing is deleted.

If the code is rolled back, the committed `passage-reviews.csv` keeps its last valid content and the ledger stays as data.
