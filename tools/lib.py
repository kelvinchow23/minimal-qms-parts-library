"""Shared helpers for minimal-qms-parts-library tools. Standard library only.

Part numbers (minimalQMS SOP-002):
  OTS part         CCC-NNNN     CCC = prefix code (categories.csv)    kept in parts/CCC.csv
                                (private OTS parts: CCC-5001 and up, in the private library)
  Custom part      PPP-NNNN     PPP = project code (projects.csv)     kept in the product repo
  Custom assembly  PPP-A-NNNN                                         kept in the product repo
"""
import csv
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def product_repo_of(bom_path):
    """The product repo a BOM belongs to: the nearest folder above it that holds 02_design/ or
    03_build_package/ (a build document's BOM is 02_design/<folder>/bom.csv). Falls back to the
    folder above the BOM's folder, for an older master bom.csv."""
    start = os.path.dirname(os.path.abspath(bom_path))
    d = start
    while True:
        if os.path.isdir(os.path.join(d, "02_design")) or os.path.isdir(os.path.join(d, "03_build_package")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.dirname(start)
        d = up
PARTS_DIR = os.path.join(ROOT, "parts")
CATEGORIES = os.path.join(ROOT, "categories.csv")
PROJECTS = os.path.join(ROOT, "projects.csv")
PRODUCT_PARTS = os.path.join("03_build_package", "parts.csv")

# Optional private library: organization-only parts, or parts whose price must not be public.
# Same layout (parts/CCC.csv, same columns). Found beside this repo, or at OTS_LIBRARY_PRIVATE.
def _private_root():
    """The private library's folder: OTS_LIBRARY_PRIVATE, or a clone beside this repo under its
    current name or the name it had before the repos were renamed on 2026-11-29."""
    if os.environ.get("OTS_LIBRARY_PRIVATE"):
        return os.environ["OTS_LIBRARY_PRIVATE"]
    beside = os.path.dirname(ROOT)
    for name in ("minimal-qms-parts-library-private", "minimal-qms-locker-room-private", "minimal-qms-ots-library-private"):
        if os.path.isdir(os.path.join(beside, name)):
            return os.path.join(beside, name)
    return os.path.join(beside, "minimal-qms-parts-library-private")


PRIVATE_ROOT = _private_root()
PRIVATE_PARTS_DIR = os.path.join(PRIVATE_ROOT, "parts")
PRIVATE_MODELS = os.path.join(PRIVATE_ROOT, "models.csv")
PRIVATE_FIRST = 5001   # private part numbers start here; public numbers stay below it

PN_RE = re.compile(r"^(?P<code>[A-Z]{3})-(?P<asm>A-)?(?P<num>\d{4})$")

# OTS parts in this library (same columns in every parts/CCC.csv). No cell is blank: a value that
# does not apply is written as one of the words in EMPTY_WORDS, so a reader can tell "deliberately
# empty" from "missing".
FIELDS = [
    "pn", "description", "class", "match", "manufacturer", "manufacturer_pn", "supplier", "supplier_pn",
    "link", "pack_price", "pack_qty", "currency", "price_date", "model", "model_source",
    "alternates", "notes",
]
# class: what a wrong or fake part would cost (SOP-002 section 6).
#   A  critical: safety (mains wiring, protection devices, power supplies)
#   B  key: a wrong part breaks the function or a measurement (sensors, controllers, motors)
#   C  standard: low risk (screws, cables, connectors, passives, adhesives)
CLASSES = {
    "A": "Critical: safety (mains wiring, protection devices, power supplies)",
    "B": "Key: a wrong part breaks the function or a measurement",
    "C": "Standard: low risk",
}
# match: what a bought part must be.
#   mpn   this exact part (its MPN or a listed alternate): a heat-set insert whose hole is drawn for it
#   spec  any part that meets the description: a microSD card "16 GB or larger, A1 or better"
# Class A and B parts are always mpn.
MATCHES = {"mpn": "This exact part", "spec": "Any part to the description"}
# model: the part's 3D model in CAD.
#   supplier   the supplier's or manufacturer's own model (e.g. a McMaster-Carr STEP)
#   drawing    built from the manufacturer's drawing, datasheet or board file
#   community  someone else's model (e.g. GrabCAD)
#   none       no model (not made yet, or not worth making: a cable, an SD card). An empty design
#              may still stand in for it in CAD, so the CAD BOM is complete (models.csv says so)
# model_source: the web page the model or the drawing came from; none when the model is none.
# alternates: approved drop-in MPNs for this PN, "<manufacturer> <MPN>" separated by "; "
#   (none = none). Adding one is a design change approved by the approver (SOP-002 section 4).
MODELS = ("supplier", "drawing", "community", "none")
# Words written instead of a blank cell. Tools read them as empty.
#   none         nothing to say (no model, no alternates, no notes)
#   not given    the supplier does not say (McMaster-Carr hides the manufacturer and its part number)
#   on request   the price is not public (a quote): it is in the private library
#   not checked  not looked up yet (a price or supplier number): look it up at the next order
NONE, NOT_GIVEN, ON_REQUEST, NOT_CHECKED = "none", "not given", "on request", "not checked"
EMPTY_WORDS = (NONE, NOT_GIVEN, ON_REQUEST, NOT_CHECKED)
# A BOM quantity for a part used as required (threadlocker, glue, cable ties): one pack per build.
AS_REQUIRED = "A/R"
# Where each model lives in the organization's own CAD is private: models.csv in the private
# library, one row per PN (the Fusion design's name and its link in the hub).
MODEL_FIELDS = ["pn", "fusion_design", "fusion_link", "notes"]
# Prices that must not be public: the public row says "on request" in unit_price, currency and
# price_date, and its notes start "Price on request"; the real price is a price row in the
# private library (same PN, price columns only, notes naming its source, e.g. "Airtable req 4243").
PRICE_FIELDS = ["pack_price", "pack_qty", "currency", "price_date"]
# An obsolete OTS part stays in the library (PNs are never deleted or reused); its notes start
# with "Obsolete", e.g. "Obsolete: discontinued; use HWB-0012".
# pack_price is the price of one orderable item, as the supplier shows it (a pack of 100 screws, a
# bottle of threadlocker, one board); pack_qty is how many pieces it holds (1 if sold singly), or
# A/R for a part used as required, which has no pieces (threadlocker, glue, tape). The unit price
# is worked out: pack_price / pack_qty, and 0 for an A/R part, so it adds nothing to a BOM cost.
# Custom parts and assemblies in a product repo; the purchasing columns match FIELDS
# (no pack_qty: a custom part is ordered one piece per item)
CUSTOM_FIELDS = [
    "pn", "rev", "description", "class", "lifecycle", "make", "source", "drawing",
    "supplier", "supplier_pn", "link", "unit_price", "currency", "price_date", "notes",
]


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def private_available():
    return os.path.isdir(PRIVATE_PARTS_DIR)


def parts_dir(private=False):
    return PRIVATE_PARTS_DIR if private else PARTS_DIR


def prefix_path(code, private=False):
    return os.path.join(parts_dir(private), f"{code}.csv")


def load_prefix(code, private=False):
    path = prefix_path(code, private)
    return read_csv(path) if os.path.exists(path) else []


def prefix_files(private=False):
    d = parts_dir(private)
    return sorted(n for n in os.listdir(d) if n.endswith(".csv")) if os.path.isdir(d) else []


def is_empty(value):
    """True for a blank cell or one of the words written instead of a blank (EMPTY_WORDS)."""
    return (value or "").strip().lower() in ("",) + EMPTY_WORDS


def unblank(row):
    """The row with every EMPTY_WORDS value read as empty, for tools that test whether a value is set."""
    return {k: ("" if isinstance(v, str) and is_empty(v) and k not in ("description", "notes") else v)
            for k, v in row.items()}


def is_as_required(qty):
    return (qty or "").strip().upper() == AS_REQUIRED


def unit_price(pack_price, pack_qty):
    """The price of one piece, as text: pack_price / pack_qty, "0" for a part used as required
    (pack_qty A/R), or "" when the pack price is not known."""
    if is_as_required(pack_qty):
        return "0"
    if is_empty(pack_price):
        return ""
    try:
        v = float(pack_price) / int(pack_qty or 1)
    except (ValueError, ZeroDivisionError):
        return ""
    return f"{v:.6f}".rstrip("0").rstrip(".")


def with_prices(row):
    """The row with 'unit_price' worked out and, for a part used as required, 'as_required' set
    and pack_qty read as 1 (one bottle or roll is ordered at a time)."""
    row = dict(row)
    pq = row.get("pack_qty", "")
    row["unit_price"] = unit_price(row.get("pack_price", ""), pq)
    if is_as_required(pq):
        row["as_required"] = "yes"
        row["pack_qty"] = "1"
    return row


def is_obsolete(row):
    return row.get("notes", "").strip().lower().startswith("obsolete")


def price_on_request(row):
    return "price on request" in row.get("notes", "").lower()


def is_price_row(row):
    """A private-library row that only gives the price of a public part (number below 5001)."""
    m = PN_RE.match(row.get("pn", ""))
    return bool(m) and int(m.group("num")) < PRIVATE_FIRST


def load_models():
    """Rows of the private library's models.csv (where each model lives in the organization's
    CAD), or [] when there is no private library or no file yet."""
    return read_csv(PRIVATE_MODELS) if os.path.exists(PRIVATE_MODELS) else []


def load_parts(include_private=True, raw=False):
    """All OTS parts: every public parts/CCC.csv, then, if the private library is cloned and
    include_private is true, its private parts (numbers from 5001) and its price rows, which
    fill in the price of the public part with the same PN. Each row gets 'library' ('public'
    or 'private'); a public row priced from the private library gets 'price_private': 'yes'.
    With the private library, a part whose model is in the organization's CAD also gets
    'fusion_design' and 'fusion_link' (models.csv). The words written instead of blanks (none, not
    given, on request) are read as empty unless raw is true (the website shows them as written)."""
    rows = []
    read = read_csv if raw else (lambda path: [with_prices(unblank(r)) for r in read_csv(path)])
    for name in prefix_files(False):
        for r in read(os.path.join(PARTS_DIR, name)):
            r["library"] = "public"
            rows.append(r)
    if include_private and private_available():
        public = {r["pn"]: r for r in rows}
        for name in prefix_files(True):
            for r in read(os.path.join(PRIVATE_PARTS_DIR, name)):
                if is_price_row(r):
                    target = public.get(r["pn"])
                    if target is not None:
                        target.update({k: r[k] for k in PRICE_FIELDS if r.get(k)})
                        target.update(with_prices(target) if not raw else {})
                        target["price_private"] = "yes"
                        target["price_source"] = r.get("notes", "")
                else:
                    r["library"] = "private"
                    rows.append(r)
        by_pn = {r["pn"]: r for r in rows}
        for m in load_models():
            target = by_pn.get(m.get("pn", ""))
            if target is not None:
                target["fusion_design"] = m.get("fusion_design", "")
                target["fusion_link"] = m.get("fusion_link", "")
    return rows


def parts_by_pn(rows):
    return {r["pn"]: r for r in rows}


def product_parts_path(repo):
    return os.path.join(repo, PRODUCT_PARTS)


def product_bom_paths(repo):
    """BOM sources of a product repo (minimalQMS build documents): 02_design/<folder>/bom.csv."""
    base = os.path.join(repo, "02_design")
    if not os.path.isdir(base):
        return []
    return sorted(os.path.join(base, d, "bom.csv") for d in os.listdir(base)
                  if os.path.exists(os.path.join(base, d, "bom.csv")))


def bom_assembly(path):
    """The assembly a BOM source belongs to: 'assembly' in the steps.json beside it."""
    steps = os.path.join(os.path.dirname(path), "steps.json")
    if os.path.exists(steps):
        import json
        return json.load(open(steps, encoding="utf-8")).get("assembly", "")
    return ""


def read_bom(path):
    """{assembly PN: [lines]} from a BOM. Reads the old master BOM (parent_pn column) and the
    per-assembly BOM (no parent_pn; PN column 'pn' or 'internal_pn'); each line gets 'pn'."""
    out = {}
    for line in read_csv(path):
        line = dict(line, pn=line.get("pn") or line.get("internal_pn", ""))
        parent = line.get("parent_pn") or bom_assembly(path)
        out.setdefault(parent, []).append(line)
    return out


def is_custom_category(cat):
    """A BOM category of a custom item (SOP-002 section 9): 'Custom (part)', 'Custom (assembly)', or a custom circuit
    board, 'PCBA' (ordered assembled) or 'PCB' (ordered bare)."""
    return cat.startswith("Custom") or cat.strip() in ("PCBA", "PCB")


def load_product_parts(repo):
    """Custom parts and assemblies of a product repo, or [] if it has none yet. From
    03_build_package/parts.csv when a repo still has one, else from its BOM sources: each
    assembly, and every custom line (category 'Custom ...', or 'PCBA' or 'PCB' for a custom circuit board)."""
    path = product_parts_path(repo)
    if os.path.exists(path):
        return read_csv(path)
    rows = {}
    for bom_path in product_bom_paths(repo):
        for asm, lines in read_bom(bom_path).items():
            if asm:
                rows.setdefault(asm, {"pn": asm, "rev": "", "description": "assembly", "class": "B", "make": "assemble"})
            for ln in lines:
                if is_custom_category(ln.get("category", "")):
                    rows.setdefault(ln["pn"], {"pn": ln["pn"], "rev": ln.get("rev", ""), "description": ln.get("description", ""),
                                               "class": ln.get("class", "B"), "make": ln.get("make") or "custom",
                                               "notes": ln.get("notes", "")})
    return list(rows.values())


def categories(path=CATEGORIES):
    return {r["code"]: r for r in read_csv(path)}


def projects(path=PROJECTS):
    return {r["code"]: r for r in read_csv(path)}
