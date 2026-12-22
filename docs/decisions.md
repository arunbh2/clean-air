# Decision connections

A decision connection answers one funder question on an existing intervention page by pointing at records that already exist. It adds no claim, rating, amount or relationship of its own.

- **Canonical file:** `research/decisions/decisions.yml`. It holds stable IDs by role and new authored wording: the question, scope note, open question, funding note, proposed check, cohort note, design note and return-link prompt.
- **Loader:** `research/analysis/decisions.py`. It resolves claim text, sources, provenance and locators from the registers at build time. Source IDs come from the claims and are listed once each.
- **Rendering:**
  - `site/templates/_decision.html`, inside **Evidence** on the bound intervention page and before the collapsed claims;
  - a return link on the bound gap row (`evidence/gaps.html#Gn`) and on the lever page;
  - a `decisions` entry in each evidence pack that includes the intervention, with editorial next steps kept under `editorial_next_steps`.
- **Checks:** `tools/check_decisions.py` (in `tools/check_all.py`), with `--self-test` for injected faults.

## Roles

| Role | What it may hold | What it may not hold |
|---|---|---|
| `problem_claim_ids` | read claims with a located passage that describe the problem in the decision's place | derived syntheses; claims with a partial or not-located review |
| `rule_claim_ids` | the rule or scheme (who is eligible, what is payable) | anything shown as receipt |
| `reported_payment_claim_ids` | totals reported by an authority | anything shown as receipt |
| `receipt_claim_ids` | a dated direct observation of who in a defined group was or was not paid (community research, primary study or evaluation), with a fingerprint | official totals, approvals, budgets, inventories, models, derived claims |
| `evaluated_effect_claim_ids` | evaluation studies of the response itself | a funding judgement; anything else (left empty when none exists) |

## Held, not deleted

A decision that fails any rule is **held** and is not rendered on any page, mirror, pack or corpus. This happens when a cited claim is withdrawn, is no longer `read`, loses its passage, gains a partial review, changes text (fingerprint) or falls outside the decision's place.

To release it again, re-read the changed record. Then update the fingerprint (`python3 -c "import sys; sys.path.insert(0,'research/analysis'); import decisions, csv; print(decisions.fingerprint(next(r for r in csv.DictReader(open('research/data/claims.csv')) if r['claim_id']=='C042')['claim']))"`) and rebuild.

## What the checks cannot do

They are structural. A person still judges:
- whether the authored question and notes are a fair reading of the records;
- whether a receipt observation's population and period are described correctly;
- whether a proposed check is ethical and feasible.

## Rollback

To remove a section, set `status: held` on the decision, or delete its entry from `decisions.yml`, and rebuild. The claims, corrections, gaps, edges and ratings are untouched.
