# Organic waste, methane and the air: Bangladesh (thematic edition). Executed by site/build.py after build_boc.py and before
# build_map.py. Canonical data: research/organic-waste/*.csv and edition.yml; prose in research/site-content/organic-waste/*.md.
# Every fact cites a claim; ratings use the four labels and come from the CSVs; interventions keep their ratings from interventions.csv.
OWD = os.path.join(RES, "organic-waste")
def ow_load(n): return list(csv.DictReader(open(os.path.join(OWD, n), encoding="utf-8")))
OW_CHAIN = sorted(ow_load("value-chain.csv"), key=lambda r: int(r["order"]))
OW_BARRIERS, OW_MEASURES, OW_CASES = ow_load("barriers.csv"), ow_load("measurement.csv"), ow_load("cases.csv")
OW_INTS = [I_BY[i] for i in dict.fromkeys(x for b in OW_BARRIERS for x in b["intervention_ids"].split(";") if x in I_BY)]
OW_GAPS = [g for g in gaps if g["gap_id"] in ("G21", "G22", "G23", "G24", "G25", "G26")]
for f in ["value-chain.csv", "barriers.csv", "measurement.csv", "cases.csv"]:
    open(os.path.join(DIST, "downloads", "data", "organic-waste-" + f), "w", encoding="utf-8").write(
        safe_csv_text(open(os.path.join(OWD, f), encoding="utf-8").read()))
OW_NAV = [("index", "Overview"), ("value-chain", "Where it goes"), ("markets", "Why markets stall"), ("cases", "What has been tried"),
          ("people", "Who does the work"), ("measurement", "How change is measured"), ("method", "Method and edition")]
ow_c = home_c + [("Places", "places/index.html"), ("Bangladesh", "places/bangladesh.html")]
for slug_, label_ in OW_NAV:
    fm_, body_ = site_md(os.path.join("organic-waste", slug_ + ".md"))
    crumbs_ = ow_c if slug_ == "index" else ow_c + [("Organic waste", "places/organic-waste/index.html")]
    render(f"places/organic-waste/{slug_}.html", "ow_page.html", fm_["title"], fm_["summary"], "places", crumbs_, fm=fm_, kind=slug_,
           body_html=md(body_, "../../", 0), ow_nav=OW_NAV, chain=OW_CHAIN, barriers=OW_BARRIERS, measures=OW_MEASURES, cases=OW_CASES,
           ow_ints=OW_INTS, ow_gaps=OW_GAPS)
