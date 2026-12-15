# Off-the-shelf (OTS) part library

Off-the-shelf (OTS) parts and the naming registers for
[minimalQMS](https://github.com/kelvinchow23/minimal-qms-rulebook) product repos.

**Browse and search:** https://kelvinchow23.github.io/minimal-qms-parts-library/ — one tab per prefix,
search across every field, flags prices older than 90 days. One value per column, matching
the BOM template; fastener tabs add Thread / Type / Length filters. To add or change a part, use
**Request a part** on the site (a GitHub issue that an agent adds straight to `main`).

- **Off-the-shelf (OTS) parts only:** manufacturer, MPN, supplier, vendor number, link,
  pack size, and the last known price per piece with its date. Custom parts and assemblies live in the product repo that owns them.
- **Naming registers:** OTS prefix codes (`categories.csv`) and project codes
  (`projects.csv`).
- **Purchasing upload files generated from a product BOM,** in the purchasing system's
  CSV format, covering both OTS parts and custom parts bought from fabricators.
- **Orders recorded back** into the product repo's `purchases.csv` (minimalQMS SOP-005).

## Part numbers (minimalQMS SOP-002)

| Type | Format | Lives in | Example |
|---|---|---|---|
| OTS part | `CCC-NNNN` (prefix) | this library, `parts/CCC.csv` | `HWB-0001` M3x8 screws |
| Custom part | `PPP-NNNN` (project) | product repo `03_build_package/parts.csv` | `PRX-0004` housing lid |
| Custom assembly | `PPP-A-NNNN` (project) | product repo `03_build_package/parts.csv` | `PRX-A-0003` assembled PCB |

Custom parts and assemblies share one number sequence per project. Prefix and project
codes are 3 capital letters. Project codes never start with a part family (`EC`, `HW`),
so a number shows at a glance whether a part is off the shelf or custom.

## Categories

Every OTS part number starts with a category prefix. Prefixes are grouped in two families,
`EC` electrical and `HW` hardware (`categories.csv`). The class column is the usual class of
a part in the category; each part sets its own.

| Prefix | What goes in it | Usual class |
|---|---|---|
| `ECJ` | Connectors and headers | C |
| `ECW` | Wire and cable (incl. heat shrink) | C |
| `ECP` | Power supplies and converters | A |
| `ECS` | Safety devices (fuses / breakers / interlocks / e-stops) | A |
| `ECM` | Modules and ready-made boards (e.g. Raspberry Pi / sensor breakout boards) | B |
| `ECE` | Electronic components bought loose (ICs / passives / diodes / transistors / LEDs / sensor chips) | C |
| `ECA` | Motors and actuators | B |
| `ECF` | Fans and thermal parts (heatsinks / pads) | C |
| `ECX` | Other electrical (switches / relays / probes) | C |
| `HWB` | Screws and bolts | C |
| `HWN` | Nuts and inserts (heat-set / threaded) | C |
| `HWW` | Washers | C |
| `HWS` | Spacers and standoffs | C |
| `HWM` | Motion (bearings / bushings / rails / belts / pulleys / shafts / lead screws / couplers) | C |
| `HWP` | Plumbing: fittings / tubing / valves | C |
| `HWA` | Adhesives and sealants (incl. liquid electrical tape / potting) | C |
| `HWT` | Tape | C |
| `HWF` | 3D-printer filament and resin | C |
| `HWX` | Other hardware (extrusion / brackets / corner joints / sheet / solder) | C |

Boards and breakouts (a Raspberry Pi, a sensor board) are `ECM`. Chips and passives on a
custom PCB are not numbered here: the PCB is a custom assembly in the product repo, and
its KiCad BOM keeps their MPN and LCSC numbers. Use `ECE` only for components bought loose.

## Classes and "buy as"

Each part answers two questions (minimalQMS SOP-002 section 6):

**Class: what would a wrong or fake part cost?**

| Class | Meaning | Examples | Bought from |
|---|---|---|---|
| **A** Critical | Safety: a wrong part can hurt someone or start a fire | Mains wiring, fuses, thermal cut-offs, power supplies | An approved supplier only. Keep its ratings, its certification mark and listing number (CSA, UL) and its datasheet; check the marking on receipt; no substitute without a change request |
| **B** Key | A wrong part breaks the function or a measurement | Sensors, controllers, single-board computers, motors | An approved supplier, or shelf stock whose markings and tests prove it is the part |
| **C** Standard | Low risk | Screws, inserts, cables, connectors, passives, adhesives, cable ties | Any supplier |

A part used up while building (solder, flux, alcohol) is not on the BOM and has no class. A
part left in the product takes the class of the job it does: a cable tie that holds a
thermal protector in place is B.

**Buy as (`match`): must it be this exact part?**

- `mpn`, this exact part: its manufacturer part number or a listed alternate. A heat-set
  insert is low risk but not interchangeable: its hole is drawn for one insert. Class A and B
  parts are always `mpn`.
- `spec`, any part to the description: the description is the specification. A microSD card
  "16 GB or larger, A1 or better" may be any make.

## parts/CCC.csv (OTS)

One file per prefix, like one tab per prefix in a workbook. Every file has the same columns:

`pn, description, class, match, manufacturer, manufacturer_pn, supplier, supplier_pn, link,
pack_price, pack_qty, currency, price_date, model, model_source, alternates, notes`

**No cell is blank.** Where a column has nothing to say, it holds one of four words, so a
reader can tell "deliberately empty" from "missing", and `check.py` fails on a blank:

| Word | Means | Used in |
|---|---|---|
| `none` | Nothing to say | `model`, `model_source`, `alternates`, `notes` |
| `not given` | The supplier does not say | `manufacturer`, `manufacturer_pn` of a McMaster-Carr part |
| `on request` | The price is not public (a quote); it is in the private library | `pack_price`, `currency`, `price_date` |
| `not checked` | Not looked up yet: look it up at the next order | a price, a supplier number, a model source |

OTS parts have no lifecycle: a part in the library is available to use.

**A part number is never deleted and never reused.** A part that should no longer be used
stays in the library, and its notes start with `Obsolete:` and the reason: it is a bad part, it
is no longer sold, its supplier is no longer approved, or another part replaces it, e.g.
`Obsolete: discontinued; use HWB-0012`. The site marks it, and `requisition.py` warns when one
is ordered. `check.py` fails when a part number that is on `main` is missing, or when an
obsolete part gives no reason.

Because nothing is ever removed, the library has no releases or tags: every project uses it
as it is on `main`, whichever minimalQMS release the project runs under.

**One value per column.** The purchasing columns have the same names and order as the
product BOM template (`02_design/build_document/bom.csv`), so a library row copies into a
BOM column for column (`pn` goes into `internal_pn`). The site shows exactly these columns,
one value each, plus the worked-out `pack price`; `model` and `model_source` show as one
`3D model` column that links to the source.

- `description`: one line, the text you want on the BOM. Start with what the part is, then
  its key specs, comma-separated; the brand goes in `manufacturer`, not here.
  - Fasteners (`HWB`, `HWN`, `HWW`, `HWS`): `Type, size, [style, ]material`, colour or
    finish inside the material. Screws give the length.
    `Screw, M3 x 6 mm, button head hex drive, 18-8 stainless` ·
    `Screw, M2 x 5 mm, pan head Phillips, black nylon` · `Hex nut, M3, 18-8 stainless`.
    The site builds its Thread / Type / Length filters from this, and `check.py` enforces it.
  - Everything else: `Sensor board, BME280 temperature/humidity/pressure, Qwiic` ·
    `Cable, Qwiic/STEMMA QT (JST SH 4-pin), 100 mm`.
- `pack_price` is what one orderable item costs, **as the supplier shows it**: a pack of 100
  screws, a bottle, one board. `pack_qty` is how many pieces it holds (`1` if sold singly).
  A pack of 100 screws for 6.98 USD is `pack_price=6.98`, `pack_qty=100`. The unit price is
  worked out, never stored: `pack_price / pack_qty`. The site shows both, and adds
  ", pack of 100" to the description.
- A part **used as required** (threadlocker, glue, tape) has `pack_qty` `A/R`: it has no
  pieces. Its unit price is **0**, so a bit of glue adds nothing to a BOM cost.
  `requisition.py` still orders one when none is on hand. A product BOM line may also say
  `A/R` as its quantity (e.g. cable ties used as needed): it is treated the same way.
- `supplier_pn` is the supplier's own number. **McMaster-Carr parts have `manufacturer` and
  `manufacturer_pn` `not given`**: McMaster hides them, and `check.py` enforces this.
- `model`: the part's 3D model in CAD, so a part is modelled once and reused in every
  product. The site shows `No model` for `none`.
  - `supplier`: the supplier's or manufacturer's own model (a McMaster-Carr STEP, Adafruit's
    CAD files).
  - `drawing`: built from the manufacturer's drawing, datasheet or board file.
  - `community`: someone else's model (e.g. GrabCAD).
  - `none`: no model, not made yet or not worth making (a cable, an SD card). An empty design
    may still stand in for it in CAD, so the BOM read from the CAD is complete.
- `model_source`: the web page the model or the drawing came from (for a McMaster-Carr STEP,
  the product page); `none` when there is no model. The model file
  itself is not kept here: suppliers' terms for passing their models on differ. A released
  product carries its off-the-shelf parts as solids inside its assembly STEP.
  The site has a `3D model` filter (has a model, no model).
- `alternates`: approved drop-in MPNs for the part, `<manufacturer> <MPN>` separated by `; `
  or `none`. A BOM line with `match: mpn` may be bought as its MPN or any of these. Adding
  one is a design change: the approver decides it is a drop-in (minimalQMS SOP-002 section 4).
- `notes`: **usually `none`.** Only what anyone buying the part needs and no column holds:
  an option to choose when ordering ("choose the 8 mm shaft"), a rating or safety fact, why
  it is obsolete. One sentence under 120 characters. **This is a public library**: never
  stock on hand, where the lab bought it, which project uses it, stock problems at one
  supplier, or prices and dates. Those belong in the product repo or the private library.
  `check.py` rejects long notes and notes with prices or dates.

## Private parts

Every part a public product uses is in this public library, so anyone can rebuild it and knows
where to buy each part. Two things are kept in a **private OTS library** instead: a separate
private repo, `minimal-qms-parts-library-private`, cloned beside this one (or anywhere, with its
path in `OTS_LIBRARY_PRIVATE`). It has the same layout and columns (`parts/CCC.csv`) and uses
the prefixes in this repo's `categories.csv`.

- **Organization-only parts** (never used in a public product): the whole row is private.
  Their numbers start at 5001 (`HWB-5001`); public numbers stay below 5000, so the two never
  collide. `python tools/new_pn.py CCC "description" --private` allocates one.
- **Prices that are not public** (a quote, an institutional discount): the part stays public
  with `pack_price`, `currency` and `price_date` `on request` and notes starting `Price on
  request: request a quote from the supplier`. The real price is a **price row** in the private library: the
  same public PN, only `pn`, the price columns (`pack_price`, `pack_qty`, `currency`,
  `price_date`) and `notes` naming where the price came from (e.g. `Airtable req 4243`), so
  anyone in the organization can find the quote. The tools use the private price over the
  public row.
- **Never put a price that is not public in a public repo**, PR, issue or website.
  `record_order.py` writes "on request" in place of private prices in the product repo's
  copy of the order, and `bom_cost.py --public` leaves them out of the total and counts them
  as "on request".
- **Where each model lives in the organization's CAD** is `models.csv` in the private
  library: `pn, fusion_design, fusion_link, notes`, one row per part (the Fusion design's
  name, which starts with the PN, and its web address in the hub). The local site then shows
  an `In Fusion` link beside the model. A hub address names the organization and opens only
  for its members, so it never goes in this public repo. `check.py` checks the file against
  the `model` column.
- When the private library is cloned, `requisition.py`, `record_order.py`, `bom_cost.py` and
  `check.py` read both. Without it, everything works with the public parts.
- `python tools/serve_local.py` builds the site with both libraries and opens it at
  `http://127.0.0.1:8765/`, on this computer only. Private parts and private prices are
  marked. The published site (GitHub Pages) never includes them.

## Product repo parts.csv (custom)

`pn, rev, description, class, lifecycle, make, source, drawing, supplier, supplier_pn,
link, unit_price, currency, price_date, notes`

- `make`: `print`, `machine`, `fab` (made by an outside fabricator), `assemble`, …
- `source`: where the design lives, e.g. `Fusion: Housing lid v12` or a KiCad path.
- The purchasing columns match the OTS file, except that a custom part has `unit_price`
  (it is ordered one piece per item, so there is no pack), so custom parts bought from a
  fabricator (e.g. a PCB) appear on the same upload files.

When generating an order, anything with a `supplier` is ordered as one item, even if it
has its own BOM (e.g. a PCB ordered already assembled). Assemblies without a supplier are
expanded; custom parts made in-house are listed but not ordered.

## Tools

Standard-library Python. Run from the repo root.

```bash
# OTS part (prints the new PN)
python tools/new_pn.py ECE "365 nm UV LED, 3535" class=B \
    manufacturer=Lumileds manufacturer_pn=L1F3-U365200014000 supplier=Mouser \
    supplier_pn=997-L1F3U36520001400 link=https://www.mouser.com/... pack_price=4.12 currency=CAD

# custom part or assembly, written to the product repo's 03_build_package/parts.csv
python tools/new_pn.py PRX "Housing lid" --repo ../photo-reactor make=print "source=Fusion: Housing lid v12"
python tools/new_pn.py PRX "LED driver board, assembled" --repo ../photo-reactor --assembly \
    make=fab supplier=JLCPCB link=https://jlcpcb.com

# costed BOM for 3 units: one row per part, cost per piece in its own currency and in CAD
python tools/bom_cost.py ../photo-reactor/03_build_package/bom.csv PRX-A-0001 3

# purchasing upload files for 3 units of a product (one CSV per supplier)
python tools/requisition.py ../photo-reactor/03_build_package/bom.csv PRX-A-0001 3 --out out/

# after ordering: record the order in the product repo
python tools/record_order.py out/mouser-2026-11-18.csv Mouser "PO 45012" ../photo-reactor

# check the library (also runs in CI), optionally a product's custom parts
python tools/check.py --repo ../photo-reactor

# build the website locally into _site/ (CI publishes it to GitHub Pages on every merge)
python tools/build_site.py
```

### Costed BOM

`bom_cost.py` expands the BOM like `requisition.py` and writes one row per part, one value
per cell, so it pastes straight into a spreadsheet:

`PN, Description, Qty per unit, Qty, Supplier, Supplier PN, Unit cost, Currency,
Unit cost (CAD), Extended (CAD), Price date, Link`, then a `TOTAL` row in CAD.

Costs are per piece (packs only matter when ordering). Prices stay in the supplier's own
currency in the library; the BOM converts them with `rates.csv`
(`currency, cad_per_unit, rate_date, source`, e.g. the Bank of Canada daily rate). Like
prices, a rate always carries its date: the tool warns when a rate is over 30 days old or a
price over 90 days, and `check.py` fails if a currency used by any part has no rate.

### Purchasing upload files

The upload files have exactly the purchasing template's columns: `Item Name`, `Prod No`,
`# of Items`, `Price (Before Tax - Original Currency)`, `Item Link`. `price_date` is not
included; the tool warns when a price is missing or older than 90 days.
`--cart-link SUPPLIER=URL` puts one cart link on every row for that supplier.
Quantities are rounded up to whole items, and `--stock stock.csv` subtracts stock on hand
(in pieces). Parts sold in packs are ordered in whole packs: 36 screws from packs of 100 is
`# of Items` 1 at the pack price, and the `Item Name` ends `, pack of 100`.
`record_order.py` records `qty` in pieces (1 pack of 100 is 100).

## Licence

MIT. The `CCC-NNNN` part number format is adapted from [git-plm/parts](https://github.com/git-plm/parts) (see NOTICE).
