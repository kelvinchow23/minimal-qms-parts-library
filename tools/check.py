"""Check the library, and optionally a product repo's custom parts. Exit code 1 on errors.

Usage:
    python tools/check.py                      # library: parts/*.csv, categories.csv, projects.csv
    python tools/check.py --repo PRODUCT_REPO  # also the product's custom parts (BOM sources,
                                               # or 03_build_package/parts.csv in older repos)
"""
import os
import re
import sys
from datetime import date

from lib import (CLASSES, CUSTOM_FIELDS, EMPTY_WORDS, FIELDS, MATCHES, MODEL_FIELDS, MODELS, NONE,
                 NOT_CHECKED, NOT_GIVEN, ON_REQUEST, PN_RE, PRICE_FIELDS, PRIVATE_FIRST, PRIVATE_MODELS,
                 ROOT, categories, is_empty, is_price_row, load_product_parts, parts_dir,
                 price_on_request, prefix_files, private_available, product_parts_path, projects,
                 read_csv, unblank)

LIFECYCLE = ("draft", "released", "obsolete")
# fastener prefixes whose descriptions follow "Type, size, [style, ]material"
FASTENER_PREFIXES = {"HWB", "HWN", "HWW", "HWS"}
THREAD_RE = re.compile(r"(M\d+(\.\d+)?|#\d+-\d+|\d+/\d+\"?-\d+)( x \d+(\.\d+)? mm)?")
MATERIAL_RE = re.compile(r"stainless|steel|brass|nylon|alumin|zinc|titanium|peek|plastic|copper", re.I)
NOTES_MAX = 120
NOTE_PRICE_RE = re.compile(r"[$€£]\s*\d|\b\d+(\.\d+)?\s*(USD|CAD|EUR)\b|\b(USD|CAD|US\$)\s*\d")
NOTE_DATE_RE = re.compile(r"\b20\d\d-\d\d-\d\d\b")


def header(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.readline().strip().split(",")


def check_price(r, where, errors, key="unit_price"):
    r = unblank(r)
    if r.get(key):
        try:
            float(r[key])
        except ValueError:
            errors.append(f"{where}: {key} must be a number")
        if not r.get("currency"):
            errors.append(f"{where}: {key} needs currency")
        if not r.get("price_date"):
            errors.append(f"{where}: {key} needs price_date")
    if r.get("price_date"):
        try:
            if date.fromisoformat(r["price_date"]) > date.today():
                errors.append(f"{where}: price_date is in the future")
        except ValueError:
            errors.append(f"{where}: price_date must be YYYY-MM-DD")


def check_model(r, where, errors):
    """model says what kind of 3D model the part has; model_source is the page it came from."""
    model, source = r.get("model", ""), r.get("model_source", "")
    if model not in MODELS:
        errors.append(f"{where}: model must be one of: {', '.join(MODELS)}")
    if model == NONE and source != NONE:
        errors.append(f"{where}: a part with no model has model_source 'none'")
    if model != NONE and source != NOT_CHECKED and not source.startswith(("https://", "http://")):
        errors.append(f"{where}: model '{model}' needs model_source: the web page the model or drawing came from")


def check_alternates(r, where, errors):
    """alternates: approved drop-in MPNs, "<manufacturer> <MPN>" separated by "; " (SOP-002 section 4)."""
    alts = r.get("alternates", "")
    if is_empty(alts):
        return
    own = f"{r.get('manufacturer', '')} {r.get('manufacturer_pn', '')}".strip()
    for a in alts.split(";"):
        a = a.strip()
        if len(a.split()) < 2:
            errors.append(f"{where}: alternate '{a}' must be '<manufacturer> <MPN>', separated by '; '")
        elif a == own:
            errors.append(f"{where}: alternate '{a}' is the part's own MPN")


def check_models(parts, errors):
    """The private library's models.csv: where each part's model lives in the organization's CAD."""
    if not (private_available() and os.path.exists(PRIVATE_MODELS)):
        return
    if header(PRIVATE_MODELS) != MODEL_FIELDS:
        errors.append(f"private models.csv: header must be: {','.join(MODEL_FIELDS)}")
    seen = set()
    for i, m in enumerate(read_csv(PRIVATE_MODELS), start=2):
        pn = m.get("pn", "")
        where = f"private models.csv line {i} ({pn or 'no pn'})"
        if pn not in parts:
            errors.append(f"{where}: not a part in the library")
            continue
        if pn in seen:
            errors.append(f"{where}: duplicate part number (one design per PN)")
        seen.add(pn)
        if not m.get("fusion_design", "").startswith(pn + " "):
            errors.append(f"{where}: fusion_design is the design's name, which starts with its PN")
        if not m.get("fusion_link", "").startswith("https://"):
            errors.append(f"{where}: fusion_link must be the design's web address in the hub")
        empty_design = m.get("fusion_design", "").endswith("(ghost)")
        if empty_design != (parts[pn].get("model") == NONE):
            errors.append(f"{where}: an empty design (named '... (ghost)') stands in for a part with model 'none', "
                          "and a part with model 'none' has only an empty design")


def check_text(r, code, where, errors):
    """One value per column: the description follows the pattern, notes hold only extras."""
    d, n = r.get("description", ""), r.get("notes", "")
    if "\n" in d or "\n" in n:
        errors.append(f"{where}: description and notes are one line")
    if n.strip().lower().startswith("obsolete") and not re.match(r"Obsolete: \S.{7,}", n.strip()):
        errors.append(f"{where}: an obsolete part says why: 'Obsolete: <reason>' (a bad part, no longer sold, "
                      "supplier not approved, replaced by <PN>)")
    if code in FASTENER_PREFIXES and d:
        segs = d.split(", ")
        if len(segs) < 3 or not THREAD_RE.fullmatch(segs[1]) or not MATERIAL_RE.search(segs[-1]):
            errors.append(f"{where}: fastener description must be 'Type, size, [style, ]material', "
                          f"e.g. 'Screw, M3 x 6 mm, button head hex drive, 18-8 stainless'")
        elif code == "HWB" and " x " not in segs[1]:
            errors.append(f"{where}: screw size needs a length, e.g. 'M3 x 6 mm'")
    if len(n) > NOTES_MAX:
        errors.append(f"{where}: notes are {len(n)} characters; keep them under {NOTES_MAX} "
                      "(only what a buyer needs that has no column)")
    if NOTE_PRICE_RE.search(n) or NOTE_DATE_RE.search(n):
        errors.append(f"{where}: notes must not hold prices or dates; they have their own columns")


def check_library(errors):
    cats, projs = categories(), projects()
    families = {c.get("family", "") for c in cats.values()} - {""}
    clash = set(cats) & set(projs)
    if clash:
        errors.append(f"codes used as both prefix and project: {sorted(clash)}")
    for code in projs:
        if code[:2] in families:
            errors.append(f"project code {code} starts with a part family ({code[:2]})")
    for code in list(cats) + list(projs):
        if not (len(code) == 3 and code.isalpha() and code.isupper()):
            errors.append(f"code {code!r} must be 3 capital letters")
    seen, all_rows, public_pns = set(), [], set()
    libraries = [(False, "parts")] + ([(True, "private parts")] if private_available() else [])
    files = [(private, label, name) for private, label in libraries for name in prefix_files(private)]
    for private, label, name in files:
        code = name[:-4]
        path = os.path.join(parts_dir(private), name)
        if code not in cats:
            errors.append(f"{label}/{name}: {code} is not a prefix in categories.csv")
        if header(path) != FIELDS:
            errors.append(f"{label}/{name}: header must be: {','.join(FIELDS)}")
        for i, r in enumerate(read_csv(path), start=2):
            pn = r.get("pn", "")
            where = f"{label}/{name} line {i} ({pn or 'no pn'})"
            if private and is_price_row(r):
                # price row: the private price of a public part
                if pn not in public_pns:
                    errors.append(f"{where}: price row for {pn}, which is not a public part")
                extra = [k for k in FIELDS if k not in ["pn", "notes"] + PRICE_FIELDS and r.get(k)]
                if extra:
                    errors.append(f"{where}: a price row holds only pn, price columns and notes (not {extra})")
                if not (r.get("pack_price") and r.get("currency") and r.get("price_date")):
                    errors.append(f"{where}: a price row needs pack_price, currency and price_date")
                if not r.get("notes"):
                    errors.append(f"{where}: a price row's notes name the price's source (e.g. Airtable req 4243)")
                check_price(r, where, errors, "pack_price")
                continue
            all_rows.append(r)
            if not private:
                public_pns.add(pn)
            m = PN_RE.match(pn)
            if not m or m.group("asm"):
                errors.append(f"{where}: OTS part numbers are CCC-NNNN")
            elif m.group("code") != code:
                errors.append(f"{where}: belongs in parts/{m.group('code')}.csv")
            elif not private and int(m.group("num")) >= PRIVATE_FIRST:
                errors.append(f"{where}: {PRIVATE_FIRST} and up are reserved for private parts")
            if pn in seen:
                errors.append(f"{where}: duplicate part number")
            seen.add(pn)
            blank = [k for k in FIELDS if not (r.get(k) or "").strip()]
            if blank:
                errors.append(f"{where}: no cell is blank; write {', '.join(repr(w) for w in EMPTY_WORDS)} "
                              f"where nothing else fits ({', '.join(blank)})")
            for k in ("description", "supplier", "link", "class", "match", "pack_qty"):
                if is_empty(r.get(k)):
                    errors.append(f"{where}: {k} is required")
            if r.get("class") not in CLASSES:
                errors.append(f"{where}: class must be A (critical), B (key) or C (standard)")
            if r.get("match") not in MATCHES:
                errors.append(f"{where}: match must be mpn (this exact part) or spec (any part to the description)")
            elif r.get("class") in ("A", "B") and r.get("match") != "mpn":
                errors.append(f"{where}: a class {r.get('class')} part is bought as this exact part (match mpn)")
            if is_empty(r.get("supplier_pn")) and is_empty(r.get("manufacturer_pn")) and r.get("supplier_pn") != NOT_CHECKED:
                errors.append(f"{where}: supplier_pn or manufacturer_pn is required")
            pq = r.get("pack_qty", "")
            if not (pq == "A/R" or (pq.isdigit() and int(pq) >= 1)):
                errors.append(f"{where}: pack_qty must be a whole number, 1 or more, or A/R for a part used as "
                              "required (threadlocker, glue, tape)")
            mcmaster = r.get("supplier", "").strip().lower() == "mcmaster-carr"
            if mcmaster and (r.get("manufacturer") != NOT_GIVEN or r.get("manufacturer_pn") != NOT_GIVEN):
                errors.append(f"{where}: McMaster-Carr does not give the manufacturer: manufacturer and "
                              f"manufacturer_pn are '{NOT_GIVEN}'")
            price_cells = [r.get(k) for k in ("pack_price", "currency", "price_date")]
            for word in (ON_REQUEST, NOT_CHECKED):
                if word in price_cells and any(c != word for c in price_cells):
                    errors.append(f"{where}: pack_price, currency and price_date are all '{word}' or none is")
            if (r.get("pack_price") == ON_REQUEST) != price_on_request(r):
                errors.append(f"{where}: a price on request is 'on request' in pack_price and its notes start "
                              "'Price on request'")
            check_text(r, code, where, errors)
            check_price(r, where, errors, "pack_price")
            check_model(r, where, errors)
            check_alternates(r, where, errors)
    check_models({r["pn"]: r for r in all_rows}, errors)
    check_rates({r.get("currency") for r in all_rows if not is_empty(r.get("pack_price"))}, errors)
    return len(seen)


def check_rates(used, errors):
    """rates.csv: currency, cad_per_unit, rate_date; every currency with a price needs a rate."""
    path = os.path.join(ROOT, "rates.csv")
    if not os.path.exists(path):
        errors.append("rates.csv is missing")
        return
    if header(path)[:3] != ["currency", "cad_per_unit", "rate_date"]:
        errors.append("rates.csv: header must start currency,cad_per_unit,rate_date")
    have = set()
    for i, r in enumerate(read_csv(path), start=2):
        cur = r.get("currency", "")
        have.add(cur)
        try:
            if float(r.get("cad_per_unit", "")) <= 0:
                raise ValueError
        except ValueError:
            errors.append(f"rates.csv line {i} ({cur}): cad_per_unit must be a positive number")
        if cur != "CAD":
            try:
                if date.fromisoformat(r.get("rate_date", "")) > date.today():
                    errors.append(f"rates.csv line {i} ({cur}): rate_date is in the future")
            except ValueError:
                errors.append(f"rates.csv line {i} ({cur}): rate_date must be YYYY-MM-DD")
    for cur in sorted(used - have - {None, ""}):
        errors.append(f"rates.csv: no rate for {cur}, which parts are priced in")


def check_product(repo, errors):
    path = product_parts_path(repo)
    legacy = os.path.exists(path)  # older repos keep a parts.csv; newer ones use the BOM sources
    rows = load_product_parts(repo)
    if not rows:
        return 0
    if legacy and header(path) != CUSTOM_FIELDS:
        errors.append(f"{path} header must be: {','.join(CUSTOM_FIELDS)}")
    if not legacy:
        path = "BOM sources"
    projs, seen = projects(), set()
    for i, r in enumerate(rows, start=2):
        pn = r.get("pn", "")
        where = f"{path} line {i} ({pn or 'no pn'})"
        m = PN_RE.match(pn)
        if not m:
            errors.append(f"{where}: custom part numbers are PPP-NNNN or PPP-A-NNNN")
        elif m.group("code") not in projs:
            errors.append(f"{where}: {m.group('code')} is not a project code in projects.csv")
        if pn in seen:
            errors.append(f"{where}: duplicate part number")
        seen.add(pn)
        for k in ("description", "rev") if legacy or not PN_RE.match(pn) or not PN_RE.match(pn).group("asm") else ("description",):
            if not r.get(k):
                errors.append(f"{where}: {k} is required")
        if r.get("class") not in CLASSES:
            errors.append(f"{where}: class must be A, B or C")
        if legacy and r.get("lifecycle") not in LIFECYCLE:
            errors.append(f"{where}: lifecycle must be draft, released or obsolete")
        if legacy and r.get("lifecycle") == "released" and not r.get("source"):
            errors.append(f"{where}: released custom part needs source (CAD reference)")
        check_price(r, where, errors)
    return len(seen)


def check_never_deleted(errors):
    """A part number is never deleted (SOP-002 section 3): every PN on the main branch is still in the library.
    A part that is no longer to be used is marked obsolete, with the reason, and stays. Checked against
    origin/main where git and that branch are available; skipped, with a note, where they are not."""
    import subprocess
    for root, label in ((ROOT, "parts library"), (os.path.dirname(parts_dir(True)), "private parts library")):
        if not os.path.isdir(os.path.join(root, "parts")):
            continue
        def git(*a):
            return subprocess.run(("git", "-C", root) + a, capture_output=True, text=True, encoding="utf-8")
        ls = git("ls-tree", "--name-only", "origin/main", "parts/")
        if ls.returncode:
            print(f"note: {label}: no origin/main to compare with; the never-deleted check was skipped")
            continue
        for name in ls.stdout.split():
            if not name.endswith(".csv"):
                continue
            was = {l.split(",", 1)[0].strip('"') for l in git("show", f"origin/main:{name}").stdout.splitlines()[1:] if l.strip()}
            path = os.path.join(root, name)
            now = set()
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    now = {l.split(",", 1)[0].strip('"') for l in f.read().splitlines()[1:] if l.strip()}
            for pn in sorted(was - now):
                errors.append(f"{label}: {pn} was deleted. A part number is never deleted: put the line back and start "
                              "its notes with 'Obsolete: <reason>'")


def main(argv):
    errors = []
    n = check_library(errors)
    check_never_deleted(errors)
    msg = f"{n} library parts"
    if "--repo" in argv:
        repo = argv[argv.index("--repo") + 1]
        msg += f", {check_product(repo, errors)} custom parts in {repo}"
    for e in errors:
        print(f"error: {e}")
    print(f"{msg} checked, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
