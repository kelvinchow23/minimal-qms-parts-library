# AGENTS.md

Instructions for any AI agent working in this repo. `CLAUDE.md` imports this file.
This repo follows [minimalQMS](https://github.com/kelvinchow23/minimal-qms-rulebook); its hard
rules apply here (never merge or approve, never backdate), with one exception to "never commit to
`main`": this library is a shared register, like a shared spreadsheet, so a new part, or a
correction to a part's description or supplier data, is committed and pushed straight to `main`
(minimalQMS SOP-002 section 5; playbook `purchasing` skill). Pull first, add it with
`new_pn.py`, run `tools/check.py`, push at once. Never keep a new part number on a branch: the
next branch cut from `main` takes the same number. Do not hold a part back because a product may
not use it. Anything else (marking a part `Obsolete:`, tools, columns) goes on a branch and a PR.

## Related repos

The minimalQMS repos are cloned side by side in one parent folder. Agent sessions in
different repos do not share memory; they coordinate through these files. Local folder
names may differ from the GitHub names (e.g. `minimal-qms-rulebook` may be cloned as `mini-qms-ai`).

| Repo | What to read there |
|---|---|
| `minimal-qms-rulebook` | `docs/INTERFACES.md`: the authority on shared names, IDs, columns and the product repo layout. `docs/ROADMAP.md`: what is planned. `sops/SOP-002-*` (part numbers) and `sops/SOP-005-*` (purchasing) govern this library. |
| `minimal-qms-parts-library` (this repo) | OTS parts, project codes, part number allocation and purchasing tools. |
| `minimal-qms-playbook` | Public work instructions and agent skills, `skills/<name>/SKILL.md` (Fusion, Onshape, KiCad, assembly instructions, purchasing). Read the relevant skill before doing that kind of work. |
| `minimal-qms-playbook-private` | Private organization add-ons, `skills/<name>/<name>-private-addon.md`. Not every user has it. Never copy its contents into a public repo. |

- Read the relevant file in the other repo before changing anything that crosses repos.
- A change to a column or name that product repos rely on (e.g. the `parts.csv` header)
  also updates `docs/INTERFACES.md` and the SOP that cites it in `minimal-qms-rulebook`, through a
  separate PR there.

## Rules for this repo

1. **This library holds OTS parts only.** Custom parts and assemblies (`PPP-NNNN`,
   `PPP-A-NNNN`) are written to the owning product repo with `new_pn.py --repo`.
2. **Allocate part numbers only with `tools/new_pn.py`.** Never type a new PN by hand,
   never reuse or renumber a PN, and never delete a row; mark it `Obsolete: <reason>` at the
   start of its notes instead. Organization-only parts go in the private library (`new_pn.py --private`, numbers
   from 5001). A part used in a public product stays here even if its price is not public
   (rule 3). Never copy a private part, price or note into this public repo.
   OTS parts go in `parts/CCC.csv`, one file per prefix. A new project needs a line in
   `projects.csv` first; codes are 3 capital letters and must not start with a part
   family (`EC`, `HW`). A new prefix needs a line in `categories.csv` and an
   empty `parts/CCC.csv` with the standard header.
3. **Prices always carry a date.** When updating `pack_price`, also set `price_date` to the
   date the price was checked, and `currency`. `pack_price` is the price of one orderable
   item as the supplier shows it; `pack_qty` is the pieces it holds, or `A/R` for a part
   used as required (threadlocker, glue, tape), whose unit price is then 0. Exchange rates in `rates.csv` follow the same rule: update
   `rate_date` with `cad_per_unit` (Bank of Canada daily rate).
   **Never put a price that is not public (a quote, a discount) in a public repo, PR, issue
   or website.** Write `on request` in `pack_price`, `currency` and `price_date` here, start the notes with
   `Price on request: request a quote from the supplier`, and add a price row with the same
   PN to the private library, its notes naming the source (e.g. `Airtable req 4243`).
4. **Prefer the supplier's part number** for `supplier_pn` ("Prod No" on uploads). Use the
   manufacturer PN when the supplier has none.
   **McMaster-Carr hides the manufacturer and MPN: for a McMaster part, write `not given` in
   `manufacturer` and `manufacturer_pn`** (never "McMaster-Carr" or the McMaster number). The McMaster number goes in `supplier_pn` only. `check.py` enforces this.
5. **One value per column.** `description` is one line in the README's pattern (fasteners:
   `Type, size, [style, ]material`). `notes` are usually `none`: only what anyone
   buying the part needs that has no column (an option to choose, a rating, why it is
   obsolete), under 120 characters. **The library is public:** no stock on hand, where the
   lab bought it, which project uses it, one supplier's stock problems, prices, dates, PNs
   that have a column or CAD-model sources. Those go in the product repo, the private
   library or the Fusion design.
6. **One model per part.** Before modelling or importing an off-the-shelf part, look at its
   `model` column, and at `models.csv` in the private library for where the design is in
   the organization's CAD; use that design. When a design is added to the CAD, set `model`
   and `model_source` here and add its row to the private `models.csv` (the playbook's
   `fusion-cad` skill has a script that lists the designs). Never put a CAD hub address or
   a supplier's model file in this public repo.
7. **Run `python tools/check.py` before finishing** (add `--repo` when custom parts changed) and report its result.
8. Commit format: `[PN] summary`, e.g. `[ECE-0001] add 365 nm LED`, or `[LIB] summary` for
   tools and repo-wide changes.

9. **Canadian English spelling** in prose (organization, colour, centre, licence as the
   noun). Proper names and code identifiers stay as they are.

## Typical requests

- A "Part request" issue: read the links, choose the prefix, add the part with
  `new_pn.py` straight on `main`, push, and close the issue with the commit.
- "Add these parts from my Mouser cart": create one `new_pn.py` row per item, with
  supplier data and today's price.
- "Make the order files for 3 photoreactors": run `requisition.py` on the product BOM and
  report any warnings (missing or old prices).
- "Cost the photoreactor BOM for 3 units": run `bom_cost.py` and report the CAD total and
  any warnings (missing or old prices, old rates). For anything that will be published (a
  release, a README), refresh the prices first and run with `--public --max-age 30`; quote
  the summary line ("BOM cost: … CAD per unit, prices as of …").
- "I placed the Mouser order, it's PO 45012": run `record_order.py` into the product repo,
  on a branch in that repo.
