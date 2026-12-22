# Country x theme sections ("thematic editions"): organic waste and the five source sectors for Bangladesh, India, Nepal and Indonesia.
# Executed by site/build.py after build_boc.py and before build_map.py. Canonical data: research/themes/themes.yml and
# research/themes/<country>/<theme>/ (edition.yml, value-chain.csv, barriers.csv, measurement.csv, cases.csv); prose in
# research/site-content/themes/<country>/<theme>/*.md. Every fact cites a claim; ratings use the four labels and come from the CSVs;
# interventions keep their ratings from interventions.csv. Pages: /places/<country>/<theme>/ plus a country index and a
# country-by-theme overview at /places/sources-by-country.html.
sys.path.insert(0, os.path.join(RES, "analysis"))
import market_test as MT
env.globals.update(fmt_r=MT.rupees, fmt_q=MT.qty)
def th_load(ed, n): return list(csv.DictReader(open(os.path.join(ed["_dir"], n), encoding="utf-8")))
TH_PAGES_C = home_c + [("Places", "places/index.html")]
for ed in THEMES:
    ed["_chain"] = sorted(th_load(ed, "value-chain.csv"), key=lambda r: int(r["order"]))
    ed["_barriers"], ed["_measures"], ed["_cases"] = th_load(ed, "barriers.csv"), th_load(ed, "measurement.csv"), th_load(ed, "cases.csv")
    ed["_ints"] = [I_BY[i] for i in dict.fromkeys(x for b in ed["_barriers"] for x in b["intervention_ids"].split(";") if x in I_BY)]
    ed["_gaps"] = [GAP_BY[g] for g in ed.get("gaps", []) if g in GAP_BY]
    ed["_mt"] = None
    if ed.get("market_test"):   # optional market test record (OW-01); see research/analysis/market_test.py and site/templates/_market_test.html
        ed["_mt"] = MT.load(ed["_dir"], ed["market_test"])
        open(os.path.join(DIST, "downloads", "data", f"themes-{ed['country']}-{ed['theme']}-market-test.json"), "w", encoding="utf-8").write(
            json.dumps({k: v for k, v in ed["_mt"].items() if not k.startswith("_") and k != "return_links"} | {"note": "Static record. Calculator values are invented and describe no named place; no reader input is stored or exported."}, ensure_ascii=False, indent=1))
    base = f"places/{ed['country']}/{ed['theme']}/"
    ed["_base"] = base
    for f in ["value-chain.csv", "barriers.csv", "measurement.csv", "cases.csv"]:
        txt = safe_csv_text(open(os.path.join(ed["_dir"], f), encoding="utf-8").read())
        open(os.path.join(DIST, "downloads", "data", f"themes-{ed['country']}-{ed['theme']}-{f}"), "w", encoding="utf-8").write(txt)
    country_lbl = TH_REG["countries"][ed["country"]]
    crumbs_base = TH_PAGES_C + [(country_lbl, TH_DOSSIER[ed["country"]])]
    for slug_, label_ in ed["_nav"]:
        fm_, body_ = front(os.path.join(ed["_prose"], slug_ + ".md"))
        crumbs_ = crumbs_base if slug_ == "index" else crumbs_base + [(ed["_theme"]["short"], base + "index.html")]
        render(base + slug_ + ".html", "theme_page.html", fm_["title"], fm_["summary"], "places", crumbs_, fm=fm_, kind=slug_, ed=ed,
               body_html=md(body_, "../" * (base + slug_).count("/"), 0))
    if ed.get("redirect_from"):   # earlier address of this section: a short page that points to the new one, so old links keep working
        for slug_, label_ in ed["_nav"]:
            old = f"{ed['redirect_from']}/{slug_}.html"; rel_ = "../" * old.count("/")
            render(old, "simple.html", f"Moved: {label_}", f"This page has moved to {base}{slug_}.html.", "places", crumbs_base,
                   body_html=f'<p class="simple-answer">This page has moved. The {ed["_theme"]["short"].lower()} section for {country_lbl} now lives at '
                             f'<a href="{rel_}{base}{slug_}.html">{html.escape(label_)}</a>.</p>')
for c, lbl in TH_REG["countries"].items():
    eds = TH_BY_COUNTRY[c]
    if not eds: continue
    render(f"places/{c}/index.html", "theme_country.html", f"{lbl}: where the air pollution comes from",
           f"Source-by-source sections for {lbl}: what each source is, why it persists, what has been tried, who is exposed and how change would be measured.",
           "places", TH_PAGES_C + [(lbl, TH_DOSSIER[c])], country=c, country_lbl=lbl, eds=eds, reg=TH_REG)
render("places/sources-by-country.html", "theme_matrix.html", "Where the air pollution comes from, country by country",
       "Sections on each major source of air pollution, for Bangladesh, India, Nepal and Indonesia: what is covered, how strong the evidence is, and what is not yet covered.",
       "places", TH_PAGES_C, reg=TH_REG, by_country=TH_BY_COUNTRY, eds_by={(e["country"], e["theme"]): e for e in THEMES})
