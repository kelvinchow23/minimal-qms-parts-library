"""Generate purchasing-upload CSVs (one per supplier) from a product BOM.

Usage:
    python tools/requisition.py BOM.csv TOP_PN QTY [--repo PRODUCT_REPO] [--out DIR]
                                [--stock STOCK.csv] [--plan PLAN.csv] [--sheet SHEET.md]
                                [--build B00n] [--extra EXTRA.csv] [--cart-link SUPPLIER=URL ...]
                                [--skip-class CLASS]

BOM.csv is a product repo's BOM: a build document's bom.csv (02_design/<assembly>/bom.csv) or an
older master bom.csv (parent_pn, parent_rev, pn, qty, ...). Parts are looked
up in this library (OTS, parts/CCC.csv) and in the product repo's 03_build_package/parts.csv (custom). The
product repo defaults to the folder that holds the BOM's 02_design/ (found from the BOM's path). The BOM is expanded from TOP_PN,
multiplying quantities through sub-assemblies:
  - a PN with a supplier is ordered as one item (even if it has a BOM, e.g. a PCB ordered
    already assembled);
  - a PN without a supplier that is a parent in the BOM is expanded;
  - a custom part with a make method and no supplier (e.g. printed in-house) is listed
    as made in-house and not ordered;
  - anything else is an error.

A BOM quantity of A/R (as required: threadlocker, glue, cable ties) needs one pack for the whole
build, whatever the number of units; any stock on hand covers it.

STOCK.csv (optional) has columns pn, qty_on_hand (pieces); stock is subtracted.
The parts plan, one line per part (needed, on hand, to order, and where it comes from: order,
stock or made in house), is always printed for the human to review; --plan PLAN.csv also
writes it, e.g. to the product repo's builds/B00n/parts_plan.csv.
--sheet SHEET.md writes the order sheet: the document a person reviews before any req is sent.
It lists how many purchase reqs are needed (one per supplier), each req's lines, quantities,
prices and totals (also in CAD, from rates.csv), the parts taken from stock (with what each
must match: the MPN or its alternates, or to spec with its check) and the parts made in house, and a short checklist. Each req section
names its upload file, which is what the organization's purchase-req tool reads.
--build B00n names the build in the sheet's title.
EXTRA.csv (optional) adds lines that are not for this build, to the same supplier reqs: other
projects, side projects, stock. Columns: pn, qty, for (what it is for, e.g. "inventory" or
"PRX build B002"). A part in this library needs only those. A one-off part that is not in the
library leaves pn blank and gives description, supplier, supplier_pn, unit_price, pack_qty,
currency and link. Extras are ordered as listed (stock is not subtracted); the order sheet
shows a For column and a subtotal per purpose.
Parts sold in packs (pack_qty > 1) are ordered in whole packs: 12 screws from a pack of 100
is 1 item.
--cart-link SUPPLIER=URL puts one cart link on every row for that supplier.

Output: DIR/<supplier>-<YYYY-MM-DD>.csv with exactly the purchasing template's columns:
  Item Name, Prod No, # of Items, Price (Before Tax - Original Currency), Item Link, Notes
Notes says what each line is for and its internal PN, e.g. "LSN-A-0001 build B001 |
ECM-0001" (the Notes field of the purchase line, for the requester's own tracing).
Prod No is the supplier part number, or the MPN if none. # of Items counts packs, and
Price is the price of one item (the library's pack_price; for a one-off, unit_price x pack_qty); Item Name ends ", pack of N" for
packs. price_date is not included. A warning is printed for missing prices and
prices older than 90 days.
"""
import csv
import math
import os
import re
import sys
from collections import defaultdict
from datetime import date

from lib import is_as_required, is_obsolete, load_parts, product_repo_of, price_on_request, load_product_parts, parts_by_pn, read_bom, read_csv

HEADER = ["Item Name", "Prod No", "# of Items", "Price (Before Tax - Original Currency)", "Item Link", "Notes"]
STALE_DAYS = 90


def parse_args(argv):
    pos, opts, cart = [], {"out": ".", "stock": None, "plan": None, "sheet": None, "build": "", "extra": None,
                           "skip": set(), "repo": None}, {}
    it = iter(argv[1:])
    for a in it:
        if a == "--out":
            opts["out"] = next(it)
        elif a == "--repo":
            opts["repo"] = next(it)
        elif a == "--stock":
            opts["stock"] = next(it)
        elif a == "--plan":
            opts["plan"] = next(it)
        elif a == "--sheet":
            opts["sheet"] = next(it)
        elif a == "--build":
            opts["build"] = next(it)
        elif a == "--extra":
            opts["extra"] = next(it)
        elif a == "--cart-link":
            k, v = next(it).split("=", 1)
            cart[k] = v
        elif a == "--skip-class":
            opts["skip"].add(next(it).upper())
        else:
            pos.append(a)
    return pos, opts, cart


def pack_price_of(p, pack):
    """Price of one orderable item: the library's pack_price, or for a one-off line
    unit_price x pack_qty; "" when not known."""
    if p.get("pack_price"):
        return p["pack_price"]
    if p.get("unit_price"):
        return f"{float(p['unit_price']) * pack:.4f}".rstrip("0").rstrip(".")
    return ""


def expand(bom, parts, top, qty, need, made, path=(), as_required=None):
    """Add the pieces each part needs for qty of top to need (made: parts made in house). A line
    with the quantity A/R needs one pack for the whole build; its PN is added to as_required."""
    if top in path:
        raise SystemExit(f"error: BOM loop at {' > '.join(path + (top,))}")
    children = bom.get(top)
    if not children:
        raise SystemExit(f"error: {top} has no supplier and no BOM lines")
    for line in children:
        pn = line["pn"]
        p = parts.get(pn)
        if p is None:
            raise SystemExit(f"error: {pn} (in {top}) is not in the library or the product's parts.csv")
        if is_as_required(line.get("qty")) or p.get("as_required") == "yes":
            need[pn] = max(need[pn], int(p.get("pack_qty") or 1))
            if as_required is not None:
                as_required.add(pn)
            continue
        q = float(line["qty"] or 0) * qty
        if p.get("supplier"):
            need[pn] += q
        elif pn in bom:
            expand(bom, parts, pn, q, need, made, path + (top,), as_required)
        elif p.get("make"):
            made[pn] += q
        else:
            raise SystemExit(f"error: {pn} has no supplier, no BOM lines and no make method")


RATES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rates.csv")


def money(x):
    return f"{x:,.2f}"


def write_sheet(path, top, units, build, bom_path, by_supplier, files, plan, bom_line, warnings, today):
    """The order sheet (Markdown): what a person reviews before any purchase req is sent."""
    rates = {r["currency"]: float(r["cad_per_unit"]) for r in read_csv(RATES)} if os.path.exists(RATES) else {"CAD": 1.0}
    title = f"Order sheet: {top} x {units}" + (f", build {build}" if build else "")
    out = [f"# {title}", "",
           f"Date {today.isoformat()}. From the BOM `{os.path.basename(bom_path)}` of {top}. "
           "Prices before tax; CAD totals use rates.csv.", ""]
    reqs = []
    for supplier in sorted(by_supplier):
        rows = by_supplier[supplier]
        cur = rows[0]["_currency"]
        total = sum(float(r["Price (Before Tax - Original Currency)"] or 0) * r["# of Items"] for r in rows)
        cad = total * rates[cur] if cur in rates else None
        reqs.append((supplier, rows, cur, total, cad))
    grand = sum(c for *_, c in reqs if c is not None)
    stock = [r for r in plan if r["source"] in ("stock", "stock + order")]
    extras = [r for r in plan if r["source"].startswith("extra")]
    made = [r for r in plan if r["source"] == "made in house"]
    out += ["## Summary", "",
            f"- **Purchase reqs to send: {len(reqs)}** (one per supplier)",
            f"- **To order:** CA${money(grand)} before tax" + ("" if all(c is not None for *_, c in reqs) else " (some totals have no CAD rate)"),
            f"- **From stock:** {len(stock)} parts; **made in house:** {len(made)} parts"
            + (f"; **extras on these reqs (not for {top}):** {len(extras)} line{'s' if len(extras) != 1 else ''}" if extras else ""), "",
            "| Req | Supplier | Lines | Total | Total CAD |", "|---|---|---|---|---|"]
    for i, (supplier, rows, cur, total, cad) in enumerate(reqs, 1):
        out.append(f"| {i} | {supplier} | {len(rows)} | {cur} {money(total)} | {money(cad) if cad is not None else '?'} |")
    for i, (supplier, rows, cur, total, cad) in enumerate(reqs, 1):
        out += ["", f"## Req {i}: {supplier}", "",
                f"Upload file for the purchase req: `{os.path.basename(files[supplier])}`", "",
                "| PN | Item | Supplier part | Qty to order | For | Price each | Line total | Link |",
                "|---|---|---|---|---|---|---|---|"]
        per = defaultdict(float)
        for r in rows:
            price = float(r["Price (Before Tax - Original Currency)"] or 0)
            fors = "; ".join(f"{k} {v}" for k, v in r["_for"].items())
            for k, v in r["_for"].items():
                per[k] += price * v
            out.append(f"| {r['_pn']} | {r['Item Name']} | {r['Prod No']} | {r['# of Items']} | {fors} | "
                       f"{cur} {money(price)} | {cur} {money(price * r['# of Items'])} | {r['Item Link']} |")
        out.append(f"| | **Total** | | | | | **{cur} {money(total)}** | |")
        if len(per) > 1:
            out += ["", "Split by purpose: " + "; ".join(f"{k} {cur} {money(v)}" for k, v in per.items())]
    out += ["", "## From stock (count before the build)", "",
            "| PN | Part | Needed | On hand | Still to order | What must match |",
            "|---|---|---|---|---|---|"]
    for r in stock:
        line = bom_line.get(r["pn"], {})
        mpn = line.get("manufacturer_pn", "") or line.get("mpn", "")
        alts = line.get("_alternates", "")
        out.append(f"| {r['pn']} | {r['description']} | {r['needed']} | {r['on_hand']} | {r['to_order']} | "
                   f"{must_match(line, mpn, alts)} |")
    if made:
        out += ["", "## Made in house", "", "| PN | Part | Quantity |", "|---|---|---|"]
        out += [f"| {r['pn']} | {r['description']} | {r['needed']} |" for r in made]
    if warnings:
        out += ["", "## Warnings", ""] + [f"- {w}" for w in warnings]
    out += ["", "## Check before sending", "",
            "- [ ] Number of units is right.",
            "- [ ] Stock counted, and stock of an MPN-only part is that MPN or a listed alternate.",
            "- [ ] Each link opens the right part, in stock.",
            "- [ ] Quantities and packs are right; nothing ordered twice.", ""]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))


def must_match(line, mpn, alts):
    """What stock must be, from the BOM line's match and match_check (SOP-002 section 4).
    BOMs made before match existed use exact_part (yes = mpn)."""
    match = (line.get("match", "") or "").lower()
    if not match and (line.get("exact_part", "") or "").lower() == "yes":
        match = "mpn"
    if match == "mpn":
        return f"this MPN: {mpn}" + (f" (or {alts})" if alts else "")
    check = line.get("match_check", "")
    return "to spec" + (f"; check {check}" if check and check != "-" else "")


def main(argv):
    pos, opts, cart = parse_args(argv)
    if len(pos) != 3:
        print(__doc__)
        return 1
    bom_path, top, units = pos[0], pos[1], int(pos[2])
    repo = opts["repo"] or product_repo_of(bom_path)
    parts = parts_by_pn(load_parts() + load_product_parts(repo))
    bom = defaultdict(list)
    for parent, lines in read_bom(bom_path).items():
        bom[parent].extend(lines)
    bom_line = {ln["pn"]: ln for lines in bom.values() for ln in lines}  # for match
    for pn, ln in bom_line.items():
        ln["_alternates"] = parts.get(pn, {}).get("alternates", "")

    need, made, as_required = defaultdict(float), defaultdict(float), set()
    top_part = parts.get(top)
    if top_part and top_part.get("supplier"):
        need[top] = units
    else:
        expand(bom, parts, top, units, need, made, as_required=as_required)

    stock = {}
    if opts["stock"]:
        stock = {r["pn"]: float(r["qty_on_hand"] or 0) for r in read_csv(opts["stock"])}

    for_build = f"{top} {opts['build']}".strip()
    by_supplier = defaultdict(list)
    plan = []
    warnings = []
    today = date.today()
    for pn in sorted(need):
        p = parts[pn]
        on_hand = stock.get(pn, 0)
        pieces = 0 if (pn in as_required and on_hand > 0) else max(0, math.ceil(need[pn] - on_hand))
        pack = int(p.get("pack_qty") or 1)
        skipped = p.get("class", "").upper() in opts["skip"]
        source = "skipped (class)" if skipped else ("order" if pieces and not on_hand else
                                                    "stock" if not pieces else "stock + order")
        plan.append({"pn": pn, "description": p.get("description", ""),
                     "needed": "A/R" if pn in as_required else f"{need[pn]:g}",
                     "on_hand": f"{on_hand:g}", "to_order": pieces if not skipped else 0,
                     "packs": math.ceil(pieces / pack) if pieces and not skipped else 0,
                     "supplier": p.get("supplier", ""), "source": source})
        if skipped or pieces <= 0:
            continue
        qty = math.ceil(pieces / pack)  # orderable items (packs)
        price = pack_price_of(p, pack)
        if p.get("price_private") == "yes" or p.get("library") == "private":
            warnings.append(f"{pn}: private price used; do not commit the upload file or order sheet to a public repo")
        elif price_on_request(p) and not price:
            warnings.append(f"{pn}: price on request; get a quote")
        if is_obsolete(p):
            warnings.append(f"{pn}: marked obsolete in the library ({p.get('notes', '')})")
        if not price:
            warnings.append(f"{pn}: no price")
        elif p.get("price_date"):
            age = (today - date.fromisoformat(p["price_date"])).days
            if age > STALE_DAYS:
                warnings.append(f"{pn}: price is {age} days old ({p['price_date']})")
        supplier = p["supplier"]
        by_supplier[supplier].append({
            "_pn": pn, "_currency": p.get("currency", "") or "CAD", "_for": {for_build: qty}, "_pieces": pieces,
            "Item Name": p.get("description", "") + (f", pack of {pack}" if pack > 1 else ""),
            "Prod No": p.get("supplier_pn") or p.get("manufacturer_pn", ""),
            "# of Items": qty,
            "Price (Before Tax - Original Currency)": price,
            "Item Link": cart.get(supplier) or p.get("link", ""),
        })

    if opts["extra"]:
        for i, x in enumerate(read_csv(opts["extra"]), 1):
            pn, purpose = (x.get("pn") or "").strip(), (x.get("for") or "").strip() or "extra"
            qty = math.ceil(float(x.get("qty") or 0))
            if qty <= 0:
                continue
            if pn:
                p = parts.get(pn)
                if p is None:
                    raise SystemExit(f"error: extra line {i}: {pn} is not in the library")
            else:
                p = dict(x, pn=f"(not in library: {x.get('description', '')})")
                warnings.append(f"extra line {i}: '{x.get('description', '')}' is not in the library (one-off)")
                if not p.get("supplier"):
                    raise SystemExit(f"error: extra line {i}: a one-off part needs a supplier")
            pack = int(p.get("pack_qty") or 1)
            packs = math.ceil(qty / pack)
            supplier, key = p["supplier"], pn or p["pn"]
            row = next((r for r in by_supplier[supplier] if r["_pn"] == key), None)
            if row:   # same part already on this req: one line, both purposes
                row["# of Items"] = math.ceil((row["_pieces"] + qty) / pack)
                row["_pieces"] += qty
                row["_for"][purpose] = row["_for"].get(purpose, 0) + packs
            else:
                price = pack_price_of(p, pack)
                if not price:
                    warnings.append(f"{key}: no price")
                by_supplier[supplier].append({
                    "_pn": key, "_currency": p.get("currency", "") or "CAD", "_for": {purpose: packs},
                    "_pieces": qty,
                    "Item Name": p.get("description", "") + (f", pack of {pack}" if pack > 1 else ""),
                    "Prod No": p.get("supplier_pn") or p.get("manufacturer_pn") or p.get("mpn", ""),
                    "# of Items": packs,
                    "Price (Before Tax - Original Currency)": price,
                    "Item Link": cart.get(supplier) or p.get("link", ""),
                })
            plan.append({"pn": key, "description": p.get("description", ""), "needed": f"{qty:g}",
                         "on_hand": "", "to_order": qty, "packs": packs, "supplier": supplier,
                         "source": f"extra: {purpose}"})

    for pn in sorted(made):
        plan.append({"pn": pn, "description": parts[pn].get("description", ""), "needed": f"{made[pn]:g}",
                     "on_hand": "", "to_order": 0, "packs": 0, "supplier": "", "source": "made in house"})
    cols = ["pn", "description", "needed", "on_hand", "to_order", "packs", "supplier", "source"]
    print(f"Parts plan: {top} x {units}")
    print(f"  {'pn':<11}{'needed':>7}{'on hand':>9}{'order':>7}{'packs':>7}  source / supplier")
    for r in plan:
        print(f"  {r['pn']:<11}{r['needed']:>7}{r['on_hand']:>9}{r['to_order']:>7}{r['packs']:>7}  "
              f"{r['source']}{' / ' + r['supplier'] if r['to_order'] else ''}")
    if opts["plan"]:
        os.makedirs(os.path.dirname(os.path.abspath(opts["plan"])), exist_ok=True)
        with open(opts["plan"], "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            w.writerows(plan)
        print(f"wrote {opts['plan']}")

    for rows in by_supplier.values():
        for r in rows:
            fors = " | ".join(k.replace(f"{top} {opts['build']}", f"{top} build {opts['build']}") if opts["build"] else k
                             for k in r["_for"])
            r["Notes"] = f"{fors} | {r['_pn']}"

    os.makedirs(opts["out"], exist_ok=True)
    files = {}
    for supplier, rows in sorted(by_supplier.items()):
        slug = re.sub(r"[^A-Za-z0-9]+", "-", supplier).strip("-").lower()
        out = os.path.join(opts["out"], f"{slug}-{today.isoformat()}.csv")
        files[supplier] = out
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=HEADER, lineterminator="\n", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {out} ({len(rows)} lines)")
    if opts["sheet"]:
        write_sheet(opts["sheet"], top, units, opts["build"], bom_path, by_supplier, files, plan,
                    bom_line, warnings, today)
        print(f"wrote {opts['sheet']}")
    for pn in sorted(made):
        print(f"made in-house, not ordered: {pn} x{made[pn]:g} ({parts[pn].get('make')})")
    for w in warnings:
        print(f"warning: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
