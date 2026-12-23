# Market test: who pays for the last tonne?

A decision journey on India's organic waste markets page (`/places/india/organic-waste/markets.html#market-test`) for a wholesale
market manager, a worker cooperative, a municipal commissioner or a processor deciding whether separately collected food waste can sustain
paid work, attract a repeat buyer and plausibly reduce methane. It is a section of the existing page, not a separate site.

## Files

| File | Role |
|---|---|
| `research/themes/india/organic-waste/market-test.yml` | The record: illustrative lead, short answer, the three-track sequence (material, cash, responsibility), findings with claim, basis, scope, limit and next question, three routes, worker design choices, calculator spec, methane and air steps, field sheet, link texts |
| `research/analysis/market_test.py` | Loader and the break-even formula used for the static worked example |
| `site/templates/_market_test.html` | The include rendered on the markets page |
| `site/static/js/market-test.js` | Optional calculator (progressive enhancement; no network, no storage) |
| `tools/check_market_test.py` | Validator and fault-injection self-test (in `tools/check_all.py`) |

Evidence: claims C324-C336, C425-C432 and C434-C446 (sources S217-S224, S286-S294, S210 for the 2026 rules), review events RV0106-RV0110.
C434-C446 (OW-02) carry automated `passage_found` states; no review event was needed.
Bangladesh's Faridpur record (C433, a narrower reading of the CSE page S198) appears only under "Regional contrast". G25 (Dhaka landfill methane) is not used.

## Rules the checker enforces

- Every finding names its claims, basis, scope, what it shows, its limit and the next useful question.
- A claim that states capacity, expected output or a planned purchase sits only under the basis "forecast", and that finding never describes performance.
- No finding, route or demand note presents a sale, an avoided purchase or a planned purchase as a repeat paid sale.
- The calculator warns when labour is zero; no text calls a route profitable or viable.
- With an unknown methane baseline, the methane and air text carry no emission quantity.
- Two findings resting on the same outlet for the same place declare `same_outlet_as`.
- Withdrawn claims and claims without a located passage cannot be cited.
- The Python formula and the browser script reproduce the same test vectors (T=100, a=0.9, y=0.2, p=4000, f=1000, L=80000, O=65000:
  u=1 gives 90 t accepted, 18 t sold, a surplus of ₹17,000 and a break-even fee of ₹811.11; u=0.5 gives 9 t sold, a deficit of ₹19,000 and ₹1,211.11).
- The built page keeps the anchor, the illustrative label, the static worked example, the entry and return links, the script on one page only,
  and a Markdown mirror without calculator controls.

## The renewal decision (OW-02)

The same section now asks what decides a renewal when a plant stops or a buyer takes half. All of it is in `market-test.yml`:

| Key | Shows |
|---|---|
| `overview_entry` | A short entry on the Places page (`places/index.html`), one choice from the home page |
| `renewal` | The question at the top of the section, with links to the parts below |
| `trace`, `trace_records`, `trace_contrast` | Bowenpally date by date: event date and publication date apart, the basis and what each row cannot show; the records that would change the decision; Indore as a labelled comparison |
| `stress` | The fictional stress test: where the 100 tonnes go, the operator's month, the ₹36,000 difference, an optional first-mile breakdown inside existing costs, and cash on payday with a delayed payment |
| `failures`, `renewal_terms`, `second_city` | Five failure states with responsibility, payment, record, contest and conditions for renewal, each marked proposed, rule text or reported |
| `buyer_steps`, `grant_question` | Eight steps from a first sale to a second paid order, with who carries the risk |
| `worker_rows`, `worker_gender`, `worker_grievance` | What to compare for workers and what a representative can check; no outcomes |
| `methane_trace`, `methane_separate`, `map_links` | Seven things to trace for one service, no number without a baseline, and map links with a caution |

The field sheet's fourth question has two labelled alternatives, sale and on-site use (correction CR020). The loader
(`market_test.stress`, `first_mile`, `cash_day`, `trace_sources`) computes every figure the page shows; nothing is typed into the template.

Additional checker rules (in `--self-test`, 21 more injected faults): metering offered as proof of payment, avoided expense merged with
cash, absence worded as "not public", transformed tonnes counted as emissions, first-mile double counting, an invoice counted as cash, the
delayed-payment shortfall lost, a wage cut called an efficiency gain, continuous operation or a cause inferred in the trace, an outlet reused
without saying so, a proposed term written as law, a missing failure state, rule text without a legal-text claim, a methane number with no
baseline, map links implying local health, a missing map edge, a worker outcome stated, the grant question merged, and a missing Places entry.

## Rolling back one part

Each key in `research/themes/india/organic-waste/edition.yml` can be removed on its own; the evidence records stay.

| Remove | Effect |
|---|---|
| `market_test_calculator` | The script and controls go; the formula and the static worked example stay |
| `market_test_links` | The entry link on the overview and the return links on cases, people and measurement go |
| `market_test` | The whole section and its JSON download go (remove the two keys above too) |
| any OW-02 key in `market-test.yml` | That part goes; the template skips a missing key. Removing `overview_entry` removes the Places entry |

## Adding a finding

Append the claim and source through the usual process (`docs/three-audiences-maintenance.md`), record the passage review with
`tools/review_events.py`, then add the finding to the YAML with its basis and limit. Run `python3 tools/check_market_test.py`.
