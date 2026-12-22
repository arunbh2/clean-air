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


def load(ed_dir, name):
    p = os.path.join(ed_dir, name)
    mt = yaml.safe_load(open(p, encoding="utf-8"))
    c = mt["calculator"]
    a_vals = dict(c["example_a"])
    b_vals = dict(a_vals, **c["example_b_change"])
    mt["_example_a"], mt["_example_b"] = a_vals, b_vals
    mt["_result_a"], mt["_result_b"] = compute(a_vals), compute(b_vals)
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
