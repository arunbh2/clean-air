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

Evidence: claims C324-C336 and C425-C432 (sources S217-S224, S286-S290, S210 for the 2026 rules), review events RV0106-RV0110.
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

## Rolling back one part

Each key in `research/themes/india/organic-waste/edition.yml` can be removed on its own; the evidence records stay.

| Remove | Effect |
|---|---|
| `market_test_calculator` | The script and controls go; the formula and the static worked example stay |
| `market_test_links` | The entry link on the overview and the return links on cases, people and measurement go |
| `market_test` | The whole section and its JSON download go (remove the two keys above too) |

## Adding a finding

Append the claim and source through the usual process (`docs/three-audiences-maintenance.md`), record the passage review with
`tools/review_events.py`, then add the finding to the YAML with its basis and limit. Run `python3 tools/check_market_test.py`.
