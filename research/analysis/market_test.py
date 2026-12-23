"""Market test record for a thematic edition (first use: India organic waste, markets page #market-test).

Loads research/themes/<country>/<theme>/<market_test file> and computes the illustrative break-even calculation that the page shows
as a static worked example. The same formula is implemented in site/static/js/market-test.js; tools/check_market_test.py checks
both against the synthetic test vectors so the two cannot drift.

Formula (all quantities for one operating month):
  accepted A = T * a          rejected = T - A
  saleable   = A * y          sold S = saleable * u          unsold = saleable - S
  product receipts = S * p    service fees = A * f
  operating balance = A * f + S * p - L - O
  break-even service fee = max(0, L + O - S * p) / A, undefined when A == 0
"""
import math, os
import yaml

FIELDS = ["T", "a", "y", "u", "p", "f", "L", "O"]
FRACTIONS = {"a", "y", "u"}


def validate(v):
    """Return a list of plain-language problems; empty when the inputs can be calculated."""
    errs = []
    for k in FIELDS:
        x = v.get(k)
        if x is None or x == "":
            errs.append(f"{k} is missing: a blank stays unknown, so no result is shown")
            continue
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
            errs.append(f"{k} is not a finite number")
            continue
        if x < 0:
            errs.append(f"{k} is negative")
        if k in FRACTIONS and x > 1:
            errs.append(f"{k} is a fraction and cannot be above 1")
    return errs


def compute(v):
    errs = validate(v)
    if errs:
        return {"ok": False, "errors": errs}
    T, a, y, u, p, f, L, O = (float(v[k]) for k in FIELDS)
    A = T * a
    saleable = A * y
    S = saleable * u
    prod = S * p
    fees = A * f
    bal = fees + prod - L - O
    be = (max(0.0, L + O - prod) / A) if A > 0 else None
    notes = []
    if A == 0:
        notes.append("No waste is accepted, so a fee per accepted tonne is undefined.")
    if L == 0:
        notes.append("Labour is zero. Check for unpaid work before reading the balance.")
    if A > 0:
        notes.append("Receipts fall short of the listed costs. Who covers the difference?" if bal < 0 else
                     "Receipts exactly cover the listed costs." if bal == 0 else
                     "Receipts exceed the listed operating costs. Check unpaid time, late payment and financing before deciding.")
    return {"ok": True, "accepted": A, "rejected": T - A, "saleable": saleable, "sold": S, "unsold": saleable - S,
            "product_receipts": prod, "service_fees": fees, "balance": bal, "break_even_fee": be, "notes": notes}


def first_mile(fm, T, A, L, O):
    """First-mile costs inside labour and other costs (nothing added). Per accepted tonne is undefined when nothing is accepted."""
    hours = fm["crew_hours_route"] + fm["crew_hours_sorting"]
    crew = hours * fm["crew_rate"]
    rejects = fm["reject_trips"] * fm["reject_trip_cost"]
    in_other = fm["vehicle_fuel"] + rejects + fm["safe_handling"]
    total = crew + in_other
    return {"hours": hours, "crew": crew, "crew_share_of_labour": crew <= L, "rest_of_labour": L - crew,
            "vehicle_fuel": fm["vehicle_fuel"], "rejects": rejects, "safe_handling": fm["safe_handling"],
            "rest_of_other": O - in_other, "fits": crew <= L and in_other <= O, "total": total,
            "per_collected": total / T if T > 0 else None, "per_accepted": total / A if A > 0 else None}


def cash_day(cs):
    """Cash available on payday under one delayed-payment scenario. Receipts are kept apart from invoiced revenue."""
    bal, rows = cs["opening"], []
    for date, what, kind, amt in cs["events"]:
        bal += amt if kind == "receipt" else -amt
        rows.append({"date": date, "what": what, "kind": kind, "amount": amt, "balance": bal})
    receipts = sum(a for _, _, k, a in cs["events"] if k == "receipt")
    return {"rows": rows, "available": bal, "wages": cs["wages"], "shortfall": max(0, cs["wages"] - bal),
            "receipts": receipts, "invoiced_unpaid": cs["invoice_amount"]}


def stress(mt):
    """The fictional stress test: mass reconciliation, balances, the difference between the two cases, first mile and cash."""
    c = mt["calculator"]
    a, b = mt["_example_a"], mt["_example_b"]
    ra, rb = mt["_result_a"], mt["_result_b"]
    s = mt["stress"]
    mass = {"collected": a["T"], "accepted": ra["accepted"], "rejected": ra["rejected"], "saleable": ra["saleable"],
            "transformed": ra["accepted"] - ra["saleable"], "paid_a": ra["sold"], "paid_b": rb["sold"], "unsold_b": rb["unsold"]}
    recon = {"fees": ra["service_fees"], "prod_a": ra["product_receipts"], "prod_b": rb["product_receipts"], "L": a["L"], "O": a["O"],
             "costs": a["L"] + a["O"], "bal_a": ra["balance"], "bal_b": rb["balance"], "diff": ra["balance"] - rb["balance"],
             "be_a": ra["break_even_fee"], "be_b": rb["break_even_fee"]}
    fm = first_mile(s["first_mile"], a["T"], ra["accepted"], a["L"], a["O"])
    fm_zero = first_mile(s["first_mile"], a["T"], 0, a["L"], a["O"])
    cash = cash_day(s["cash"])
    return {"mass": mass, "recon": recon, "fm": fm, "fm_zero": fm_zero, "cash": cash}


def human_date(iso):
    """2025-05-19 -> 19 May 2025; anything else is returned unchanged."""
    import datetime
    try:
        d = datetime.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso
    return f"{d.day} {d.strftime('%B')} {d.year}"


def trace_sources(mt, data_dir):
    """Publication date and publisher for each claim in the dated trace, from the source register."""
    import csv
    claims = {r["claim_id"]: r for r in csv.DictReader(open(os.path.join(data_dir, "claims.csv"), encoding="utf-8"))}
    sources = {r["source_id"]: r for r in csv.DictReader(open(os.path.join(data_dir, "sources.csv"), encoding="utf-8"))}
    out = []
    for row in mt.get("trace", []):
        pubs = []
        for cid in row.get("claim_ids", []):
            for sid in claims.get(cid, {}).get("source_ids", "").split(";"):
                s = sources.get(sid)
                if s and not any(x[0] == sid for x in pubs):
                    pubs.append((sid, s["publisher"], s["pub_date"], human_date(s["pub_date"])))
        out.append(pubs)
    return out


def load(ed_dir, name):
    p = os.path.join(ed_dir, name)
    mt = yaml.safe_load(open(p, encoding="utf-8"))
    c = mt["calculator"]
    a_vals = dict(c["example_a"])
    b_vals = dict(a_vals, **c["example_b_change"])
    mt["_example_a"], mt["_example_b"] = a_vals, b_vals
    mt["_result_a"], mt["_result_b"] = compute(a_vals), compute(b_vals)
    if mt.get("stress"):
        mt["_stress"] = stress(mt)
    if mt.get("trace"):
        mt["_trace_pubs"] = trace_sources(mt, os.path.join(ed_dir, "..", "..", "..", "data"))
    return mt


def rupees(x):
    """Indian digit grouping, two decimals only when needed (17,000; 1,211.11)."""
    if x is None:
        return "undefined"
    neg = x < 0
    x = abs(round(x, 2))
    whole, frac = int(x), round(x - int(x), 2)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:]); head = head[:-2]
        if head: groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    if frac:
        s += f"{frac:.2f}"[1:]
    return ("minus " if neg else "") + "₹" + s


def qty(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def load_stress_from(mt):
    """Recompute the stress test from a raw record (used by the checker on edited copies)."""
    m = dict(mt)
    c = m["calculator"]
    a_vals = dict(c["example_a"]); b_vals = dict(a_vals, **c["example_b_change"])
    m["_example_a"], m["_example_b"] = a_vals, b_vals
    m["_result_a"], m["_result_b"] = compute(a_vals), compute(b_vals)
    return stress(m)
