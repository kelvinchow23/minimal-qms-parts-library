"""Write a costed BOM (one row per part, costs in CAD) from a product BOM.

Usage:
    python tools/bom_cost.py BOM.csv TOP_PN UNITS [--repo PRODUCT_REPO] [--out FILE.csv]
                             [--public] [--max-age DAYS]

--public   for anything that will be published (a public product repo, a release, a README):
           private prices (private-library price rows and private parts) are left out and the
           part is listed as "on request"; the total says how many parts are on request.
--max-age  exit with an error if any price used is older than DAYS (e.g. --max-age 30 at
           release, after refreshing prices), so a published total is current.

The summary line states the cost per unit and the date of the oldest price used, e.g.
"BOM cost: 412.30 CAD per unit, prices as of 2026-11-20 (1 part on request)".

The BOM is expanded from TOP_PN exactly as requisition.py does (a part with a supplier is
one line, even if it has its own BOM; assemblies without a supplier are expanded; parts made
in-house are listed with no cost). Costs are per piece, so packs do not affect them: 12
screws cost 12 x the unit price (pack_price / pack_qty), whatever the pack size. A part used as
required (BOM quantity A/R, or library pack_qty A/R: threadlocker, glue, tape) costs 0: a bit of
glue is not counted in the BOM cost.

Output columns (one value per cell, so it pastes cleanly into a spreadsheet):
  PN, Description, Qty per unit, Qty, Supplier, Supplier PN, Unit cost, Currency,
  Unit cost (CAD), Extended (CAD), Price date, Link
followed by a TOTAL row in CAD. Foreign currencies are converted with rates.csv
(currency, cad_per_unit, rate_date). Warnings are printed for missing prices, prices older
than 90 days, and missing or old exchange rates. The output defaults to
<TOP_PN>_x<UNITS>_cost_<YYYY-MM-DD>.csv in the current folder.
"""
import csv
import os
import sys
from collections import defaultdict
from datetime import date

from lib import ROOT, load_parts, product_repo_of, load_product_parts, parts_by_pn, price_on_request, read_bom, read_csv
from requisition import STALE_DAYS, expand

RATES = os.path.join(ROOT, "rates.csv")
RATE_STALE_DAYS = 30
COLUMNS = ["PN", "Description", "Qty per unit", "Qty", "Supplier", "Supplier PN", "Unit cost",
           "Currency", "Unit cost (CAD)", "Extended (CAD)", "Price date", "Link"]


def num(v, places):
    return f"{v:.{places}f}".rstrip("0").rstrip(".") if v is not None else ""


def main(argv):
    pos, opts = [], {"repo": None, "out": None, "public": False, "max-age": None}
    it = iter(argv[1:])
    for a in it:
        if a in ("--repo", "--out", "--max-age"):
            opts[a[2:]] = next(it)
        elif a == "--public":
            opts["public"] = True
        else:
            pos.append(a)
    if len(pos) != 3:
        print(__doc__)
        return 1
    bom_path, top, units = pos[0], pos[1], int(pos[2])
    repo = opts["repo"] or product_repo_of(bom_path)
    parts = parts_by_pn(load_parts() + load_product_parts(repo))
    bom = defaultdict(list)
    for parent, lines in read_bom(bom_path).items():
        bom[parent].extend(lines)

    need, made, as_required = defaultdict(float), defaultdict(float), set()
    top_part = parts.get(top)
    if top_part and top_part.get("supplier"):
        need[top] = units
    else:
        expand(bom, parts, top, units, need, made, as_required=as_required)

    rates = {r["currency"]: r for r in read_csv(RATES)}
    today, warnings, rows, total, priced = date.today(), [], [], 0.0, True
    on_request, oldest, too_old = 0, None, []
    max_age = int(opts["max-age"]) if opts["max-age"] else None
    for pn in sorted(set(need) | set(made)):
        p, qty = parts[pn], need.get(pn) or made.get(pn)
        cur, price = p.get("currency", ""), p.get("unit_price", "")
        if pn in as_required or p.get("as_required") == "yes":
            price = "0"   # used as required: not counted in the BOM cost
        unit = cad_unit = ext = None
        private = p.get("price_private") == "yes" or p.get("library") == "private"
        if pn in made:
            note = "made in-house"
        elif (opts["public"] and private) or (price_on_request(p) and not price):
            on_request += 1
            price = ""
        elif not price:
            warnings.append(f"{pn}: no price")
            priced = False
        else:
            unit = float(price)
            if p.get("price_date"):
                age = (today - date.fromisoformat(p["price_date"])).days
                if age > STALE_DAYS:
                    warnings.append(f"{pn}: price is {age} days old ({p['price_date']})")
                if max_age is not None and age > max_age:
                    too_old.append(f"{pn} ({p['price_date']})")
                oldest = min(oldest, p["price_date"]) if oldest else p["price_date"]
            rate = rates.get(cur)
            if not rate:
                warnings.append(f"{pn}: no CAD rate for currency {cur!r} in rates.csv")
                priced = False
            else:
                cad_unit = unit * float(rate["cad_per_unit"])
                ext = cad_unit * qty
                total += ext
        rows.append({
            "PN": pn, "Description": p.get("description", ""),
            "Qty per unit": num(qty / units, 4), "Qty": num(qty, 4),
            "Supplier": p.get("supplier", "") if pn not in made else "(made in-house)",
            "Supplier PN": p.get("supplier_pn") or p.get("manufacturer_pn", ""),
            "Unit cost": num(unit, 6) if unit is not None else ("on request" if price == "" and pn not in made and (opts["public"] and private or price_on_request(p)) else ""),
            "Currency": cur if unit is not None else "",
            "Unit cost (CAD)": num(cad_unit, 4), "Extended (CAD)": num(ext, 2),
            "Price date": p.get("price_date", "") if unit is not None else "",
            "Link": p.get("link", ""),
        })
    for cur, r in sorted(rates.items()):
        if cur != "CAD" and r.get("rate_date") and any(x["Currency"] == cur for x in rows):
            age = (today - date.fromisoformat(r["rate_date"])).days
            if age > RATE_STALE_DAYS:
                warnings.append(f"rates.csv: {cur} rate is {age} days old ({r['rate_date']})")

    out = opts["out"] or f"{top}_x{units}_cost_{today.isoformat()}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        extra = f", plus {on_request} part{'s' if on_request != 1 else ''} on request" if on_request else ""
        w.writerow({"PN": "TOTAL", "Description": f"{top} x {units}{extra}" + ("" if priced else " (incomplete: see warnings)"),
                    "Currency": "CAD", "Extended (CAD)": f"{total:.2f}", "Price date": oldest or ""})
    print(f"wrote {out} ({len(rows)} parts, total {total:.2f} CAD for {units} x {top})")
    req = f" ({on_request} part{'s' if on_request != 1 else ''} on request)" if on_request else ""
    print(f"BOM cost: {total / units:.2f} CAD per unit, prices as of {oldest or 'n/a'}{req}"
          + ("" if priced else "; incomplete, see warnings"))
    for wmsg in warnings:
        print(f"warning: {wmsg}")
    if too_old:
        print(f"error: prices older than {max_age} days: {', '.join(too_old)}; refresh them first")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
