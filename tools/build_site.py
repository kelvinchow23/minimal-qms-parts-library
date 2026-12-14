"""Build the OTS library website into _site/ (published to GitHub Pages by CI).

Usage:
    python tools/build_site.py [OUT_DIR]                   # public parts only (what CI publishes)
    python tools/build_site.py --with-private [OUT_DIR]    # public + private parts, for local use only

Copies site/index.html and writes data.json with the prefixes and every OTS part.
A site built --with-private contains private parts and prices: never publish it.
The site is read-only; changes go through the CSV files and a reviewed PR.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import date

from lib import ROOT, categories, load_parts, private_available


def main(argv):
    with_private = "--with-private" in argv
    args = [a for a in argv[1:] if a != "--with-private"]
    if with_private and not private_available():
        print("error: --with-private, but the private library is not cloned beside this repo")
        return 1
    out = args[0] if args else os.path.join(ROOT, "_site")
    os.makedirs(out, exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "site", "index.html"), os.path.join(out, "index.html"))
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    data = {
        "built": date.today().isoformat(),
        "commit": commit,
        "prefixes": [{"code": c, **{k: v for k, v in r.items() if k != "code"}}
                     for c, r in categories().items()],
        "parts": load_parts(include_private=with_private, raw=True),
        "private": with_private,
    }
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"built {out} ({len(data['parts'])} parts, {len(data['prefixes'])} prefixes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
