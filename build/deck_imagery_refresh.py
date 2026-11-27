#!/usr/bin/env python3
"""deck_imagery_refresh — put freshly built imagery into the deck, nothing else.

Run after ingest/build_imagery.py and ingest/fetch_global.py. The two patches
that first wired the imagery (patch_deck_imagery.py, patch_globe_surface.py)
also rewrote code, and their anchors no longer exist; this reuses only their
assembly of the `const SATIMG` payload: the polar squares from manifest.json,
then the global sheets from manifest_global.json. The one declaration must
match exactly once or nothing is written.

    python3 build/deck_imagery_refresh.py dist/deck.html
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_deck_imagery import data_uri  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "data", "imagery")


def polar(img_dir):
    """The polar squares, as patch_deck_imagery.build_satimg assembles them
    (its global half reads a manifest key that fetch_global.py no longer writes;
    the global sheets are added by patch_globe_surface.patch_satimg instead)."""
    man = json.load(io.open(os.path.join(img_dir, "manifest.json"), encoding="utf-8"))
    layers = {}
    for rec in man["images"]:
        L = layers.setdefault(rec["layer"], {"key": rec["layer"], "nm": rec["nm"], "data": {},
                                             "gibs": rec["gibs_layer"], "time": rec["time"]})
        L["data"][rec["hemisphere"]] = data_uri(os.path.join(img_dir, rec["file"]))
    return {"built": man["generated_utc"], "day": man["day"], "out": man["out"], "rmax": man["rmax"],
            "note": man["note"], "layers": [layers[k] for k in ("relief", "today") if k in layers]}


def main():
    deck = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "deck.html")
    src = io.open(deck, encoding="utf-8", newline="").read()
    pat = re.compile(r"^const SATIMG = .*?;\s*$", re.M)
    hits = list(pat.finditer(src))
    if len(hits) != 1:
        raise SystemExit(f"ABORT: expected one SATIMG declaration, found {len(hits)}")
    old = json.loads(hits[0].group(0)[len("const SATIMG = "):].rstrip().rstrip(";"))
    src = src[:hits[0].start()] + "const SATIMG = {};" + src[hits[0].end():]
    import patch_globe_surface as pgs  # module-level code only defines edits; nothing is written on import
    src = pgs.patch_satimg(src.replace("const SATIMG = {};",
                                       "const SATIMG = " + json.dumps(polar(IMG), separators=(",", ":")) + ";"), IMG)
    new = json.loads(re.search(r"^const SATIMG = (.*?);\s*$", src, re.M).group(1))
    for L0, L1 in zip(old["layers"], new["layers"]):
        print(f"  {L1['key']}: {L0.get('time')} -> {L1.get('time')}  days {L0.get('gdays')} -> {L1.get('gdays')}")
    io.open(deck, "w", encoding="utf-8", newline="").write(src)
    print(f"  wrote {deck}  {len(src.encode('utf-8'))/2**20:.2f} MiB")


if __name__ == "__main__":
    main()
