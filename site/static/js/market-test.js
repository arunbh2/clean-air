/* Market test calculator (India organic waste, markets page #market-test). Progressive enhancement: the static worked example
   and formula stay readable without this script. No network, no storage, no tracking; inputs never leave the page.
   Same formula as research/analysis/market_test.py (checked against the same test vectors by tools/check_market_test.py). */
(function () {
  "use strict";
  var FIELDS = ["T", "a", "y", "u", "p", "f", "L", "O"], FRAC = { a: 1, y: 1, u: 1 };
  var EXAMPLE = { T: 100, a: 0.9, y: 0.2, u: 1, p: 4000, f: 1000, L: 80000, O: 65000 };

  function validate(v) {
    var errs = [];
    FIELDS.forEach(function (k) {
      var x = v[k];
      if (x === null || x === undefined || x === "") { errs.push(k + " is missing: a blank stays unknown, so no result is shown"); return; }
      if (typeof x !== "number" || !isFinite(x)) { errs.push(k + " is not a finite number"); return; }
      if (x < 0) errs.push(k + " is negative");
      if (FRAC[k] && x > 1) errs.push(k + " is a fraction and cannot be above 1");
    });
    return errs;
  }

  function compute(v) {
    var errs = validate(v);
    if (errs.length) return { ok: false, errors: errs };
    var A = v.T * v.a, saleable = A * v.y, S = saleable * v.u, prod = S * v.p, fees = A * v.f;
    var bal = fees + prod - v.L - v.O, be = A > 0 ? Math.max(0, v.L + v.O - prod) / A : null, notes = [];
    if (A === 0) notes.push("No waste is accepted, so a fee per accepted tonne is undefined.");
    if (v.L === 0) notes.push("Labour is zero. Check for unpaid work before reading the balance.");
    if (A > 0) notes.push(bal < 0 ? "Receipts fall short of the listed costs. Who covers the difference?" :
      bal === 0 ? "Receipts exactly cover the listed costs." :
      "Receipts exceed the listed operating costs. Check unpaid time, late payment and financing before deciding.");
    return { ok: true, accepted: A, rejected: v.T - A, saleable: saleable, sold: S, unsold: saleable - S,
      product_receipts: prod, service_fees: fees, balance: bal, break_even_fee: be, notes: notes };
  }

  function rupees(x) {
    if (x === null) return "undefined";
    return (x < 0 ? "minus " : "") + "\u20B9" + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(Math.abs(Math.round(x * 100) / 100));
  }
  function qty(x) { return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(x); }

  if (typeof module !== "undefined" && module.exports) { module.exports = { compute: compute, rupees: rupees }; return; }

  var box = document.getElementById("mt-calc");
  if (!box) return;
  var inputs = {}, out = box.querySelector("[data-out]");
  Array.prototype.forEach.call(box.querySelectorAll("input[data-k]"), function (el) { inputs[el.getAttribute("data-k")] = el; });

  function read() {
    var v = {};
    FIELDS.forEach(function (k) {
      var el = inputs[k], s = el.value.trim();
      v[k] = el.validity && el.validity.badInput ? NaN : (s === "" ? null : Number(s));   // typed but unreadable: not finite, not missing
    });
    return v;
  }
  function row(dl, term, value) {
    var dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = term; dd.textContent = value; dl.appendChild(dt); dl.appendChild(dd);
  }
  function render() {
    var r = compute(read());
    out.textContent = "";
    FIELDS.forEach(function (k) { inputs[k].removeAttribute("aria-invalid"); });
    if (!r.ok) {
      var p = document.createElement("p"); p.textContent = "No result yet. ";
      var ul = document.createElement("ul");
      r.errors.forEach(function (e) {
        var k = e.split(" ")[0], li = document.createElement("li");
        if (inputs[k]) inputs[k].setAttribute("aria-invalid", "true");
        li.textContent = (inputs[k] ? inputs[k].parentNode.firstChild.textContent.trim() : k) + ": " + e.slice(k.length + 1);
        ul.appendChild(li);
      });
      out.appendChild(p); out.appendChild(ul); return;
    }
    var dl = document.createElement("dl"); dl.className = "mt-dl";
    row(dl, "Accepted", qty(r.accepted) + " t");
    row(dl, "Rejected, earning nothing", qty(r.rejected) + " t");
    row(dl, "Sold and paid for", qty(r.sold) + " t");
    row(dl, "Unsold stock, no cash value assumed", qty(r.unsold) + " t");
    row(dl, "Operating balance", (r.balance >= 0 ? "Surplus " : "Deficit ") + rupees(Math.abs(r.balance)));
    row(dl, "Break-even fee per accepted tonne", rupees(r.break_even_fee));
    out.appendChild(dl);
    r.notes.forEach(function (n) { var p = document.createElement("p"); p.textContent = n; out.appendChild(p); });
  }
  function fill(v) { FIELDS.forEach(function (k) { inputs[k].value = v && v[k] !== undefined ? v[k] : ""; }); render(); }

  FIELDS.forEach(function (k) { inputs[k].addEventListener("input", render); });
  box.addEventListener("click", function (e) {
    var act = e.target && e.target.getAttribute && e.target.getAttribute("data-act");
    if (act === "example") fill(EXAMPLE);
    else if (act === "half") { if (inputs.u.value === "" && inputs.T.value === "") fill(EXAMPLE); inputs.u.value = 0.5; render(); }
    else if (act === "clear") { fill(null); inputs.T.focus(); }
  });
  box.hidden = false;
  fill(EXAMPLE);

  var pr = document.querySelector("#mt-field-sheet [data-print]");
  if (pr && window.print) {
    pr.hidden = false;
    pr.addEventListener("click", function () {
      document.documentElement.classList.add("mt-print-sheet");
      window.print();
    });
    window.addEventListener("afterprint", function () { document.documentElement.classList.remove("mt-print-sheet"); });
  }
})();
