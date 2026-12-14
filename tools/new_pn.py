"""Allocate the next free part number.

OTS part (written to this library's parts/CCC.csv):
    python tools/new_pn.py CCC "description" [field=value ...]
    python tools/new_pn.py CCC "description" --private [field=value ...]   # private library, CCC-5001 and up

Custom part or assembly (written to the product repo's 03_build_package/parts.csv):
    python tools/new_pn.py PPP "description" --repo PATH [--assembly] [field=value ...]

CCC is a prefix code (categories.csv). PPP is a project code (projects.csv).
Custom parts are numbered PPP-NNNN and assemblies PPP-A-NNNN; parts and assemblies share
one number sequence per project, so PRX-0003 and PRX-A-0003 never mean different things.

Examples:
    python tools/new_pn.py HWB "Screw, M3 x 8 mm, socket head cap, 18-8 stainless" class=C match=spec \\
        supplier=McMaster-Carr supplier_pn=91292A112 link=https://www.mcmaster.com/91292A112/ \\
        pack_price=9.85 pack_qty=100 currency=USD
    python tools/new_pn.py PRX "Housing lid" --repo ../photo-reactor make=print \\
        "source=Fusion: Photoreactor/Housing lid v12"
    python tools/new_pn.py PRX "LED driver board, assembled" --repo ../photo-reactor --assembly \\
        make=fab supplier=JLCPCB link=https://jlcpcb.com

pack_price is the price of one orderable item as the supplier shows it; pack_qty is how many
pieces it holds (default 1), or A/R for a part used as required (threadlocker, glue, tape). class is A (critical), B (key) or C (standard); match is mpn (this exact
part) or spec (any part to the description); class A and B are always mpn. No cell is left
blank: a column not given is filled with a word that says why (none, not given for a
McMaster-Carr manufacturer, not checked for a price or number not looked up yet).
model (supplier, drawing or community) and model_source are set once the part has a
3D model in CAD; until then they are none.

The next number is the next one free on every branch of the library on GitHub, not only this
one, so two branches never hand out the same number (git fetch runs first).

New rows start as lifecycle=draft (custom parts also rev=A). price_date defaults to today
when a price is given.
"""
import os
import sys
from datetime import date

from lib import (CUSTOM_FIELDS, FIELDS, PN_RE, PRIVATE_FIRST, PRIVATE_ROOT, categories, load_prefix,
                 load_product_parts, prefix_path, private_available, product_parts_path, projects,
                 write_csv)


def next_number(rows, code, assembly=False, extra_pns=()):
    """Next free number for this code. Custom parts and assemblies have separate sequences
    (minimalQMS INTERFACES.md, "Part numbers"): PPP-0001 and PPP-A-0001 can both exist."""
    taken = [int(m.group("num")) for m in (PN_RE.match(pn) for pn in [r["pn"] for r in rows] + list(extra_pns))
             if m and m.group("code") == code and bool(m.group("asm")) == assembly]
    return max(taken, default=0) + 1


def pns_on_other_branches(root, code):
    """Part numbers of this prefix on every branch of the repo on GitHub (origin), so a number
    already given out on another branch is not given out again. Empty when git is not available."""
    import subprocess
    def git(*a):
        return subprocess.run(("git", "-C", root) + a, capture_output=True, text=True, encoding="utf-8")
    if git("fetch", "--quiet", "origin").returncode:
        print("note: could not fetch origin; numbers on other branches were not checked", file=sys.stderr)
    refs = git("for-each-ref", "--format=%(refname)", "refs/remotes/origin").stdout.split()
    pns = set()
    for ref in refs:
        if ref.endswith("/HEAD"):
            continue
        out = git("show", f"{ref}:parts/{code}.csv")
        if out.returncode == 0:
            pns.update(line.split(",", 1)[0].strip('"') for line in out.stdout.splitlines()[1:] if line.strip())
    return pns


def main(argv):
    args, fields, repo, assembly, private = [], {}, None, False, False
    it = iter(argv[1:])
    for a in it:
        if a == "--repo":
            repo = next(it)
        elif a == "--assembly":
            assembly = True
        elif a == "--private":
            private = True
        elif "=" in a and not a.startswith("--"):
            k, v = a.split("=", 1)
            fields[k] = v
        else:
            args.append(a)
    if len(args) != 2:
        print(__doc__)
        return 1
    code, description = args[0].upper(), args[1]
    cats, projs = categories(), projects()

    if code in cats:
        if repo or assembly:
            print("error: OTS parts are single items in this library; --repo/--assembly are for custom parts")
            return 1
        if private and not private_available():
            print(f"error: no private library at {PRIVATE_ROOT}")
            return 1
        path, cols, rows = prefix_path(code, private), FIELDS, load_prefix(code, private)
        others = pns_on_other_branches(os.path.dirname(os.path.dirname(path)), code)
        num = (max(next_number(rows, code, extra_pns=others), PRIVATE_FIRST) if private
               else next_number(rows, code, extra_pns=others))
        if not private and num >= PRIVATE_FIRST:
            print(f"error: public {code} numbers are used up to {PRIVATE_FIRST - 1}")
            return 1
        pn = f"{code}-{num:04d}"
        row = {"class": cats[code]["typical_class"], "pack_qty": "1", "manufacturer": "not checked",
               "manufacturer_pn": "not checked", "supplier_pn": "not checked", "pack_price": "not checked",
               "currency": "not checked", "price_date": "not checked", "model": "none",
               "model_source": "none", "alternates": "none", "notes": "none"}
    elif code in projs:
        if not repo:
            print("error: custom parts need --repo (the product repo that owns them)")
            return 1
        path, cols, rows = product_parts_path(repo), CUSTOM_FIELDS, load_product_parts(repo)
        num = next_number(rows, code, assembly)
        pn = f"{code}-A-{num:04d}" if assembly else f"{code}-{num:04d}"
        row = {"rev": "A", "class": "B"}
        if not os.path.exists(path):
            # newer repos have no parts register: the PN goes straight into the BOM source
            print(pn)
            print(f"(next free number after the PNs in {repo}'s BOM sources; add it to the BOM)", file=sys.stderr)
            return 0
    else:
        print(f"error: {code} is neither a prefix (categories.csv) nor a project (projects.csv)")
        return 1

    unknown = set(fields) - set(cols)
    if unknown:
        print(f"error: unknown fields {sorted(unknown)}; allowed: {', '.join(cols)}")
        return 1
    row.update(pn=pn, description=description)
    if code in projs:
        row["lifecycle"] = "draft"
    row.update(fields)
    if code in cats:
        if "match" not in row:
            row["match"] = "mpn" if row.get("class") in ("A", "B") else "spec"
        if row.get("supplier", "").strip().lower() == "mcmaster-carr":
            for k in ("manufacturer", "manufacturer_pn"):
                if row[k] == "not checked":
                    row[k] = "not given"
        if "pack_price" in fields and fields["pack_price"] not in ("not checked", "on request"):
            row.setdefault("currency", "not checked")
            if row.get("price_date") in (None, "", "not checked"):
                row["price_date"] = date.today().isoformat()
    elif row.get("pack_price") and not row.get("price_date"):
        row["price_date"] = date.today().isoformat()
    write_csv(path, rows + [row], cols)
    print(pn)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
